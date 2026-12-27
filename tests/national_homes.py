"""Audit the national residential sample against the published geography."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import gdal, ogr
from pyproj import Transformer

DATA = Path(__file__).resolve().parents[1] / "data"
PROJECT = Transformer.from_crs(4326, 32744, always_xy=True)


def project(g):
    return geo.transform(g, PROJECT.transform, interleaved=False)


def rows(path):
    with (DATA / path).open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def geometry(feature):
    return geo.from_wkb(bytes(feature.geometry().ExportToWkb()))


def features(name):
    for f in json.loads((DATA / "country" / f"{name}.geojson").read_text())["features"]:
        yield f["properties"], project(geo.geometry.shape(f["geometry"]))


def apportionment_tests():
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location(
        "national_homes", DATA.parent / "scripts/national_homes.py"
    )
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    # An equal remainder goes to the first record in stable key order.
    assert list(module.apportion(7, [1, 1, 1])) == [3, 2, 2]
    assert list(module.apportion(100, [9, 1])) == [90, 10]
    assert list(module.apportion(4, [0.01, 0.01, 0.98])) == [1, 1, 2]
    try:
        module.apportion(1, [1, 2])
    except ValueError:
        pass
    else:
        raise AssertionError("More origins than households")


def check(out, transport, terrain):
    manifest = json.loads((out / "homes.json").read_text())
    atlas = ogr.Open(str(DATA / "geography/solmara.gpkg"))
    db = ogr.Open(str(out / "homes.gpkg"))
    assert set(manifest["layers"]) == {layer.GetName() for layer in db}
    assert all(isinstance(s, str) and s for s in manifest["layers"].values())

    def read(name):
        layer = db.GetLayerByName(name)
        assert layer.GetSpatialRef().GetAuthorityCode(None) == "32744"
        records = {f["id"]: dict(f.items(), shape=geometry(f)) for f in layer}
        assert len(records) == layer.GetFeatureCount() and records
        assert all(type(k) is str and k for k in records)
        shapes = [r["shape"] for r in records.values()]
        assert geo.is_valid(shapes).all() and not geo.is_empty(shapes).any()
        return records

    parcels, buildings, addresses = map(read, ["parcels", "buildings", "addresses"])
    points, homes, premises = map(
        read, ["residential_points", "household_links", "premises_links"]
    )
    assert manifest["counts"] == {
        layer.GetName(): layer.GetFeatureCount() for layer in db
    }
    assert manifest["screens"] == {
        "terrain_100m": bool(terrain),
        "modelled_tracks": bool(transport),
    }
    assert manifest["housing_without_weights"] == sum(
        b["kind"] == "housing" for b in buildings.values()
    ) - len(points)
    (perimeter,) = read("market_perimeter").values()
    assert perimeter["shape"].is_ring
    lots = [p["shape"] for p in parcels.values()]
    land = geo.union_all(
        [project(geometry(f)) for f in atlas.GetLayerByName("islands")]
    )
    geo.prepare(land)
    assert geo.covers(land, lots).all() and land.covers(perimeter["shape"])
    i, j = geo.STRtree(lots).query(lots, predicate="intersects")
    assert (i == j).all(), "Parcel collision"
    assert not geo.intersects(perimeter["shape"], lots).any()
    plots = {
        f["area_id"]: project(geometry(f)) for f in atlas.GetLayerByName("farm_plots")
    }
    assert len(plots) == 844 and "NAGDI-PARCEL-000006" in plots
    for key, polygon in plots.items():
        assert polygon.equals_exact(parcels[key]["shape"], 0.001)
    assert len(parcels) == len(buildings) + len(plots)
    assert len({b["parcel_id"] for b in buildings.values()}) == len(buildings)
    assert {a["building_id"] for a in addresses.values()} == buildings.keys()
    assert len({(a["place_id"], a["address"]) for a in addresses.values()}) == len(
        buildings
    )
    entrances = [a for a in addresses.values() if a["site_id"]]
    sites = {a["site_id"]: a for a in entrances if a.get("access_point") != "shelter"}
    assert len(sites) == 70
    atm, hall = sites["AT-002"], sites["MK-001"]
    assert atm["building_id"] == hall["building_id"], (
        "The ATM belongs on the market hall"
    )
    assert atm["address"] == hall["address"] == "1 Market Square, Marindi"
    assert atm["id"] != hall["id"] and atm["access_point"] == "atm"
    assert len(addresses) == len(buildings) + 2
    assert len(entrances) == 71
    school = [a for a in entrances if a["site_id"] == "SC-006"]
    assert {a["access_point"] for a in school} == {"main", "shelter"}
    assert school[0]["building_id"] == school[1]["building_id"]
    assert school[0]["address"] == school[1]["address"]
    assert school[0]["shape"].distance(school[1]["shape"]) > 10
    for f in atlas.GetLayerByName("services"):
        a = sites[f["id"]]
        assert a["place_id"] == f["settlementId"]
        assert a["shape"].distance(project(geometry(f))) < 80, f["id"]
    market = buildings[sites["MK-001"]["building_id"]]["shape"]
    assert abs(market.area - 26 * 36) < 0.01
    assert geo.Polygon(perimeter["shape"]).contains(market)
    assert perimeter["shape"].distance(market) >= 26.99
    assert sites["MK-001"]["shape"].y < market.centroid.y
    assert abs(atm["shape"].x - market.bounds[2]) < 0.001
    assert market.bounds[1] < atm["shape"].y < market.centroid.y
    assert atm["shape"].distance(hall["shape"]) > 10
    roof_shapes = [q for p, shape in features("roofs") for q in geo.get_parts(shape)]
    derived = [b["shape"] for b in buildings.values() if b["source"] == "roof"]
    assert len(derived) == len(roof_shapes) >= 7000
    assert set(geo.to_wkb(derived)) == set(geo.to_wkb(roof_shapes))
    built = {
        p["settlementId"]: q
        for p, q in features("built-up")
        if p["kind"] == "residential"
    }
    by_place = {}
    for p, q in features("built-up"):
        by_place.setdefault(p["settlementId"], []).append(q)
    by_place = {k: geo.union_all(parts) for k, parts in by_place.items()}
    for a in addresses.values():
        b = buildings[a["building_id"]]
        parcel = parcels[b["parcel_id"]]
        assert a["place_id"] == b["place_id"] == parcel["place_id"]
        assert parcel["shape"].contains_properly(b["shape"])
        assert b["shape"].boundary.distance(a["shape"]) < 0.001
        assert bool(a["sector"]) != bool(a["street"])
        assert a["address"].startswith(
            a["number"] + " " + (a["street"] or a["sector"]) + ", "
        )
        assert by_place[b["place_id"]].covers(parcel["shape"]), parcel["id"]
    obstacles = [
        project(geometry(f))
        for f in atlas.GetLayerByName("transport_edges")
        if f["kind"] != "ferry"
    ]
    obstacles.extend(q for _, q in features("streets"))
    network = json.loads((DATA / "country/network.json").read_text())
    obstacles.extend(project(geo.LineString(e["points"])) for e in network["edges"])
    if transport:
        model = ogr.Open(str(transport))
        tracks = [
            project(geometry(f))
            for f in model.GetLayerByName("net_edges")
            if f["modelled"]
        ]
        # A field may have a footpath along or through it. Keep the one
        # registered parcel and every built lot clear of those tracks.
        protected = [p["shape"] for k, p in parcels.items() if not k.startswith("MV-")]
        assert not len(geo.STRtree(tracks).query(protected, predicate="intersects")[0])
    roads = geo.STRtree(obstacles)
    water = geo.STRtree(
        [
            project(geometry(f))
            for name in ("lakes", "water_reaches")
            for f in atlas.GetLayerByName(name)
        ]
    )
    assert not len(water.query(lots, predicate="dwithin", distance=24)[0])
    assert not len(water.query(perimeter["shape"], predicate="dwithin", distance=24))
    parks = geo.STRtree([q for p, q in features("blocks") if p["kind"] == "park"])
    assert not len(parks.query(lots, predicate="intersects")[0])
    hits = roads.query(lots, predicate="intersects")[0]
    keys = list(parcels)
    assert {keys[j] for j in hits} == {
        buildings[sites["MK-001"]["building_id"]]["parcel_id"]
    }

    for p in rows("country/premises.csv"):
        link = premises[p["id"]]
        addr = addresses[link["address_id"]]
        assert addr["address"] == p["address"] and link["unit"] == p["unit"]
        assert link["place_id"] == p["settlementId"] == addr["place_id"]
        assert link["shape"].equals(addr["shape"])
        if p["siteId"]:
            assert addr == sites[p["siteId"]]
    assert len(premises) == 17 and len(homes) == 9
    assert premises["PR-008"]["shape"].distance(premises["PR-010"]["shape"]) < 70
    assert homes["HH-0000007"]["address_id"] == premises["PR-007"]["address_id"]
    assert homes["HH-0000001"]["shape"].distance(homes["HH-0000007"]["shape"]) < 55
    people = Counter(p["householdId"] for p in rows("country/people.csv"))
    locations = {
        p["id"]: project(geo.Point(float(p["longitude"]), float(p["latitude"])))
        for p in rows("country/locations.csv")
    }
    for p in rows("country/households.csv"):
        h = homes[p["id"]]
        a = addresses[h["address_id"]]
        r = points[h["origin_id"]]
        assert r["kind"] == "story" and r["households"] == 1
        assert r["residents"] == people[p["id"]]
        assert r["place_id"] == p["settlementId"] == a["place_id"] == h["place_id"]
        assert r["address_id"] == a["id"]
        assert (
            h["shape"].equals(a["shape"])
            and h["shape"].distance(locations[h["id"]]) < 80
        )
    assert sum(p["kind"] == "story" for p in points.values()) == 9
    assert len({p["address_id"] for p in points.values()}) == len(points)
    if terrain:
        raster = gdal.Open(str(terrain / "slope_100m.tif"))
        water = gdal.Open(str(terrain / "water_100m.tif"))
        x0, dx, _, y0, _, dy = raster.GetGeoTransform()
        inverse = Transformer.from_crs(32744, 4326, always_xy=True)
        pads = [
            parcels[b["parcel_id"]]["shape"]
            for b in buildings.values()
            if b["source"] in ("sample", "infill")
        ]
        coords = np.vstack(
            [
                geo.get_coordinates(pads),
                geo.get_coordinates([p["shape"] for p in points.values()]),
            ]
        )
        x, y = inverse.transform(*coords.T)
        indices = (((y - y0) / dy).astype(int), ((x - x0) / dx).astype(int))
        degrees = raster.ReadAsArray()[indices]
        assert np.all((degrees >= 0) & (degrees <= np.degrees(np.arctan(0.25))))
        assert np.all(water.ReadAsArray()[indices] == 0)
    places = {p["place_id"]: p for p in rows("administrative/solmara-gazetteer.csv")}
    assert len(places) == 415
    totals = Counter()
    centres = {
        key: project(geo.Point(float(p["longitude"]), float(p["latitude"])))
        for key, p in places.items()
    }
    for r in points.values():
        place = places[r["place_id"]]
        assert (
            r["district_code"] == place["district_code"]
            and r["commune_code"] == place["commune_code"]
        )
        a = addresses[r["address_id"]]
        assert not a["site_id"] and a["place_id"] == r["place_id"]
        assert buildings[a["building_id"]]["shape"].contains(r["shape"])
        assert built[r["place_id"]].covers(r["shape"])
        assert abs(centres[r["place_id"]].distance(r["shape"]) - r["anchor_m"]) < 0.1
        assert (r["weight_m2"] > 0) == (r["kind"] == "sample")
        assert r["residents"] >= r["households"] > 0
        for key in ("residents", "households"):
            for location in (r["place_id"], r["district_code"], "XS"):
                totals[location, key] += r[key]
    for key, expected in (("residents", 1318200), ("households", 313233)):
        assert manifest[key] == expected
        assert totals["XS", key] == expected
        for place, p in places.items():
            assert totals[place, key] == int(p[key]), place
        for d in rows("country/districts.csv"):
            assert totals[d["districtCode"], key] == int(d[key])
    print(
        f"{len(buildings)} buildings, {len(parcels)} parcels, {len(points)} weighted origins in {len(places)} places"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--transport", type=Path)
    parser.add_argument("--terrain", type=Path)
    gdal.UseExceptions()
    ogr.UseExceptions()
    with gdal.config_option("GDAL_PAM_ENABLED", "NO"):
        apportionment_tests()
        args = parser.parse_args()
        check(args.out, args.transport, args.terrain)
