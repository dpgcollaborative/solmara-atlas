"""Build G2's offline studies and two drawings of the same national sample."""

import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from osgeo import gdal, ogr
from osgeo_utils.samples import validate_gpkg

import field_chart
import field_trips
import map_view
import national_catalog as nc

DATA = nc.ROOT / "data"
FIELD = DATA / "field"
MANIFEST = "31de66d7fefdabed99630cf9ca2d9cd60fa33f50bfcb672c95fbe3f0072c4a41"
VERSION = "2026.8-G2"
WALKS = "Five households use new walks from their A4 doors. The home_access layer in solmara.gpkg records their paths to the regional network."


def _inputs(field, refresh):
    """Reuse the field drawing and crossing scenarios only on the same geography."""
    if nc.sha(FIELD / "SHA256SUMS") != MANIFEST:
        raise ValueError("Unexpected 2026.8 field manifest")
    hashes = {
        name: digest
        for digest, name in (
            line.split("  ", 1)
            for line in (FIELD / "SHA256SUMS").read_text().splitlines()
        )
    }
    inherited = {
        name: digest
        for name, digest in hashes.items()
        if name in ("solmara.gpkg", "Crossings.html") or name.startswith("cartography/")
    }
    nc.validate_sources(FIELD, inherited)
    if not refresh:
        nc.validate_sources(field, {"Crossings.html": hashes["Crossings.html"]})
    if json.loads((field / "summary.json").read_text())["release"] != VERSION:
        raise ValueError("Expected the G2 summary")
    with (
        closing(nc.read(field / "solmara.gpkg")) as db,
        closing(nc.read(FIELD / "solmara.gpkg")) as old,
    ):
        if db.execute(
            "SELECT id,parent FROM model_releases ORDER BY fid DESC LIMIT 1"
        ).fetchone() != (VERSION, "2026.8"):
            raise ValueError("Expected the national G2 model on the field network")
        for table in (
            "net_edges",
            "net_stops",
            "net_crossings",
            "places",
            "services",
            "water_reaches",
            "islands",
            "lakes",
        ):
            if list(nc.rows(db, table)) != list(nc.rows(old, table)):
                raise ValueError(
                    f"Cannot reuse field cartography after changes to {table}"
                )
        # A fresh access export carries the original template stamp. Compare
        # the actual per-season figures before giving it the new edition name.
        html = (field / "Access.html").read_text()
        tag = '<script type="application/json" id="model">'
        access = json.loads(html.split(tag, 1)[1].split("</script>", 1)[0])["places"]
        rows = db.execute("""
            SELECT place_id,season,
                   sum(CASE WHEN minutes<=30 THEN residents ELSE 0 END),
                   sum(CASE WHEN minutes<=60 THEN residents ELSE 0 END),
                   sum(CASE WHEN minutes<=120 THEN residents ELSE 0 END),
                   sum(CASE WHEN minutes IS NULL THEN residents ELSE 0 END)
            FROM walk_access GROUP BY place_id,season
        """).fetchall()
        if len(rows) != 830 or any(access[k][s] != counts for k, s, *counts in rows):
            raise ValueError("Access.html does not carry the G2 weighted walks")
        retired = dict(
            db.execute("""
            SELECT e.id,h.id FROM net_edges e JOIN home_access h ON h.id=e.name
            WHERE e.kind='approach' ORDER BY e.id
        """)
        )
        if len(retired) != 5 or len(set(retired.values())) != 5:
            raise ValueError("Expected five superseded household approaches")
    return inherited, retired


def _backdrops(stage, retired):
    """Redraw land roads in the original 100 m pixel grid. Preserve all journey results."""
    with gdal.Open(str(DATA / "national/elevation_100m.tif")) as dem:
        gt = gdal.InvGeoTransform(dem.GetGeoTransform())

    def point(x, y, *_):
        return "%g,%g" % tuple(round(v, 1) for v in gdal.ApplyGeoTransform(gt, x, y))

    local, roads = [], []
    with ogr.Open(str(stage / "solmara.gpkg")) as db:
        for f in db.GetLayerByName("net_edges"):
            if f["id"] in retired or f["class"] not in (
                "main road",
                "local road",
                "causeway",
            ):
                continue
            path = "M" + " ".join(point(*p) for p in f.geometry().GetPoints())
            roads.append(path)
            if f["class"] != "main road" and not f["modelled"]:
                local.append(path)
    for name, key in (
        ("Simulations.html", "data"),
        ("Access.html", "model"),
        ("Crossings.html", "atlas"),
    ):
        page = stage / name
        html = page.read_text()
        start = html.index(">", html.index(f'id="{key}"')) + 1
        end = html.index("</script>", start)
        obj = json.loads(html[start:end])
        if key == "atlas":
            obj["roads"] = "".join(roads)
        else:
            obj["roads"][0] = "".join(local)
        packed = json.dumps(
            obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).replace("<", "\\u003c")
        page.write_text(html[:start] + packed + html[end:])


def _studies(field, stage, retired):
    # The original renderer expects sibling national and runoff directories.
    # Place them under the temporary root, independent of the caller's layout.
    if not (DATA / "studies/runoff").is_dir():
        raise FileNotFoundError(DATA / "studies/runoff")
    (stage.parent / "studies").symlink_to(DATA / "studies", target_is_directory=True)
    national = stage.parent / "national"
    national.mkdir()
    (national / "national.gpkg").symlink_to(field / "solmara.gpkg")
    for name in ("elevation_100m.tif", "marindi_25m.tif", "orvan_25m.tif"):
        (national / name).symlink_to(DATA / "national" / name)
    for name in ("solmara.gpkg", "summary.json"):
        (stage / name).symlink_to(field / name)
    shutil.copyfile(field / "Access.html", stage / "Access.html")
    shutil.copyfile(FIELD / "Crossings.html", stage / "Crossings.html")
    field_trips.context(stage)
    for raster in (stage / "basemaps").iterdir():
        if nc.sha(raster) != nc.sha(field / "basemaps" / raster.name):
            raise ValueError(f"Study basemap differs from field input {raster.name}")
    for name, old, new in (
        ("Access.html", "2026.8</small>", f"{VERSION}</small>"),
        ("Crossings.html", '"version":"2026.8"', f'"version":"{VERSION}"'),
        (
            "Simulations.html",
            "A directed 100 m travel grid reproduces the previous AccessMod study and uses the revised roads.",
            "A 100 m travel grid estimates journeys over land from 16,326 weighted G2 residential locations.",
        ),
        (
            "Simulations.html",
            "<strong>Routes.</strong>",
            f"<strong>Routes.</strong> {WALKS} The map omits individual walking paths.",
        ),
    ):
        page = stage / name
        html = page.read_text()
        if name == "Access.html" and html.count(new) == 1:
            continue
        if html.count(old) != 1:
            raise ValueError(f"Unexpected study template in {name}")
        page.write_text(html.replace(old, new))
    _backdrops(stage, retired)
    with (
        ZipFile(stage / "Studies.qgz") as src,
        ZipFile(stage / "G2.qgz", "x") as dst,
    ):
        for entry in src.infolist():
            raw = src.read(entry)
            if entry.filename.endswith(".qgs"):
                if b"2026.8 service" not in raw:
                    raise ValueError("Unexpected Studies.qgz title")
                raw = raw.replace(b"2026.8 service", f"{VERSION} service".encode())
                # The project points at the unchanged regional graph. Hide
                # the retired stubs in the land layer, leaving ferries alone.
                source = b"./solmara.gpkg|layername=net_edges"
                subset = (
                    "|subset=id NOT IN (" + ",".join(f"'{k}'" for k in retired) + ")"
                ).encode()
                for suffix in (b'"', b"<"):
                    raw = raw.replace(source + suffix, source + subset + suffix)
            dst.writestr(entry, raw)
    (stage / "G2.qgz").replace(stage / "Studies.qgz")


def _chart(folder, package, retired):
    """Substitute the metric A4 walks in the display copy only."""
    path = folder / "chart.gpkg"
    with ogr.Open(str(package)) as db:
        walks = {
            f["id"]: f.geometry().Clone() for f in db.GetLayerByName("home_access")
        }
    with ogr.Open(str(path), 1) as db:
        roads = db.GetLayerByName("roads")
        changed = [f for f in roads if f["id"] in retired]
        if len(changed) != len(retired) or walks.keys() != set(retired.values()):
            raise ValueError("Missing G2 household approach")
        db.StartTransaction()
        for f in changed:
            home = retired[f["id"]]
            f["id"] = "home/" + home
            f["class"] = "trail"
            f.SetGeometry(walks[home])
            roads.SetFeature(f)
        db.CommitTransaction()
    # OGR timestamps writes with the wall clock. Preserve the source
    # revision timestamp so a refresh of the same model is byte-identical.
    with closing(nc.read(package)) as src, closing(sqlite3.connect(path)) as db, db:
        stamp = src.execute(
            "SELECT last_change FROM gpkg_contents WHERE table_name='home_access'"
        ).fetchone()
        db.execute(
            "UPDATE gpkg_contents SET last_change=? WHERE table_name='roads'", stamp
        )
    errors = validate_gpkg.check(
        str(path), abort_at_first_error=False, extra_checks=True, warning_as_error=True
    )
    if errors:
        raise ValueError(str(errors[:3]))


def _linework(folder, package, retired):
    # The chart contains no buildings. Rebuild the viewer's 2 km roof
    # tiles from the national sample instead of inheriting field footprints.
    page = (FIELD / "cartography/Linework.html").read_text()
    before, body = page.split(field_chart.TAG)
    raw, after = body.split("</script>", 1)
    drawing = json.loads(raw)

    def category(row):
        if row["id"] in retired:
            return None
        if row["class"] == "trail":
            return "trail"
        if row["kind"] in ("street", "street_link") and row["name"] != "Market Square":
            return "street"
        return row["class"]

    reference, refined = drawing["maps"]
    tiles = defaultdict(list)
    with ogr.Open(str(package)) as db:
        buildings = map_view.read(db, "buildings", False)[1]
        reference["roads"] = map_view.group(db, "net_edges", category)
        reference["roads"]["trail"] += map_view.group(
            db, "home_access", lambda _: "trail"
        )["trail"]
    with ogr.Open(str(folder / "chart.gpkg")) as db:
        refined["roads"] = map_view.group(db, "roads", category)
    for g in buildings:
        x, y = map_view.xy(g.centroid)
        tiles[x // 2000, y // 2000].append(map_view.path(g))
    drawing["roofs"] = [
        [x * 2000, y * 2000, "".join(paths)] for (x, y), paths in tiles.items()
    ]
    before = (
        before.replace("Solmara · 2026.8", f"Solmara · {VERSION}")
        .replace(
            "Both views show the 2026.8 network around Marindi Market Hall.",
            f"Both views show the G2 sample buildings and the 2026.8 regional network. {WALKS}",
        )
        .replace(
            "the original entrances, crossings and river mouths",
            "the regional crossings and river mouths",
        )
    )
    packed = json.dumps(
        drawing, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    (folder / "Linework.html").write_text(
        before + field_chart.TAG + packed + "</script>" + after
    )
    return len(buildings)


def build(field: Path):
    """Add the G2 studies and chart to a fresh reference staging directory."""
    field = Path(field).resolve()
    for name in ("cartography", "Studies.qgz", "Simulations.html", "SHA256SUMS"):
        if (field / name).exists():
            raise FileExistsError(field / name)
    return _render(field, False)


def refresh(field: Path):
    """Redraw an unsealed G2 staging copy using its existing access results."""
    field = Path(field).resolve()
    if (
        field.is_relative_to(DATA)
        or (field / "SHA256SUMS").exists()
        or (field / "cartography").is_symlink()
    ):
        raise ValueError("Refresh only an unsealed staging copy outside data")
    return _render(field, True)


def _render(field, refresh):
    inherited, retired = _inputs(field, refresh)
    with TemporaryDirectory(dir=field) as work:
        stage = Path(work) / "reference"
        stage.mkdir()
        _studies(field, stage, retired)
        folder = stage / "cartography"
        folder.mkdir()
        for name in ("Chart.qgz", "chart.gpkg"):
            shutil.copyfile(FIELD / "cartography" / name, folder / name)
        package = stage / "solmara.gpkg"
        _chart(folder, package, retired)
        roofs = _linework(folder, package, retired)
        field_chart._simulations(folder, package)
        audit = dict(
            parent=VERSION,
            drawing_parent="2026.8",
            description=f"G2 sample buildings and hospital results on the unchanged field network. {WALKS} The refined shoreline is illustrative.",
            replaced={k: "home/" + v for k, v in retired.items()},
            inputs={
                name: nc.sha(stage / name)
                for name in ("solmara.gpkg", "Simulations.html")
            },
            inherited=inherited,
            gpkg_sha256=nc.sha(folder / "chart.gpkg"),
            roads=1280,
            buildings=roofs,
        )
        nc.write(folder / "audit.json", audit)
        nc.seal(folder, list(folder.iterdir()))
        if refresh:
            for path in folder.iterdir():
                path.replace(field / "cartography" / path.name)
        else:
            folder.replace(field / "cartography")
        for name in (
            "Studies.qgz",
            "Simulations.html",
            "Access.html",
            "Crossings.html",
        ):
            (stage / name).replace(field / name)
    return audit


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    cli.add_argument("--refresh", action="store_true")
    options = cli.parse_args()
    (refresh if options.refresh else build)(options.field)
