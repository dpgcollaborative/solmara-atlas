"""Make a single, offline comparison of the reference and the drawing geometry."""

import argparse
import base64
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from osgeo import ogr, gdal
from PIL import Image
from scipy.ndimage import gaussian_filter
import shapely as sh

from map_shores import read, FROM_UTM
from map_interior import refine
from map_linework import PACKAGE, ROOT, fingerprint
from study_catalog import verify

# Coordinates in metres relative to the upper left of the shaded relief.
WEST, NORTH, SIZE = 275000, 8915000, 140000


def relief():
    """Illuminate the same projected national grid beneath both coast masks."""
    dem = ROOT / "data/national/elevation_100m.tif"
    gdal.UseExceptions()
    with gdal.Warp(
        "",
        str(dem),
        format="MEM",
        dstSRS="EPSG:32744",
        dstNodata=0,
        outputBounds=(WEST, NORTH - SIZE, WEST + SIZE, NORTH),
        xRes=50,
        yRes=50,
        resampleAlg="cubic",
        outputType=gdal.GDT_Float32,
    ) as ds:
        z = np.maximum(0, ds.ReadAsArray())
    # Terrain tint with an overcast fill and a low northwestern key light.
    dy, dx = np.gradient(gaussian_filter(z, 0.75), 50)
    dz = dx * dx + dy * dy
    slope = np.sqrt(1 + dz * 10)
    light = (1 + 1.64 * (dx + dy)) / slope
    contrast = np.clip((z - gaussian_filter(z, 8)) * 0.21, -21, 23)
    shade = (light - 1) * 43 + contrast
    shade += np.random.default_rng(413).normal(size=z.shape) * 1.8
    stops = np.array(
        [
            [0, 240, 231, 196],
            [12, 231, 225, 182],
            [35, 206, 214, 162],
            [100, 172, 198, 150],
            [300, 141, 181, 137],
            [720, 95, 156, 126],
            [1150, 93, 142, 117],
            [1470, 147, 161, 123],
            [1900, 191, 168, 123],
            [2340, 186, 145, 113],
            [2680, 213, 181, 150],
            [3000, 245, 236, 214],
        ]
    )
    rgba = np.empty((*z.shape, 3), np.uint8)
    for i in range(3):
        rgba[:, :, i] = np.clip(
            np.interp(z, stops[:, 0], stops[:, i + 1]) + shade, 0, 255
        )
    buffer = BytesIO()
    Image.fromarray(rgba).save(buffer, format="WEBP", quality=92)
    return "data:image/webp;base64," + base64.b64encode(buffer.getvalue()).decode()


def xy(p):
    return [round(p.x - WEST), round(NORTH - p.y)]


def path(g):
    if g.geom_type == "Polygon":
        return path(g.exterior) + "".join(path(r) for r in g.interiors)
    pos = np.rint((sh.get_coordinates(g) - [WEST, NORTH]) * [1, -1]).astype(int)
    return "M" + " ".join(f"{x} {y}" for x, y in pos) + ("Z" if g.is_closed else "")


def group(db, key, choice):
    out = defaultdict(list)
    for row, g in zip(*read(db, key)):
        tag = choice(row)
        if tag is None:
            continue
        out[tag].append(path(g))
    return {k: "".join(v) for k, v in out.items()}


def strokes(db, refined):
    def rivers(f):
        if f.get("kind", "river") != "river":
            return None
        return 2 if f["area_km2"] >= 70 else 1 if f["area_km2"] >= 14 else 0

    def routes(f):
        if f["class"] == "trail":
            return "trail"
        if f["kind"] in ("street", "street_link"):
            return "street"
        return f["class"]

    def collect(layer, fn):
        return group(db, layer, fn)

    if refined:
        borders = collect("boundaries", lambda r: r["level"])
    else:
        arcs, _ = refine(PACKAGE)
        borders = {
            i: "".join(path(a) for level, a, _ in arcs if level == i) for i in (1, 2, 3)
        }
    return dict(
        coast=collect("islands", lambda r: 1)[1],
        lakes=collect("lakes", lambda r: 1)[1],
        contours=collect("contours", lambda r: int(r["height_m"] % 500 == 0)),
        rivers=collect("rivers" if refined else "water_reaches", rivers),
        roads=collect("roads" if refined else "net_edges", routes),
        boundaries=borders,
    )


def prepare(folder):
    stats = json.loads((folder / "audit.json").read_text())
    target = folder / "chart.gpkg"
    verify(PACKAGE.parent)
    if fingerprint(target) != stats["gpkg_sha256"] or any(
        fingerprint(ROOT / k) != v for k, v in stats["inputs"].items()
    ):
        raise ValueError("Drawing or source was modified")
    with ogr.Open(str(PACKAGE)) as a, ogr.Open(str(target)) as b:
        reference, refined = strokes(a, False), strokes(b, True)
        places = [
            [*xy(g), r["name"], r["id"], r["residents"], r["place_type"]]
            for r, g in zip(*read(b, "places"))
        ]
        peaks = [[*xy(g), r["elevation_m"]] for r, g in zip(*read(a, "summits"))]
        lakes = [[*xy(g.centroid), r["name"]] for r, g in zip(*read(b, "lakes"))]
        bridges = [xy(g) for g in read(b, "crossings", False)[1]]
        # Bucket buildings into 2 km squares so panning through a town
        # only paints the visible roof samples.
        roofs = defaultdict(list)
        for g in read(a, "buildings", False)[1]:
            x, y = xy(g.centroid)
            roofs[x // 2000, y // 2000].append(path(g))
        buildings = [[2000 * x, 2000 * y, "".join(k)] for (x, y), k in roofs.items()]
        names = {}
        for r, g in zip(*read(b, "rivers")):
            name = r["river_name"]
            if name and (name not in names or names[name].length < g.length):
                names[name] = g
        labels = []
        for name, g in names.items():
            mid = g.interpolate(0.5, normalized=True)
            x, y = xy(mid)
            p = xy(g.interpolate(0.47, normalized=True))
            q = xy(g.interpolate(0.53, normalized=True))
            angle = (
                np.arctan2(q[1] - p[1], q[0] - p[0]) + np.pi / 2
            ) % np.pi - np.pi / 2
            labels.append([x, y, name, round(float(angle), 3), round(g.length)])
    return dict(
        maps=[reference, refined],
        places=places,
        peaks=peaks,
        lakes=lakes,
        bridges=bridges,
        roofs=buildings,
        labels=labels,
        span=SIZE,
        west=WEST,
        north=NORTH,
        relief=relief(),
    )


def study_paths(db):
    """Express the plotted geometry in the study viewer's original pixel grid."""
    with gdal.Open(str(ROOT / "data/national/elevation_100m.tif")) as dem:
        transform = gdal.InvGeoTransform(dem.GetGeoTransform())

    def draw(g):
        if g.geom_type == "Polygon":
            return draw(g.exterior) + "".join(draw(r) for r in g.interiors)
        lon, lat = FROM_UTM(*sh.get_coordinates(g).T)
        u = transform[0] + transform[1] * lon + transform[2] * lat
        v = transform[3] + transform[4] * lon + transform[5] * lat
        return (
            "M"
            + " ".join("%.2f,%.2f" % p for p in zip(u, v))
            + ("Z" if g.is_closed else "")
        )

    def series(name, select=None):
        rows, geoms = read(db, name)
        return "".join(
            draw(g) for row, g in zip(rows, geoms) if select is None or select(row)
        )

    return dict(
        coast=series("islands"),
        lakes=series("lakes"),
        streams=[
            series("rivers", lambda r: (r["area_km2"] >= 40) == major)
            for major in [False, True]
        ],
        roads=[
            series("roads", lambda r: not r["modelled"] and r["class"] in kinds)
            for kinds in (("local road", "causeway"), ("main road",))
        ],
    )


def simulation_view(folder):
    """Reuse the verified offline study, preserving all numerical outputs.

    A version-specific adapter fails closed if the parent viewer changes. Its
    unmodified rasters still use the 100 m model mask. Clip their seaward
    margins and leave any new land without data in the neutral paper colour.
    """
    html = (PACKAGE.parent / "Simulations.html").read_text()
    tag = '<script id="data" type="application/json">'
    start = html.index(tag) + len(tag)
    end = html.index("</script>", start)
    payload = json.loads(html[start:end])
    with ogr.Open(str(folder / "chart.gpkg")) as db:
        drawn = study_paths(db)
    drawn["roads"].append(
        payload["roads"][-1]
    )  # Ferry tracks retain the exact original path.
    payload.update(drawn)
    packed = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    html = html[:start] + packed + html[end:]
    mask = """const sheetMask = new Path2D();
  sheetMask.addPath(sea.coast,new DOMMatrix([scale,0,0,scale,ox,oy]));
  ctx.clip(sheetMask,"evenodd");
  ctx.fillStyle=blank;ctx.fillRect(ox,oy,size,size);
  """
    for token, prefix in [
        ("ctx.drawImage(relief,ox,oy,size,size);", mask),
        ("line(streams[0],", 'ctx.save();ctx.clip(sheetMask,"evenodd");\n  '),
        ('if(mode==="routes"||mode==="care"||zoom>1.8){', "ctx.restore();\n  "),
        (
            "<p>Solmara is fictional.",
            "<p><strong>Refined map.</strong> Shorelines and lines follow the cartographic edition. All calculations use the original 2026.7 inputs. A pale fringe can mark new shoreline detail beyond the last model cell.</p>\n",
        ),
    ]:
        if html.count(token) != 1:
            raise ValueError(f"Unexpected study viewer structure at {token}")
        html = html.replace(token, prefix + token)
    (folder / "Simulations.html").write_text(html)


def build(folder):
    stuff = json.dumps(
        prepare(folder), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    html = Path(__file__).with_suffix(".html").read_text()
    (folder / "Linework.html").write_text(html.replace("__DRAWING__", stuff))
    simulation_view(folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    build(cli.parse_args().folder)
