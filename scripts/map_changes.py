"""Compare two chart folders against one fixed, unpacked A2 register."""

import argparse
from contextlib import closing
import csv
import hashlib
from html import escape
import json
from pathlib import Path
import sqlite3

import numpy as np
import shapely as sh

from map_districts import register, shapes


def overlaps(geoms, land, lines):
    """Report partial land coverage and lines through interiors, ignoring tangencies."""
    sh.prepare(land)
    outside = set(np.flatnonzero(~sh.covers(land, geoms)))
    hits = set()
    if len(lines):
        src, dst = sh.STRtree(geoms).query(lines, predicate="intersects")
        enters = sh.relate_pattern(
            np.take(lines, src), np.take(geoms, dst), "T********"
        )
        hits.update(dst[enters])
    return outside, hits


def chart(path):
    report = json.loads((path / "audit.json").read_text())
    with (path / "chart.gpkg").open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if report["parent"] != "2026.7" or report["gpkg_sha256"] != digest:
        raise ValueError("Unexpected chart fingerprint or edition")
    with closing(
        sqlite3.connect((path / "chart.gpkg").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:

        def read(layer):
            return shapes(
                r[0] for r in db.execute(f'SELECT geom FROM "{layer}" ORDER BY fid')
            )

        land = sh.union_all(read("islands"))
        return dict(
            shore=land, road=read("roads"), boundary=read("boundaries"), digest=digest
        )


def register_layers():
    items = {}
    with register() as db:
        names = dict(db.execute("SELECT id,name FROM localities"))
        for table in ("doors", "structures", "lots", "lanes"):
            weight = "residents" if table == "doors" else "NULL"
            cols = list(
                db.execute(
                    f'SELECT id,place_id,geom,{weight} FROM "{table}" ORDER BY fid'
                )
            )
            idx = {r[0]: i for i, r in enumerate(cols)}
            items[table] = dict(
                ids=list(idx),
                index=idx,
                keys=[r[1] for r in cols],
                weights=[r[3] for r in cols],
                geo=shapes(r[2] for r in cols),
            )
    return names, items


def changes(previous, current, names, items):
    differences = []
    for layer, other in (("doors", None), ("structures", "road"), ("lots", "boundary")):
        data = items[layer]

        def flags(chart):
            shore, lines = overlaps(
                data["geo"], chart["shore"], chart[other] if other else []
            )
            return {(i, "shore") for i in shore} | {(i, other) for i in lines}

        before, after = flags(previous), flags(current)
        for i, reason in sorted(before ^ after):
            place = data["keys"][i]
            p = data["geo"][i].centroid
            differences.append(
                dict(
                    layer=layer,
                    id=data["ids"][i],
                    place_id=place,
                    name=names[place],
                    issue=reason,
                    change="resolved" if (i, reason) in before else "introduced",
                    residents=data["weights"][i],
                    easting_m=round(p.x, 2),
                    northing_m=round(p.y, 2),
                )
            )
    return differences


def panel(chart, frame, groups, emphasis, side, focus, scale):
    """North-up metre coordinates, identical bounds on both sides."""
    x0, y0, x1, y1 = frame.bounds

    def path(features):
        parts = []
        for feature in sh.get_parts(sh.intersection(features, frame)):
            if feature.is_empty or feature.geom_type == "Point":
                continue
            rings = (
                [feature.exterior, *feature.interiors]
                if feature.geom_type == "Polygon"
                else [feature]
            )
            for part in rings:
                pts = sh.get_coordinates(part)
                parts.append(
                    "M"
                    + " ".join(
                        f"{(x - x0) * scale:.1f},{(y1 - y) * scale:.1f}" for x, y in pts
                    )
                )
        return "".join(parts)

    def clipped(collection):
        return collection[sh.intersects(collection, frame)]

    land = path(chart["shore"])
    roads = path(clipped(chart["road"]))
    boundaries = path(clipped(chart["boundary"]))
    lots = path(groups["lots"])
    roofs = path(groups["structures"])
    lanes = path(groups["lanes"])
    highlighted = path(emphasis)
    mark = path(focus)
    ink = "#b54021" if side == "Earlier" else "#006a5d"
    length = 25 if scale < 4 else 10
    return f"""<svg viewBox="0 0 540 330" role="img" aria-label="{side} drawing, north up" xmlns="http://www.w3.org/2000/svg">
<rect width="540" height="330" fill="#aed4dd"/>
<path d="{land}" fill="#f3edda" stroke="#317389" stroke-width="1.7" fill-rule="evenodd"/>
<path d="{lots}" fill="none" stroke="#968558" stroke-width=".6" opacity=".65"/>
<path d="{lanes}" fill="none" stroke="#988361" stroke-width="1.4" stroke-linecap="round"/>
<path d="{roofs}" fill="#687c76" fill-opacity=".72" stroke="#425f58" stroke-width=".8"/>
<path d="{highlighted}" fill="{ink}" fill-opacity=".83" stroke="#fff9ef" stroke-width=".9"/>
<path d="{mark}" fill="none" stroke="{ink}" stroke-width="2.5"/>
<path d="{roads}" fill="none" stroke="#fff8d8" stroke-width="6" stroke-linejoin="round"/>
<path d="{roads}" fill="none" stroke="#a86422" stroke-width="2.7" stroke-linejoin="round"/>
<path d="{boundaries}" fill="none" stroke="#66255c" stroke-dasharray="7 3" stroke-width="3"/>
<rect x="14" y="13" width="93" height="30" rx="4" fill="#fffdf5"/>
<text x="60" y="33" text-anchor="middle" fill="{ink}" font-size="15" font-weight="700">{side}</text>
<rect x="14" y="282" width="{length * scale + 22:.1f}" height="36" rx="4" fill="#fffdf5"/>
<path d="M25 305v5h{length * scale:.1f}v-5" fill="none" stroke="#203b38" stroke-width="1.75"/>
<text x="25" y="301" font-size="13" fill="#203b38">{length} m</text>
</svg>"""


def document(earlier, later, names, items, rows):
    examples = [
        (
            "shore",
            "structures",
            "B-0370-101618",
            1.65,
            "A street along the bay",
            "The earlier shore runs behind homes. The revised line keeps the same buildings on dry land.",
        ),
        (
            "road",
            "structures",
            "B-0905-100837",
            2.5,
            "A bend between roofs",
            "The ochre route now passes between the buildings. Fine brown lines show local approaches.",
        ),
        (
            "boundary",
            "lots",
            "L-020207-03-101026",
            3.1,
            "A boundary at the coast",
            "Joining the shore pulled a long segment through a yard. The purple boundary now returns to its original course within 40 m of the shore.",
        ),
    ]
    content = []
    for reason, layer, key, scale, title, body in examples:
        info = items[layer]
        chosen = {
            r["id"]
            for r in rows
            if r["layer"] == layer
            and r["issue"] == reason
            and r["change"] == "resolved"
        }
        if key not in chosen:
            continue
        index = info["index"][key]
        p = info["geo"][index]
        x, y = p.centroid.coords[0]
        frame = sh.box(
            x - 270 / scale, y - 165 / scale, x + 270 / scale, y + 165 / scale
        )
        groups = {
            t: g["geo"][sh.intersects(g["geo"], frame)]
            for t, g in items.items()
            if t != "doors"
        }
        highlights = info["geo"][[info["index"][v] for v in sorted(chosen)]]
        highlights = highlights[sh.intersects(highlights, frame)]
        svg = "".join(
            panel(c, frame, groups, highlights, s, p, scale)
            for c, s in [(earlier, "Earlier"), (later, "Revised")]
        )
        place = escape(names[info["keys"][index]])
        content.append(
            f'<section><small>{place} &nbsp; / &nbsp; {key}</small><h2>{title}</h2><p>{body}</p><div class="maps">{svg}</div></section>'
        )

    def count(layer, issue):
        return sum(
            r["layer"] == layer and r["issue"] == issue and r["change"] == "resolved"
            for r in rows
        )

    n = sum(r["change"] == "introduced" for r in rows)
    people = sum(r["residents"] or 0 for r in rows if r["change"] == "resolved")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Solmara · Map corrections</title><style>
*{{box-sizing:border-box}}body{{margin:0 auto;padding:36px 22px 60px;max-width:1180px;background:#faf9f2;color:#123632;font:16px/1.5 system-ui,sans-serif}}h1,h2{{font:normal clamp(31px,4vw,47px)/1.07 Georgia,serif;letter-spacing:-.03em;margin:9px 0}}h2{{font-size:30px}}p{{max-width:83ch;margin:9px 0 21px}}small,a{{font-size:13px;font-weight:650;color:#06665d;letter-spacing:.04em}}section{{margin-top:32px;border-top:1px solid #bac8c0;padding-top:20px}}.maps{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}svg{{display:block;width:100%;border-radius:8px;border:1px solid #bcc8bf}}footer{{margin-top:25px;font-size:14px}}@media(max-width:680px){{.maps{{grid-template-columns:1fr}}body{{padding:22px 12px}}}}</style>
<header><small>SOLMARA &nbsp; / &nbsp; NATIONAL ATLAS &nbsp; / &nbsp; ADDRESS REGISTER A2</small>
<h1>Where the map changed</h1>
<p>Both drawings use the same buildings and entrances. The corrections put {count("structures", "shore"):,} complete buildings and {count("doors", "shore"):,} doors serving {people:,} residents back on land. Routes now clear {count("structures", "road"):,} more buildings. We also corrected the lines around {count("lots", "shore") + count("lots", "boundary"):,} lots. These checks found {n:,} new conflicts.</p>
<a href="changes.csv">Inspect changes by feature ID ↗</a></header>
{"".join(content)}
<footer>North is up. Both panels in a pair have the same scale. The highlighted features keep their positions. The CSV counts residents only on door records. An affected lot, building and door can describe the same home. Coordinates use WGS 84 / UTM zone 44S. Fictional geography.<br>Chart fingerprints, first 12 characters of SHA-256 &nbsp; {earlier["digest"][:12]} → {later["digest"][:12]}</footer></html>"""


def build(first, second, dest):
    if dest.exists():
        raise FileExistsError(dest)
    earlier, later = chart(first), chart(second)
    names, items = register_layers()
    rows = changes(earlier, later, names, items)
    page = document(earlier, later, names, items, rows)
    dest.mkdir()
    with (dest / "changes.csv").open("x", encoding="utf-8", newline="") as fp:
        table = csv.DictWriter(
            fp,
            fieldnames="layer id place_id name issue change residents easting_m northing_m".split(),
        )
        table.writeheader()
        table.writerows(rows)
    (dest / "Changes.html").write_text(page, encoding="utf-8")
    print(
        json.dumps(
            {
                table: sum(r["layer"] == table for r in rows)
                for table in ("doors", "lots", "structures")
            }
        )
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("earlier", type=Path)
    cli.add_argument("revised", type=Path)
    cli.add_argument("output", type=Path)
    opt = cli.parse_args()
    build(opt.earlier, opt.revised, opt.output)
