"""Audit broad livelihood zones against G2's mapped setting without reclassifying people."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median

from osgeo import ogr, osr
import shapely as geo

from national_transport import Router
import population_households as ph
from population_verify import check_identity
from reference_release import digest, read

ogr.UseExceptions()
osr.UseExceptions()
RADII = (500, 1000, 2000, 3000)
CLIMATE = (
    "sea_m",
    "river_m",
    "centre_grade_pct",
    "elevation_m",
    "rain_mm",
    "dry_mm",
    "wet_mm",
)
ACCESS = ("rainy60", "rainy_foot60", "coast100")
# Switch one screen at a time. Middle value is the reporting case.
SCREENS = {
    "inland_fishing": ("sea_m", (1000, 2000, 5000)),
    "inland_port": ("sea_m", (1000, 2000, 5000)),
    "irrigation_unmapped": ("farm_m", (1000, 2000, 3000)),
    "valley_overlap": ("farm_m", (1000, 2000, 3000)),
    "urban_fringe": ("urban_rainy_min", (15, 30, 60)),
    "peri_urban_slow": ("urban_rainy_min", (15, 30, 60)),
    "low_highland": ("elevation_m", (150, 300, 600)),
    "market_town_slow": ("urban_rainy_min", (30, 60, 120)),
}


def flags(p, **changes):
    """Review prompts only. Multiple contexts are possible at the same place."""

    def threshold(name):
        return changes.get(name, SCREENS[name][1][1])

    zone = p["zone"]
    if zone == "coastal-fishing" and p["sea_m"] > threshold("inland_fishing"):
        yield "inland_fishing"
    if zone == "industrial-port" and p["sea_m"] > threshold("inland_port"):
        yield "inland_port"
    if zone == "irrigated-farming" and p["farm_m"] > threshold("irrigation_unmapped"):
        yield "irrigation_unmapped"
    if zone != "irrigated-farming" and p["farm_m"] <= threshold("valley_overlap"):
        yield "valley_overlap"
    if (
        zone not in ("peri-urban", "metropolitan")
        and p["place_type"] not in ph.URBAN
        and p.get("urban_rainy_m", p["urban_m"]) <= 5000
        and p["urban_rainy_min"] <= threshold("urban_fringe")
    ):
        yield "urban_fringe"
    if zone == "peri-urban" and p["urban_rainy_min"] > threshold("peri_urban_slow"):
        yield "peri_urban_slow"
    if zone == "remote-highland" and p["elevation_m"] < threshold("low_highland"):
        yield "low_highland"
    if zone == "market-town" and p["urban_rainy_min"] > threshold("market_town_slow"):
        yield "market_town_slow"


def ring(point, radius):
    return point.buffer(radius, quad_segs=64)


def cropped_ha(fields, point, radius):
    """Intersect the field footprint, so boundary plots only contribute their portion."""
    return fields.intersection(ring(point, radius)).area / 10000


def projected(db, name):
    layer = db.GetLayerByName(name)
    source = layer.GetSpatialRef()
    if source.GetAuthorityCode(None) != "4326":
        raise ValueError(f"{name} must be WGS84")
    source.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    target = osr.SpatialReference()
    target.ImportFromEPSG(32744)
    project = osr.CoordinateTransformation(source, target)
    for row in layer:
        shape = row.GetGeometryRef().Clone()
        shape.Transform(project)
        yield row.items(), geo.from_wkb(bytes(shape.ExportToWkb()))


def geometry(path):
    hubs = defaultdict(list)
    with ogr.Open(str(path), 0) as db:
        fields = {}
        districts = set()
        for row, shape in projected(db, "farm_plots"):
            if row["land_use"] != "cropland" or not shape.is_valid or shape.is_empty:
                raise ValueError(f"Check mapped field {row['area_id']}")
            fields[row["area_id"]] = shape
            districts.add(row["district_code"])
        if len(fields) != 844 or districts != {"XS-0202"}:
            raise ValueError("Check extent of valley mapping")
        centres = {r["place_id"]: shape for r, shape in projected(db, "places")}
        stops = {
            r["id"]: shape
            for r, shape in projected(db, "net_stops")
            if r["kind"] == "place"
        }
        roads = [
            shape
            for r, shape in projected(db, "net_edges")
            if r["class"] in ("main road", "local road", "causeway")
            and r["dry_vehicle"]
            and r["rainy_vehicle"]
        ]
        for r in db.GetLayerByName("services"):
            if r["category"] in ("economy", "transport"):
                hubs[r["settlementId"]].append((r["id"], r["kind"]))
    return fields, centres, stops, geo.STRtree(roads), hubs


def sources(reference, population):
    if digest(reference / "SHA256SUMS") != ph.G2:
        raise ValueError("Expected the sealed G2 reference")
    for folder, files in (
        (reference, ("solmara.gpkg", "climate/places.csv")),
        (population, ("population.json", "places.csv", "access/places.csv")),
    ):
        hashes = set((folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
        for file in files:
            if f"{digest(folder / file)}  {file}" not in hashes:
                raise ValueError(f"Different or missing {file}")
    check_identity(read(population / "population.json"))

    def indexed(path):
        rows = list(ph.read_csv(path))
        data = {r["place_id"]: r for r in rows}
        if len(data) != 415 or len(data) != len(rows):
            raise ValueError(f"Incomplete or repeated settlement in {path.name}")
        return data

    places = indexed(population / "places.csv")
    climate = indexed(reference / "climate/places.csv")
    access = indexed(population / "access/places.csv")
    for key, p in places.items():
        weather = climate[key]
        if (
            p["zone"] != weather["livelihood_zone"]
            or p["residents"] != access[key]["residents"]
            or p["residents"] != weather["residents"]
            or p["households"] != weather["households"]
            or p["district_code"] != weather["district_code"]
        ):
            raise ValueError(f"Different place controls at {key}")
        places[key] = dict(
            place_id=key,
            name=p["name"],
            district_code=p["district_code"],
            commune_code=p["commune_code"],
            zone=p["zone"],
            place_type=p["place_type"],
            residents=int(p["residents"]),
            households=int(p["households"]),
            **{k: float(weather[k]) for k in CLIMATE},
            **{k: int(access[key][k]) for k in ACCESS},
        )
    return places


def measure(path, places):
    fields, centres, stops, roads, hubs = geometry(path)
    if places.keys() != centres.keys() or centres.keys() != stops.keys():
        raise ValueError("Incomplete G2 centres or stops")
    routers = Router(path)
    urban = {
        key: centres[key]
        for key, row in places.items()
        if row["place_type"] in ph.URBAN
    }
    dry = routers.targets(urban, season="dry")
    rainy = routers.targets(urban, season="rainy")
    land = routers.targets(urban, season="rainy", closed=("FR-01", "FR-02"))
    footprint = geo.union_all(list(fields.values()))
    field_keys = list(fields)
    field_tree = geo.STRtree(list(fields.values()))
    circles = defaultdict(list)
    for key, p in places.items():
        point = centres[key]
        nearest = field_keys[field_tree.nearest(point)]
        farm_m = point.distance(fields[nearest])
        urban_m, urban_id = min(
            (point.distance(town), target) for target, town in urban.items()
        )
        local = sorted(hubs[key])
        p.update(
            stop_offset_m=round(point.distance(stops[key]), 3),
            road_m=round(point.distance(roads.geometries[roads.nearest(point)]), 3),
            urban_m=round(urban_m, 3),
            urban_id=urban_id,
            urban_rainy_min=round(rainy[key][0], 6),
            urban_rainy_id=rainy[key][3],
            urban_rainy_m=round(point.distance(urban[rainy[key][3]]), 3),
            urban_dry_min=round(dry[key][0], 6),
            urban_dry_id=dry[key][3],
            town_requires_ferry=int(key not in land),
            hub_ids="|".join(s[0] for s in local),
            hub_kinds="|".join(s[1] for s in local),
            farm_id=nearest,
            farm_m=round(farm_m, 3),
        )
        for r in RADII:
            area = 0.0
            if farm_m <= r:
                circles[r].append(ring(point, r))
                area = cropped_ha(footprint, point, r)
            p[f"farm_ha_{r}"] = round(area, 5)
        p["flags"] = "|".join(flags(p))
    totals = dict(
        farm_plots=len(fields),
        cropland_ha=round(footprint.area / 10000, 5),
        plot_districts=["XS-0202"],
        hubs=sum(map(len, hubs.values())),
        urban_centres=len(urban),
    )
    for r in RADII:
        unique = footprint.intersection(geo.union_all(circles[r])).area
        totals[f"unique_ha_{r}"] = round(unique / 10000, 5)
    return totals


def sizes(rows):
    return dict(
        places=len(rows),
        residents=sum(p["residents"] for p in rows),
        households=sum(p["households"] for p in rows),
    )


def sensitivity(rows):
    for flag, (field, values) in SCREENS.items():
        for threshold in values:
            selected = [p for p in rows if flag in flags(p, **{flag: threshold})]
            yield dict(
                flag=flag,
                field=field,
                threshold=threshold,
                base=int(threshold == values[1]),
                **sizes(selected),
            )


def by_zone(rows):
    for zone in sorted({p["zone"] for p in rows}):
        local = [p for p in rows if p["zone"] == zone]
        yield dict(
            zone=zone,
            **sizes(local),
            with_hub=sum(bool(p["hub_ids"]) for p in local),
            farm_within_2km=sum(p["farm_m"] <= 2000 for p in local),
            sea_within_2km=sum(p["sea_m"] <= 2000 for p in local),
            **{
                f"median_{k}": round(median(p[k] for p in local), 3)
                for k in (*CLIMATE, "road_m", "urban_rainy_min")
            },
            **{k: sum(p[k] for p in local) for k in ACCESS},
        )


def build(reference: Path, population: Path, out: Path):
    folder = out / "setting"
    if folder.exists() or any(
        parent.resolve() in folder.resolve().parents
        for parent in (reference, population)
    ):
        raise FileExistsError("Use a fresh setting folder outside the inputs")
    places = sources(reference, population)
    totals = measure(reference / "solmara.gpkg", places)
    rows = [places[key] for key in sorted(places)]
    checks = list(sensitivity(rows))
    summary = dict(
        edition="2026.8-I1",
        reference_manifest_sha256=ph.G2,
        population_manifest_sha256=digest(population / "SHA256SUMS"),
        **sizes(rows),
        **totals,
        review={r["flag"]: r["places"] for r in checks if r["base"]},
        different_urban=sum(p["urban_id"] != p["urban_rainy_id"] for p in rows),
        ferry_only=sum(p["town_requires_ferry"] for p in rows),
        coverage="Illustrative Marindi fields only. Overlapping buffers cannot be added.",
    )
    folder.mkdir()
    ph.write_csv(folder / "places.csv", rows)
    ph.write_csv(folder / "sensitivity.csv", checks)
    ph.write_csv(folder / "zones.csv", by_zone(rows))
    ph.write_json(folder / "summary.json", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reference", type=Path, default=ph.ROOT / "data/reference")
    cli.add_argument("--population", type=Path, default=ph.ROOT / "data/population")
    args = cli.parse_args()
    result = build(args.reference, args.population, args.out)
    print(
        result["places"],
        "places,",
        result["farm_plots"],
        "illustrative cropland polygons",
    )
