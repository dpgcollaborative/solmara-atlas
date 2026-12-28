"""Cross-check G2 locally without treating it as the issued address register."""

from contextlib import closing
from pathlib import Path
import sys

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from map_districts import shapes  # noqa: E402
import national_catalog as nc  # noqa: E402


def verify(folder, history):
    with closing(nc.read(history)) as db:
        inputs = dict(db.execute("SELECT edition,sha256 FROM inputs"))
        for key, path in (
            ("2026.8", "solmara.gpkg"),
            ("2026.8-A3", "addresses/addresses.gpkg"),
            ("2026.8-H2", "addresses/housing.gpkg"),
        ):
            assert nc.sha(folder / path) == inputs[key], key
        for schema, path in (
            ("base", "addresses/addresses.gpkg"),
            ("site", "terraces/terraces.gpkg"),
        ):
            db.execute(
                f"ATTACH ? AS {schema}",
                ((folder / path).resolve().as_uri() + "?mode=ro",),
            )
        assert db.execute("""SELECT count(*) FROM localities p JOIN base.localities r
            ON p.id=r.id AND p.residents=r.residents AND p.households=r.households AND p.name=r.name
        """).fetchone() == (415,)
        keys, blobs = zip(
            *db.execute("SELECT building_id,geom FROM site.terraces"), strict=True
        )
        assert len(keys) == 26
        for layer, column in [
            ("structures", "building_id"),
            ("doors", "door_id"),
            ("gates", "door_id"),
            ("lots", "parcel_id"),
        ]:
            bind = "door_id" if layer == "gates" else "id"
            rows = db.execute(f"""SELECT a.geom,b.geom FROM site.terraces t
                JOIN main.{layer} a ON a.{bind}=t.{column}
                JOIN base.{layer} b ON b.{bind}=t.{column}""").fetchall()
            assert len(rows) == 26, layer
            a, b = zip(*rows, strict=True)
            assert sh.equals_exact(shapes(a), shapes(b), 0.001, normalize=True).all(), (
                layer
            )
        routes = db.execute("""SELECT a.geom,b.geom,a.edge_id=b.edge_id FROM site.terraces t
            JOIN main.walks a ON a.door_id=t.door_id
            JOIN base.walks b ON b.door_id=t.door_id""").fetchall()
        new, old, same = zip(*routes, strict=True)
        assert len(routes) == 26
        for path, original in zip(shapes(new), shapes(old), strict=True):
            np.testing.assert_allclose(
                np.array(path.coords)[:2],
                np.array(original.coords)[:2],
                rtol=0,
                atol=0.001,
            )
            assert not path.equals_exact(original, 0.001)
        assert sum(not x for x in same) == 12
        plots = shapes(blobs)
        inside = sh.buffer(plots, -0.001)
        tree = sh.STRtree(inside)
        for layer in ("lanes", "axes", "walks"):
            cursor = db.execute(f"SELECT geom FROM {layer}")
            while batch := cursor.fetchmany(8192):
                paths = shapes(r[0] for r in batch)
                if layer == "walks":
                    paths = [
                        sh.LineString(g.coords[1:]) for g in paths if len(g.coords) > 2
                    ]
                    if not paths:
                        continue
                _, which = tree.query(paths, predicate="intersects")
                assert not len(which), (layer, sorted({keys[i] for i in which}))
    print(
        "G2 matches 415 populations and 26 site anchors. All 26 onward paths differ and 12 change edge."
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
