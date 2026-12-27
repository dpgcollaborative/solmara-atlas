"""Draw the field notebook from the selected version of the metric map."""

from contextlib import closing
import json

import shapely as sh

from agri_land import project, shapes, nearby
from agri_coverage import digest
from agri_registers import require
from population_households import open_db, read_csv


def line(geom):
    return [[round(x), round(y)] for x, y in geom.coords]


def lines(geom):
    if geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        yield line(geom.exterior)
        for ring in geom.interiors:
            yield line(ring)
    elif geom.geom_type in ("LineString", "LinearRing"):
        yield line(geom)
    elif hasattr(geom, "geoms"):
        for member in geom.geoms:
            yield from lines(member)


def chart(db, addresses, cart, folder):
    """Metres in EPSG 32744. Round only for display and keep the field ID."""
    fields = {f["field_id"]: f for f in read_csv(folder / "land/fields.csv")}
    blobs = list(db.execute("SELECT area_id,geom FROM farm_plots ORDER BY area_id"))
    outlines = project(shapes(g for _, g in blobs))
    for (key, _), poly in zip(blobs, outlines, strict=True):
        fields[key]["outline"] = list(lines(poly))
    # Cover the full width of the valley even at the widest supported scale.
    limits = sh.box(*sh.total_bounds(outlines)).buffer(8200).envelope

    def crop(geoms, tol):
        return [
            path
            for g in geoms[sh.intersects(geoms, limits)]
            for path in lines(g.intersection(limits).simplify(tol))
        ]

    places = {p["place_id"]: p for p in read_csv(folder / "coverage/places.csv")}
    for pid, geom in db.execute("SELECT place_id,geom FROM places"):
        pt = project(shapes([geom]))[0]
        places[pid].update(x=round(pt.x), y=round(pt.y))

    def mapped(table):
        return shapes(
            g for (g,) in cart.execute(f"SELECT geom FROM {table} ORDER BY fid")
        )

    country = mapped("islands")
    land = sh.union_all(country)
    sh.prepare(land)
    require(sh.covers(land, outlines).all(), "Chart coast crosses a field")
    channels = mapped("rivers")
    fields_union = sh.union_all(outlines)
    require(
        not sh.intersects(fields_union, channels).any(), "Drawn river crosses a field"
    )
    require(
        not sh.intersects(
            fields_union,
            mapped("roads WHERE class IN ('main road','local road','causeway')"),
        ).any(),
        "Drawn road crosses a field",
    )
    structures = nearby(addresses, "structures", limits.bounds)
    local = sh.STRtree(structures).query(outlines, predicate="dwithin", distance=460)[1]
    roofs = (
        sh.get_coordinates(sh.centroid(structures[sorted(set(local))]))
        .round()
        .astype(int)
        .tolist()
    )
    data = dict(
        fields=fields,
        places=places,
        bounds=[int(v) for v in sh.total_bounds(country)],
        country=[path for g in country for path in lines(g.simplify(380))],
        coast=crop(country, 4),
        rivers=crop(mapped("rivers WHERE season='perennial'"), 2),
        intermittent=crop(mapped("rivers WHERE season='intermittent'"), 2),
        roads=crop(
            mapped("roads WHERE class IN ('main road','local road','causeway')"), 2
        ),
        trails=crop(mapped("roads WHERE class='trail'"), 2),
        roofs=roofs,
        lanes=crop(nearby(addresses, "lanes", limits.bounds), 3),
        borders=crop(mapped("boundaries"), 8),
    )
    return data


def write(root, folder):
    ref = root / "data/reference"
    gpkg = ref / "cartography/chart.gpkg"
    key = digest(gpkg)
    require(
        f"{key}  cartography/chart.gpkg"
        in (ref / "SHA256SUMS").read_text().splitlines(),
        "Check G2 chart edition",
    )
    with (
        closing(open_db(ref / "solmara.gpkg")) as db,
        closing(open_db(ref / "addresses/addresses.gpkg")) as addresses,
        closing(open_db(gpkg)) as cart,
    ):
        payload = chart(db, addresses, cart, folder)
    payload["chart"] = key
    for name in ("ledger", "review", "history", "beans", "claims", "statements"):
        payload[name] = list(read_csv(folder / f"registers/{name}.csv"))
    markup = (root / "agriculture/notebook.html").read_text()
    if markup.count("AGRICULTURE_DATA") != 1:
        raise ValueError("Check notebook placeholder")
    raw = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    with (folder / "index.html").open("x", encoding="utf-8") as fp:
        fp.write(markup.replace("AGRICULTURE_DATA", raw))
