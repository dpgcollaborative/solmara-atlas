"""Compare I1 maps to G2 and the register, then move and print the project."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
THEMES = (
    "01 · Cash near home",
    "02 · Dry markets",
    "03 · Rainy markets",
    "04 · Marindi doors",
)
INPUTS = ("sites.csv", "offerings.csv", "markets/supply.csv")
PAIR = ("Infrastructure.gpkg", "Infrastructure.qgz")


def read(path):
    with path.open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src))


def wkb(blob):
    return blob[8 + (0, 32, 48, 48, 64)[(blob[3] >> 1) & 7] :]


def data(reference, folder):
    sites = {r["site_id"]: r for r in read(folder / "sites.csv")}
    offers = read(folder / "offerings.csv")
    supply = {(r["run"], r["season"]): r for r in read(folder / "markets/supply.csv")}
    assert (len(sites), len(offers), len(supply)) == (2393, 2394, 20)
    package, project = (folder / name for name in PAIR)
    with closing(
        sqlite3.connect(package.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        db.execute(
            "ATTACH ? AS g2",
            ((reference / "solmara.gpkg").resolve().as_uri() + "?mode=ro&immutable=1",),
        )
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        counts = dict(sites=len(sites), supply=len(supply))
        for layer, source in (
            ("communes", "adm3"),
            ("places", "places"),
            ("districts", "adm2"),
            ("islands", "islands"),
            ("lakes", "lakes"),
            ("rivers", "rivers"),
            ("network", "net_edges"),
        ):
            baseline = Counter(
                wkb(b) for (b,) in db.execute(f"SELECT geom FROM g2.{source}")
            )
            assert (
                Counter(wkb(b) for (b,) in db.execute(f"SELECT geom FROM {layer}"))
                == baseline
            ), layer
            counts[layer] = sum(baseline.values())
        assert {
            k
            for (k,) in db.execute(
                "SELECT table_name FROM gpkg_geometry_columns WHERE srs_id=4326"
            )
        } == counts.keys()
        db.execute(
            "ATTACH ? AS a4",
            (
                (reference / "addresses/addresses.gpkg").resolve().as_uri()
                + "?mode=ro&immutable=1",
            ),
        )
        for source in ("structures", "lanes"):
            baseline = Counter(
                wkb(b)
                for (b,) in db.execute(
                    f"SELECT geom FROM a4.{source} WHERE place_id='ST-0516'"
                )
            )
            assert (
                Counter(
                    wkb(b) for (b,) in db.execute(f"SELECT geom FROM marindi_{source}")
                )
                == baseline
            )
            counts["marindi_" + source] = sum(baseline.values())
        for table, count in counts.items():
            assert (
                db.execute(f"SELECT count(*) FROM rtree_{table}_geom").fetchone()[0]
                == count
            )
        assert Counter(
            tuple(r) for r in db.execute("SELECT site_id,service,band FROM offerings")
        ) == Counter((r["site_id"], r["service"], r["band"]) for r in offers)
        hosts = defaultdict(set)
        centres = Counter()
        for r in db.execute("SELECT * FROM sites"):
            s = sites.pop(r["site_id"])
            assert all(
                s[k] == r[k]
                for k in (
                    "place_id",
                    "position",
                    "kind",
                    "name",
                    "door_id",
                    "host_site_id",
                )
            )
            assert struct.unpack_from("<dd", wkb(r["geom"]), 5) == (
                float(s["longitude"]),
                float(s["latitude"]),
            )
            if s["cash_out"] == "1":
                hosts[s["place_id"]].add(s["door_id"])
            if s["position"] == "centre":
                centres[s["place_id"]] += 1
        assert not sites
        assert len(centres) == 276 and centres.total() == 1187
        assert len(hosts) == 77 and sum(map(len, hosts.values())) == 1034
        totals = defaultdict(Counter)
        for p in db.execute("SELECT * FROM places"):
            place = p["place_id"]
            assert p["cash_hosts"] == len(hosts[place])
            assert p["centre_proxies"] == centres[place]
            totals[p["commune_code"]].update(
                residents=p["residents"],
                local_cash=p["residents"] if hosts[place] else 0,
            )
        assert sum(c["local_cash"] for c in totals.values()) == 835018
        for c in db.execute("SELECT * FROM communes"):
            expected = totals.pop(c["commune_code"])
            assert (
                expected["residents"] == c["residents"]
                and expected["local_cash"] == c["local_cash"]
            )
        assert not totals
        edges = {k: wkb(b) for k, b in db.execute("SELECT id,geom FROM g2.net_edges")}
        for r in db.execute("SELECT * FROM supply"):
            run = supply.pop((r["run"], r["season"]))
            assert r["window"] == run["window"] and r["minutes"] == float(
                run["minutes"]
            )
            geom = wkb(r["geom"])
            ids = run["edge_ids"].split("|")
            assert struct.unpack_from("<II", geom, 1) == (5, len(ids))
            assert geom[9:] == b"".join(edges[k] for k in ids), run["run"]
        assert not supply
    with ZipFile(project) as archive:
        xml = archive.read("Infrastructure.qgs")
        doc = ElementTree.fromstring(xml)
        assert not {"saveUser", "saveUserFull"} & doc.attrib.keys()
        assert b"/Users/" not in xml and b"/Volumes/" not in xml
        assert {
            n.text.split("|")[0]
            for n in doc.findall("./projectlayers/maplayer/datasource")
        } == {"./Infrastructure.gpkg"}
    print(
        "All site coordinates, offers, cash hosts, G2 geometries and supply edge sequences match"
    )


def render(folder, views):
    helpers = runpy.run_path(str(ROOT / "tests/climate_project.py"))
    from qgis.core import (
        QgsProject,
        QgsLayoutExporter,
        QgsLayoutItemLabel,
        QgsExpression,
        QgsExpressionContext,
        QgsSettings,
    )

    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        moved = Path(work) / "Moved pair"
        moved.mkdir()
        for name in PAIR:
            shutil.copyfile(folder / name, moved / name)
        profile = Path(work) / "profile"
        with helpers["application"](profile):
            assert Path(QgsSettings().fileName()).resolve().is_relative_to(profile)
            project = QgsProject.instance()
            assert project.read(str(moved / PAIR[1])), project.error()
            assert project.crs().authid() == "EPSG:32744"
            themes = project.mapThemeCollection()
            assert set(themes.mapThemes()) == set(THEMES)
            bookmarks = {
                b.name(): b.extent() for b in project.bookmarkManager().bookmarks()
            }
            assert {
                "Archipelago",
                "Marindi",
                "Navaro",
                "Pyr Village",
                "Orvan",
            } <= bookmarks.keys()
            nodes = project.layerTreeRoot().findLayers()
            counts = {n.name(): n.layer().featureCount() for n in nodes}
            assert counts["Named entrances"] == 70
            assert counts["Candidate doors · unconfirmed"] == 1136
            assert counts["Trading places"] == 44
            assert counts["Dry season · arrival windows"] == 10
            assert counts["Rainy season · arrival windows"] == 10
            assert counts["Offers at centre · address unknown"] == 276
            assert {n.layer() for n in nodes if n.isVisible()} == set(
                themes.mapThemeVisibleLayers(THEMES[0])
            )
            for node in nodes:
                layer = node.layer()
                assert (
                    layer.isValid() and layer.readOnly() and layer.featureCount() > 0
                ), layer.name()
                assert Path(layer.source().split("|")[0]).resolve() == moved / PAIR[0]
                context = QgsExpressionContext()
                context.setFields(layer.fields())
                expr = QgsExpression(layer.displayExpression())
                assert expr.prepare(context), layer.name()
                tests = []
                if layer.renderer().type() == "RuleRenderer":
                    for rule in layer.renderer().rootRule().children():
                        test = QgsExpression(rule.filterExpression())
                        assert test.prepare(context), (layer.name(), test.expression())
                        tests.append(test)
                for feature in layer.getFeatures():
                    context.setFeature(feature)
                    if tests:
                        assert (
                            sum(test.evaluate(context) == 1 for test in tests) == 1
                        ), (layer.name(), feature.id())
                    assert expr.evaluate(context) and not expr.hasEvalError(), (
                        layer.name(),
                        feature.id(),
                    )
                    assert feature.geometry().isGeosValid(), (
                        layer.name(),
                        feature.id(),
                    )
                    tip = QgsExpression.replaceExpressionText(
                        layer.mapTipTemplate(), context
                    )
                    assert "[%" not in tip and tip.strip(), layer.name()
            images = []
            for theme in THEMES:
                active = set(themes.mapThemeVisibleLayers(theme))
                layers = [n.layer() for n in nodes if n.layer() in active]
                extent = bookmarks["Marindi" if theme == THEMES[-1] else "Archipelago"]
                image, labels = helpers["draw"](project, layers, extent)
                assert image not in images and labels, (theme, labels)
                images.append(image)
                assert any("Marindi" in s for s in labels), (theme, labels)
                if theme == THEMES[-1]:
                    assert {
                        "Market ATM",
                        "Marindi Market Hall",
                        "41 unlocated sites",
                    } <= labels, labels
                elif theme in THEMES[1:3]:
                    assert {"Pyr Village", "Vellano", "Osnor"} <= labels, labels
                layout = project.layoutManager().layoutByName(theme)
                assert (
                    layout
                    and layout.referenceMap().followVisibilityPresetName() == theme
                )
                captions = [
                    i for i in layout.items() if isinstance(i, QgsLayoutItemLabel)
                ]
                for i, a in enumerate(captions):
                    assert a.sceneBoundingRect().right() < 82, (
                        theme,
                        a.text(),
                        a.sceneBoundingRect(),
                    )
                    for b in captions[i + 1 :]:
                        assert not a.sceneBoundingRect().intersects(
                            b.sceneBoundingRect()
                        ), (theme, a.text(), b.text())
                page = QgsLayoutExporter(layout).renderPageToImage(0, dpi=110)
                assert not page.isNull()
                if views:
                    views.mkdir(parents=True, exist_ok=True)
                    assert page.save(str(views / f"infrastructure-{theme[:2]}.png"))
                print(
                    theme, "reopened from two files and rendered", len(labels), "labels"
                )


def rebuild(args):
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        out = Path(work)
        for file in INPUTS:
            (out / file).parent.mkdir(exist_ok=True)
            shutil.copyfile(args.folder / file, out / file)
        subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / "scripts/infrastructure_project.py",
                args.reference,
                args.population,
                out,
            ],
            check=True,
        )
        data(args.reference, out)
        render(out, args.views)
        sys.path.insert(0, str(ROOT / "scripts"))
        import infrastructure_project as maps

        try:
            maps.build(args.reference, args.population, out)
        except FileExistsError:
            pass
        else:
            raise AssertionError("Overwrote the existing GIS project")
        # A missing leg must not turn into a plausible line across open water.
        path = out / "markets/supply.csv"
        runs = read(path)
        runs[0]["edge_ids"] = runs[0]["edge_ids"].split("|", 1)[1]
        with path.open("w", encoding="utf-8", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=runs[0])
            writer.writeheader()
            writer.writerows(runs)
        with closing(maps.ph.open_db(args.reference / "solmara.gpkg")) as db:
            db.row_factory = sqlite3.Row
            try:
                list(maps.routes(out, db))
            except ValueError as exc:
                assert "Disconnected route" in str(exc), exc
            else:
                raise AssertionError("Accepted a route missing its first leg")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--reference", type=Path, default=ROOT / "data/reference")
    cli.add_argument("--population", type=Path, default=ROOT / "data/population")
    cli.add_argument("--views", type=Path)
    cli.add_argument("--rebuild", action="store_true")
    args = cli.parse_args()
    if args.rebuild:
        rebuild(args)
    else:
        data(args.reference, args.folder)
        render(args.folder, args.views)
