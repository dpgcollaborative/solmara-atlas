"""Look for misplaced lots, administrative drift and broken frontage links."""

import argparse
from pathlib import Path
import sqlite3
import sys

import numpy as np
from osgeo import ogr
from pyproj import Transformer
import shapely as s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from address_build import missing_links  # noqa: E402


def check(path):
    ogr.UseExceptions()
    source = ogr.Open(str(ROOT / "data/current/solmara.gpkg"))
    db = ogr.Open(str(path))
    transformer = Transformer.from_crs(4326, 32744, always_xy=True)

    def geometry(r):
        return s.from_wkb(bytes(r.geometry().ExportToWkb()))

    def project(r):
        return s.transform(geometry(r), transformer.transform, interleaved=False)

    communes = {r["adm3_pcode"]: project(r) for r in source.GetLayerByName("adm3")}
    assert len(communes) == 66
    assert [source.GetLayerByName(k).GetFeatureCount() for k in ("adm1", "adm2")] == [
        4,
        12,
    ]
    places = {
        r["place_id"]: (r["commune_code"], project(r))
        for r in source.GetLayerByName("places")
    }
    roads = [
        project(r)
        for r in source.GetLayerByName("net_edges")
        if r["kind"] not in ("ferry", "approach")
        and r["class"] not in ("causeway", "ferry")
        and r["dry_walk_min"] is not None
        and r["name"] != "Edor visiting office path"
    ]
    public = s.STRtree(roads)
    coast = s.union_all([project(r).exterior for r in source.GetLayerByName("islands")])
    fields = [
        geometry(r)
        for r in source.GetLayerByName("parcels")
        if r["land_use"] == "cropland"
    ]
    obstacles = s.STRtree(
        fields
        + [
            project(r)
            for k in ("lakes", "water_reaches")
            for r in source.GetLayerByName(k)
        ]
    )
    pads = []
    unlinked = {}
    sql = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    for p in db.GetLayerByName("localities"):
        key = p["id"]
        code, anchor = places[key]
        assert (
            p["commune_code"] == code
            and p["postcode"] == code[3:]
            and anchor.distance(geometry(p)) < 0.001
        )

        def local(layer):
            source_layer = db.GetLayerByName(layer)
            source_layer.SetAttributeFilter(f"place_id='{key}'")
            return source_layer

        lots = {r["id"]: geometry(r) for r in local("lots")}
        shapes = np.array(list(lots.values()))
        assert s.is_valid(shapes).all() and s.covers(communes[code], shapes).all(), key
        assert not len(obstacles.query(shapes, predicate="intersects")[0]), key
        pads.extend(shapes)
        homes = {r["id"]: (geometry(r), r["parcel_id"]) for r in local("structures")}
        roofs = np.array([v[0] for v in homes.values()])
        assert s.is_valid(roofs).all()
        assert s.covers([lots[v[1]] for v in homes.values()], roofs).all(), key
        index = s.STRtree(roofs)
        assert len(index.query(roofs, predicate="intersects")[0]) == len(roofs), key
        gates = {r["door_id"]: geometry(r) for r in local("gates")}
        doors = list(local("doors"))
        assert {r["id"] for r in doors} == gates.keys()
        doors_xy = [geometry(r) for r in doors]
        assert np.all(
            s.distance(
                doors_xy, s.boundary([homes[r["building_id"]][0] for r in doors])
            )
            < 1e-5
        ), key
        assert np.all(
            s.distance(
                [gates[r["id"]] for r in doors],
                s.boundary([lots[homes[r["building_id"]][1]] for r in doors]),
            )
            < 1e-5
        ), key
        infill = [i for i, r in enumerate(doors) if not r["source_id"]]
        if infill:
            walls = [homes[doors[i]["building_id"]][0] for i in infill]
            xy, idx = s.get_coordinates(walls, return_index=True)
            points = s.get_coordinates([doors_xy[i] for i in infill])
            assert (np.linalg.norm(points[idx] - xy, axis=1) > 0.55).all(), (
                key,
                "corner entrance",
            )
            # Rings close with a repeated vertex. Roll within each ring.
            start = np.flatnonzero(np.diff(idx, prepend=-1))
            end = np.r_[start[1:], len(idx)] - 1
            prev = np.arange(len(idx)) - 1
            prev[start] = end - 1
            forward = np.arange(len(idx)) + 1
            forward[end] = start + 1
            assert np.all(
                np.abs(((xy[prev] - xy) * (xy[forward] - xy)).sum(axis=1)) < 1e-6
            ), (key, "sheared wall")
        low = [
            homes[r["building_id"]][0].centroid
            for r in doors
            if "Low coast" in r["exposure"]
        ]
        if low:
            assert np.all(s.distance(coast, low) < 300)
        lines = [
            geometry(r) for r in local("lanes") if r["kind"] not in ("jetty", "terrace")
        ]
        lanes = [geometry(r) for r in local("lanes") if r["kind"] == "lane"]
        if lanes:
            ix, jx = index.query(lanes, predicate="dwithin", distance=2)
            assert not len(ix), (key, "lane surface at wall", len(ix))
        refs = [geometry(r) for r in local("landmarks")]
        if refs and lanes:
            assert not len(
                s.STRtree(lanes).query(refs, predicate="dwithin", distance=2)[0]
            ), (key, "landmark in lane")
        if lines:
            assert not len(index.query(lines, predicate="intersects")[0]), key
            region = s.box(*s.total_bounds(lines)).buffer(1000)
            nearby = list(
                public.geometries[public.query(region, predicate="intersects")]
            )
            count = len(missing_links(lines, nearby))
            if count:
                unlinked[key] = count
                assert sql.execute(
                    "SELECT count(*) FROM doors d LEFT JOIN walks w ON d.id=w.door_id WHERE w.id IS NULL AND d.place_id=?",
                    (key,),
                ).fetchone()[0], key
    assert len(s.STRtree(pads).query(pads, predicate="intersects")[0]) == len(pads)
    print(
        f"{len(pads):,} lots checked against communes, farms, water, other lots, walls and gates. Detached lane groups: {unlinked}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    check(parser.parse_args().package)
