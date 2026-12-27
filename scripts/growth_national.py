"""Build the 415-place G2 history from the field atlas and the six G1 pilots."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing, redirect_stdout
from dataclasses import dataclass
import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import traceback

import sqlite3
from osgeo import gdal, ogr
import shapely as s

from address_build import Atlas, Layer, DATA, rows, geom, projected, put, package, parts
from growth_build import LAYERS, build_place, read, digest
from growth_model import KEYS
from place_setting import grades, grid, screen

FIELD = DATA / "field"
COUNTRY = FIELD / "solmara.gpkg"
REGISTER = FIELD / "addresses/addresses.gpkg"
HOMES = REGISTER.with_name("housing.gpkg")
PILOTS = DATA / "growth/growth.gpkg"
TERRACES = FIELD / "terraces/terraces.csv"
TABLES = dict(
    LAYERS,
    localities=(
        "Point",
        "id name district commune zone style foot:i residents:i households:i",
    ),
)


@dataclass(frozen=True)
class Pattern:
    style: str
    spacing: tuple
    density: int
    early: float
    margin: float
    urban: bool = False
    foot: bool = False
    hill: bool = False
    shore: bool = False


def profile(place, sea, elevation):
    """Geography can override a commune's broad livelihood designation."""
    zone = place["zone"]
    near = sea <= 2000 and elevation < 100
    if zone == "remote-highland":
        return Pattern("Hillside paths", (77, 51), 17, 0.68, 0.65, foot=True, hill=True)
    if zone == "outer-island":
        return Pattern(
            "Island footpaths", (66, 54), 18, 0.58, 1.3, foot=True, shore=near
        )
    if zone == "coastal-fishing":
        if near:
            return Pattern("Shoreline lanes", (83, 53), 19, 0.52, 1.1, shore=True)
        return Pattern("Inland gardens", (85, 70), 16, 0.53, 1.4)
    if zone == "irrigated-farming":
        return Pattern("Irrigated plots", (92, 56), 17, 0.48, 1.2)
    if zone == "rural-smallholder":
        return Pattern("Farm tracks", (94, 74), 15, 0.54, 1.5)
    if zone == "metropolitan":
        return Pattern("Urban infill", (67, 55), 28, 0.34, 0.4, urban=True)
    if zone == "peri-urban":
        return Pattern("Outer neighbourhoods", (78, 60), 22, 0.28, 0.8)
    if zone == "industrial-port":
        return Pattern(
            "Port approaches" if near else "Industrial streets",
            (82, 56),
            24,
            0.39,
            0.66,
            urban=True,
        )
    if zone == "market-town":
        return Pattern(
            "Market streets", (71, 60), 23, 0.46, 0.7, urban=place["households"] >= 1000
        )
    raise ValueError(f"Unknown zone {zone}")


def field_inputs():
    manifest = {
        name: sha
        for sha, name in (
            r.split("  ", 1) for r in (FIELD / "SHA256SUMS").read_text().splitlines()
        )
    }
    result = {}
    for name, p in [("2026.8", COUNTRY), ("2026.8-A3", REGISTER), ("2026.8-H2", HOMES)]:
        result[name] = digest(p)
        if result[name] != manifest[p.relative_to(FIELD).as_posix()]:
            raise ValueError(f"{name} differs from field manifest")
    if digest(TERRACES) != manifest["terraces/terraces.csv"]:
        raise ValueError("Unmatched terraced plots")
    result["2026.7-G1"] = digest(PILOTS)
    if (
        result["2026.7-G1"]
        != "4679d3675dd122e0c2754fc6a605eb9d4bde42338ebc91872b11e3ed49196a55"
    ):
        raise ValueError("Unpack the original six G1 pilots")
    with closing(read(REGISTER)) as db, closing(read(HOMES)) as h:
        if tuple(db.execute("select version,sha256 from edition").fetchone()) != (
            "2026.8-A3",
            result["2026.8"],
        ) or tuple(
            h.execute("select version,parent,sha256 from housing_edition").fetchone()
        ) != ("2026.8-H2", "2026.8-A3", result["2026.8-A3"]):
            raise ValueError("G2 requires a matched field edition")
    return result


class FieldAtlas(Atlas):
    register = REGISTER
    housing = HOMES

    def __init__(self, country, src):
        super().__init__(country)
        self.pins = {
            r[0]
            for r in src.execute("""select parcel_id from structures where id in
            (select building_id from doors where id in (select context_door_id from address_cases union select target_door_id from address_cases union select door_id from address_aliases)
            or basis!='generated' or site_id is not null)""")
        }
        with TERRACES.open() as f:
            self.pins.update(row["parcel_id"] for row in csv.DictReader(f))
        self.areas = Layer((k, z["residential"]) for k, z in self.zones.items())
        self.dem = grid("elevation")
        # A shared suffix can occur in thousands of pilot walks. Deduplicate
        # segments before offsetting them at the edge of a neighbouring town.
        with closing(read(PILOTS)) as pilots:
            self.paths = s.STRtree(
                [
                    geom(r[0])
                    for t in ("walks", "lanes")
                    for r in pilots.execute(f"select geom from {t}")
                ]
            )

    def reserve_walks(self, area):
        hits = self.paths.query(area, predicate="intersects")
        if not len(hits):
            return area
        segments = set()
        for line in self.paths.geometries[hits]:
            xy = list(line.coords)
            segments.update(zip(xy, xy[1:]))
        paths = s.multilinestrings(sorted(segments))
        return area.difference(paths.intersection(area).buffer(0.9, quad_segs=2))

    def suitable(self, xy):
        return ~screen(grades(s.points(xy), *self.dem))[0]

    def neighbours(self, key, extent):
        # Even when run in parallel, keep walks out of adjacent residential areas.
        return [
            g.intersection(extent) for k, g in self.areas.within(extent) if k != key
        ]

    def pattern(self, p):
        c = geom(p["geom"])
        return profile(p, c.distance(self.coast), self.elevation.at(c.x, c.y))


def pilot_edges(roads, ends):
    """Retain the destination wherever possible. Match retired segments at the exact endpoint."""
    keys = list(roads)
    tree = s.STRtree(list(roads.values()))
    out = []
    for name, pt in ends:
        if name in roads and pt.distance(roads[name]) < 0.001:
            out.append(name)
            continue
        hits = tree.query(pt, predicate="dwithin", distance=0.001)
        if not len(hits):
            raise ValueError(f"Unmatched field endpoint on {name}")
        out.append(min(keys[i] for i in hits))
    return out


def copy_sites(db, source, tables):
    db.execute(
        "attach database ? as imported", (source.resolve().as_uri() + "?mode=ro",)
    )
    for name in tables:
        fields = ",".join(
            "[" + r[1] + "]"
            for r in db.execute(f"pragma table_info({name})")
            if r[1] != "fid"
        )
        db.execute(
            f"insert into {name}({fields}) select {fields} from imported.{name} order by fid"
        )
        extent = db.execute(
            "select min_x,min_y,max_x,max_y from imported.gpkg_contents where table_name=?",
            (name,),
        ).fetchone()
        if extent[0] is not None:
            db.execute(
                """update gpkg_contents set min_x=min(coalesce(min_x,?),?),min_y=min(coalesce(min_y,?),?),
                    max_x=max(coalesce(max_x,?),?),max_y=max(coalesce(max_y,?),?) where table_name=?""",
                (*[v for x in extent for v in (x, x)], name),
            )
    db.commit()
    db.execute("detach database imported")


def import_pilots(db, country, src):
    copy_sites(db, PILOTS, LAYERS)
    # The field release replaces Marindi's through-lines with a perimeter.
    # Retain exact G1 coordinates for every gate and walk.
    k = "ST-0516"
    gates = [geom(r["geom"]) for r in rows(db, "gates", k)]
    bounds = s.box(*s.total_bounds(gates))
    streams = Layer(projected(country, "water_reaches"))
    extent = bounds.buffer(1050 if streams.within(bounds) else 480)
    roads = {}
    axes = []
    for r, g in projected(country, "net_edges"):
        if (
            r["kind"] in ("ferry", "approach")
            or r["class"] in ("causeway", "ferry")
            or r["dry_walk_min"] is None
            or r["name"] == "Edor visiting office path"
            or not g.intersects(extent)
        ):
            continue
        roads[r["id"]] = g
        for line in parts(g.intersection(extent), "LineString"):
            axes.append(
                (
                    line,
                    f"{k}-T{len(axes) + 1:05d}",
                    k,
                    r["id"],
                    "trail" if r["class"] == "trail" else "road",
                    r["name"] or "",
                )
            )
    db.execute("delete from axes where place_id=?", (k,))
    put(db, "axes", axes)
    linked = dict(
        src.execute("select door_id,edge_id from walks where place_id=?", (k,))
    )
    walks = list(rows(db, "walks", k))
    ends = [
        (
            linked[w["door_id"]]
            if w["door_id"] in ("D-0516-10948", "D-0516-10948X")
            else w["edge_id"],
            s.get_point(geom(w["geom"]), -1),
        )
        for w in walks
    ]
    edges = pilot_edges(roads, ends)
    db.executemany(
        "update walks set edge_id=? where id=?",
        [
            (edge, r["id"])
            for edge, r in zip(edges, walks, strict=True)
            if edge != r["edge_id"]
        ],
    )
    db.commit()


def start_worker():
    global atlas, registry
    gdal.UseExceptions()
    ogr.UseExceptions()
    registry = read(REGISTER)
    registry.execute("attach database ? as h", (HOMES.resolve().as_uri() + "?mode=ro",))
    atlas = FieldAtlas(read(COUNTRY), registry)


def generate(item):
    key, folder = item
    p = registry.execute("select * from localities where id=?", (key,)).fetchone()
    info = io.StringIO()
    try:
        with (
            closing(package(folder / (key + ".gpkg"), LAYERS, {})) as db,
            redirect_stdout(info),
        ):
            build_place(db, registry, atlas, p, atlas.pattern(p))
            db.commit()
    except Exception:
        return key, traceback.format_exc()
    return key, None


def index_layers(path):
    with gdal.OpenEx(str(path), gdal.OF_VECTOR | gdal.OF_UPDATE) as ds:
        for name in TABLES:
            with ds.ExecuteSQL(f"select CreateSpatialIndex('{name}','geom')") as result:
                if result.GetNextFeature()[0] != 1:
                    raise RuntimeError(f"No RTree for {name}")
    clear_snapshot_counts(path)


def clear_snapshot_counts(path):
    # QGIS can return a cached whole-table count for a filtered, large
    # GeoPackage layer. Leave the optional count unknown for dated layers.
    with closing(sqlite3.connect(path)) as db:
        db.execute("""update gpkg_ogr_contents set feature_count=NULL
            where table_name in ('lots','structures','lanes')""")
        db.commit()


def districts(path):
    """Include the field coastline and district boundaries for the country view."""
    with (
        closing(read(COUNTRY)) as country,
        gdal.OpenEx(str(path), gdal.OF_VECTOR | gdal.OF_UPDATE) as ds,
    ):
        crs = ds.GetLayerByName("localities").GetSpatialRef().Clone()
        layer = ds.CreateLayer("districts", crs, ogr.wkbMultiPolygon)
        for field in ("id", "name"):
            layer.CreateField(ogr.FieldDefn(field, ogr.OFTString))
        for r, g in projected(country, "adm2"):
            feature = ogr.Feature(layer.GetLayerDefn())
            feature.SetField("id", r["adm2_pcode"])
            feature.SetField("name", r["adm2_name"])
            feature.SetGeometry(ogr.CreateGeometryFromWkb(g.wkb))
            layer.CreateFeature(feature)
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "update gpkg_contents set last_change='2026-01-01T00:00:00.000Z' where table_name='districts'"
        )
        db.commit()


def build(directory, workers, only):
    gdal.UseExceptions()
    ogr.UseExceptions()
    inputs = field_inputs()
    directory.mkdir(exist_ok=True, parents=True)
    path = directory / "growth.gpkg"
    package(path, TABLES, {}).close()
    with (
        closing(read(REGISTER)) as src,
        closing(read(COUNTRY)) as country,
        closing(sqlite3.connect(path.resolve().as_uri(), uri=True)) as db,
    ):
        db.row_factory = sqlite3.Row
        places = {p["id"]: p for p in rows(src, "localities")}
        if len(places) != 415 or (only and not set(only) <= places.keys()):
            raise ValueError("Invalid settlement selection")
        db.execute(
            "create table inputs (fid INTEGER PRIMARY KEY,edition TEXT UNIQUE,sha256 TEXT)"
        )
        db.executemany("insert into inputs values(NULL,?,?)", inputs.items())
        db.execute(
            "insert into gpkg_contents(table_name,data_type,identifier) values('inputs','attributes','inputs')"
        )
        pilots = not only or bool(set(only) & set(KEYS))
        if pilots:
            import_pilots(db, country, src)
        todo = sorted(
            set(only or places) - set(KEYS), key=lambda k: (-places[k]["households"], k)
        )
        failures = []
        with (
            TemporaryDirectory(dir=directory) as tmp,
            ProcessPoolExecutor(max_workers=workers, initializer=start_worker) as pool,
        ):
            jobs = [(key, Path(tmp)) for key in todo]
            for i, (k, error) in enumerate(pool.map(generate, jobs), 1):
                if error:
                    print(k, error, flush=True)
                    failures.append(k)
                else:
                    copy_sites(db, Path(tmp) / (k + ".gpkg"), LAYERS)
                if i % 20 == 0 or i == len(todo):
                    print(
                        i,
                        len(todo),
                        "places processed",
                        len(failures),
                        "failures",
                        flush=True,
                    )
        locator = FieldAtlas(country, src)
        local = []
        for k in sorted((set(todo) - set(failures)) | (set(KEYS) if pilots else set())):
            p = places[k]
            pattern = locator.pattern(p)
            local.append(
                (
                    geom(p["geom"]),
                    k,
                    p["name"],
                    p["district"],
                    p["commune"],
                    p["zone"],
                    pattern.style,
                    int(pattern.foot),
                    p["residents"],
                    p["households"],
                )
            )
        put(db, "localities", local)
        db.execute("update gpkg_contents set last_change='2026-01-01T00:00:00.000Z'")
        db.commit()
        if failures:
            raise RuntimeError(f"Unbuilt settlements {failures}")
    index_layers(path)
    districts(path)
    print("G2", len(local), "settlements", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--places",
        nargs="+",
        help="Build a diagnostic subset. The six pilots travel together.",
    )
    args = parser.parse_args()
    build(args.directory, args.workers, args.places)
