"""Refresh the chart for 2026.8 while preserving the original drawing archive."""

import argparse
from contextlib import closing
import importlib.util
import json
from pathlib import Path
import shutil
from zipfile import ZipFile

from osgeo import ogr
from osgeo_utils.samples import validate_gpkg

import map_view
import national_catalog as nc
import site_market

SOURCE = map_view.ROOT / "data/cartography"
RELEASE = "2026.8"
BASE = "2026.7"
TAG = '<script id="data" type="application/json">'


def _check_graph(package, patch):
    """The market update can reuse the national drawing only on this graph."""
    with closing(nc.read(package)) as db:
        release = db.execute(
            "SELECT id,parent FROM model_releases ORDER BY fid DESC LIMIT 1"
        ).fetchone()
        if release != (RELEASE, BASE):
            raise ValueError("Expected the field atlas on the 2026.7 geography")

    def edges(path):
        with ogr.Open(str(path)) as db:
            return {
                r["id"]: (r, g)
                for r, g in zip(*map_view.read(db, "net_edges"), strict=True)
            }

    original = edges(map_view.PACKAGE)
    updated = edges(package)
    if (
        original.keys() - updated.keys() != patch.remove_edges
        or updated.keys() - original.keys() != patch.edges.keys()
    ):
        raise ValueError("Unexpected change to the market network")
    for key, (row, line) in updated.items():
        expected, geometry = patch.edges[key] if key in patch.edges else original[key]
        if not geometry.equals_exact(line, 1e-5) or any(
            row[k] != expected[k]
            for k in ("kind", "name", "class", "modelled", "from_node", "to_node")
        ):
            raise ValueError(f"Unmatched field alignment {key}")


def _chart(folder, patch):
    package = folder / "chart.gpkg"
    shutil.copyfile(SOURCE / "chart.gpkg", package)
    with ogr.Open(str(package), 1) as db:
        roads = db.GetLayerByName("roads")
        changes = [r.GetFID() for r in roads if r["id"] in patch.remove_edges]
        if len(changes) != len(patch.remove_edges):
            raise ValueError("Chart is missing market arrivals")
        db.StartTransaction()
        for fid in changes:
            roads.DeleteFeature(fid)
        # Reuse the exact projected lines. A new smoothing pass here would
        # drift from the doors, square and bridge approaches.
        for key, (row, g) in sorted(patch.edges.items()):
            feature = ogr.Feature(roads.GetLayerDefn())
            for k in ("id", "kind", "name", "class", "modelled"):
                if row[k] is not None:
                    feature.SetField(k, row[k])
            feature.SetGeometry(ogr.CreateGeometryFromWkb(g.wkb))
            roads.CreateFeature(feature)
        db.CommitTransaction()
    errors = validate_gpkg.check(
        str(package),
        abort_at_first_error=False,
        extra_checks=True,
        warning_as_error=True,
    )
    if errors:
        raise ValueError(str(errors[:3]))


def _project(folder):
    # The perimeter carries through traffic. Keep it visible even where the
    # scale-dependent street rule hides the rest of the town.
    with (
        ZipFile(SOURCE / "Chart.qgz") as src,
        ZipFile(folder / "Chart.qgz", "x") as dst,
    ):
        for entry in src.infolist():
            raw = src.read(entry)
            if entry.filename.endswith(".qgs"):
                for kind, rule in (
                    ("kind='alignment'", "(kind='alignment' OR name='Market Square')"),
                    (
                        "kind!='alignment'",
                        "(kind!='alignment' AND coalesce(name,'')!='Market Square')",
                    ),
                ):
                    prefix = "class='local road' AND "
                    token = (prefix + kind).encode()
                    if raw.count(token) != 1:
                        raise ValueError("Unexpected QGIS street rule")
                    raw = raw.replace(token, (prefix + rule).encode())
            dst.writestr(entry, raw)


def _drawing(folder, package, drawing):
    def category(row):
        if row["class"] == "trail":
            return "trail"
        if row["kind"] in ("street", "street_link") and row["name"] != "Market Square":
            return "street"
        return row["class"]

    for view, path, name in zip(
        drawing["maps"],
        (package, folder / "chart.gpkg"),
        ("net_edges", "roads"),
        strict=True,
    ):
        with ogr.Open(str(path)) as db:
            view["roads"] = map_view.group(db, name, category)
    packed = json.dumps(
        drawing, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    html = Path(map_view.__file__).with_suffix(".html").read_text()
    html = html.replace("Solmara · 2026.7", f"Solmara · {RELEASE}")
    html = html.replace(
        "Both views show a fictional country.",
        "Both views show the 2026.8 network around Marindi Market Hall. The refined map retains the 2026.7 coastline drawing. Solmara is fictional.",
    )
    (folder / "Linework.html").write_text(html.replace("__DRAWING__", packed))


def _simulations(folder, package):
    # The sealed adapter takes its input path from a module constant. Give
    # it a private module instance to avoid changing other callers' sources.
    spec = importlib.util.spec_from_file_location("field_study_view", map_view.__file__)
    viewer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(viewer)
    viewer.PACKAGE = package
    viewer.simulation_view(folder)
    path = folder / "Simulations.html"
    html = path.read_text()
    note = "All calculations use the original 2026.7 inputs."
    if html.count(note) != 1:
        raise ValueError("Unexpected map notes in study viewer")
    path.write_text(
        html.replace(
            note,
            "All journeys use the 2026.8 network. The refined shoreline comes from the 2026.7 drawing.",
        )
    )


def build(field):
    """Write two views of the same network and a portable metric GIS chart."""
    field = Path(field).resolve()
    folder = field / "cartography"
    if folder.exists():
        raise FileExistsError(folder)
    package = field / "solmara.gpkg"
    source = field / "Simulations.html"
    study = json.loads(source.read_text().split(TAG)[1].split("</script>", 1)[0])
    if study.get("release") != RELEASE:
        raise ValueError("Expected the 2026.8 simulation viewer")
    # Verify the original release, chart digest and all its source hashes
    # before reusing its terrain, contours, labels and settlement geometry.
    drawing = map_view.prepare(SOURCE)
    patch = site_market.replacement()
    _check_graph(package, patch)
    folder.mkdir()
    _chart(folder, patch)
    _project(folder)
    _drawing(folder, package, drawing)
    _simulations(folder, package)
    with ogr.Open(str(folder / "chart.gpkg")) as db:
        roads = db.GetLayerByName("roads").GetFeatureCount()
    audit = dict(
        parent=RELEASE,
        drawing_parent=BASE,
        description="Both views use field routes. The chart preserves the earlier shore and relief. Use the national network for routing.",
        inputs={p.name: nc.sha(p) for p in (package, source)},
        inherited={
            name: nc.sha(SOURCE / name)
            for name in ("audit.json", "chart.gpkg", "Chart.qgz")
        },
        gpkg_sha256=nc.sha(folder / "chart.gpkg"),
        roads=roads,
        retained=roads - len(patch.edges),
        removed=sorted(patch.remove_edges),
        added=sorted(patch.edges),
    )
    nc.write(folder / "audit.json", audit)
    nc.seal(folder, list(folder.iterdir()))
    return audit


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    build(cli.parse_args().field)
