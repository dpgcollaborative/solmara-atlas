"""Render an offline access map directly from the analysis package."""

import base64
import json
import tempfile
from pathlib import Path
import sys
import numpy as np
from osgeo import ogr, gdal

from national_transport import Router
from national_services import RUNS, CLASSES, groups
from national_catalog import ROOT


def relief(dem):
    """Hypsometric tint over a multidirectional GDAL hillshade at native resolution."""
    with gdal.Open(str(dem)) as ds:
        gt = gdal.InvGeoTransform(ds.GetGeoTransform())
        z = ds.ReadAsArray()
        shade = gdal.DEMProcessing(
            "",
            ds,
            "hillshade",
            format="MEM",
            scale=110000,
            zFactor=2.1,
            multiDirectional=True,
            computeEdges=True,
        )
        light = (shade.ReadAsArray().astype(float) - 172) * 0.48
    palette = np.array(
        [
            [0, 237, 228, 190],
            [90, 218, 224, 171],
            [340, 165, 197, 135],
            [640, 102, 159, 115],
            [1000, 86, 138, 110],
            [1550, 177, 170, 115],
            [2100, 184, 137, 100],
            [2500, 198, 168, 143],
            [3000, 245, 242, 219],
        ]
    )
    surface = gdal.GetDriverByName("MEM").Create(
        "", z.shape[1], z.shape[0], 4, gdal.GDT_Byte
    )
    for i in range(1, 4):
        channel = np.interp(z, palette[:, 0], palette[:, i])
        surface.GetRasterBand(i).WriteArray(
            np.clip(channel + light, 0, 255).astype("u1")
        )
    surface.GetRasterBand(4).WriteArray(np.where(z > 0, 255, 0).astype("u1"))
    surface.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)
    with tempfile.TemporaryDirectory() as work:
        file = Path(work) / "relief.webp"
        with gdal.Translate(
            str(file), surface, format="WEBP", creationOptions=["QUALITY=91"]
        ) as image:
            image.FlushCache()
        return gt, "data:image/webp;base64," + base64.b64encode(
            file.read_bytes()
        ).decode("ascii")


def build(folder):
    gt, raster = relief(folder / "elevation_100m.tif")

    def coords(x, y, *_):
        return [round(v, 1) for v in gdal.ApplyGeoTransform(gt, x, y)]

    def path(line):
        return "M" + " ".join("%g,%g" % tuple(coords(*p)) for p in line)

    def shoreline(g):
        if g.GetGeometryName() == "POLYGON":
            return "".join(path(r.GetPoints()) + "Z" for r in g)
        return "".join(shoreline(p) for p in g)

    plan = json.loads((folder / "planning.json").read_text())
    file = folder / "national.gpkg"
    router = Router(file)
    edges = list(router.edges.values())
    indices = {e["id"]: n + 1 for n, e in enumerate(edges)}
    nodes = {
        n: i
        for i, n in enumerate(
            sorted({e[k] for e in edges for k in ("from_node", "to_node")})
        )
    }

    def stop(k):
        return nodes[router.stops[k]["node_id"]]

    with ogr.Open(str(file)) as db:

        def features(name):
            return db.GetLayerByName(name)

        places = {
            p["place_id"]: dict(
                name=p["name"],
                district=p["district_name"],
                residents=p["residents"],
                mobile=p["mobile"],
                height=round(p["elevation_m"]),
                xy=coords(*p.geometry().GetPoint_2D(0)),
                stop=stop(p["place_id"]),
            )
            for p in features("places")
        }
        for r in features("availability"):
            places[r["id"]].update(
                supply=r["supply"], water=r["water"], visible=r["visible_masts"]
            )
        # Send counts, never individual home paths, to the offline browser.
        for r in features("walk_access"):
            o = places[r["place_id"]].setdefault(r["season"], [0, 0, 0, 0])
            if r["minutes"] is None:
                o[3] += r["residents"]
            else:
                for i, cutoff in enumerate((30, 60, 120)):
                    if r["minutes"] <= cutoff:
                        o[i] += r["residents"]
        services = {
            s["id"]: dict(
                name=s["name"],
                xy=coords(*s.geometry().GetPoint_2D(0)),
                stop=stop(s["id"]),
                types=sorted(
                    groups(s["kind"]) | ({"shelter"} if s["shelter"] else set())
                ),
            )
            for s in features("services")
        }
        coasts = "".join(shoreline(f.geometry()) for f in features("islands"))
        lakes = "".join(shoreline(f.geometry()) for f in features("lakes"))
        streams = [
            "".join(
                path(f.geometry().GetPoints())
                for f in features("water_reaches")
                if f["kind"] == "river" and (f["area_km2"] >= 40) == major
            )
            for major in [False, True]
        ]
        roads = [
            "".join(
                path(e["coordinates"])
                for e in edges
                if e["class"] in kinds and not e["modelled"]
            )
            for kinds in (("local road", "causeway"), ("main road",), ("ferry",))
        ]
        expected = {
            r["id"]: (r["service_id"], r["minutes"]) for r in features("service_access")
        }
    # Reuse the canonical tree, including exact tie breaks. One signed
    # edge index per reached vertex keeps 415 full itineraries compact.
    runs = {}
    for service in CLASSES:
        for option in (
            ("named", "min_time", "max_60") if service == "hospital" else ("named",)
        ):
            targets = (
                [k for k, v in services.items() if service in v["types"]]
                if option == "named"
                else plan["summary"][option]["sites"]
            )
            for name, (mode, season, closed) in RUNS.items():
                if option != "named" and name not in ("dry_mixed", "rainy_mixed"):
                    continue
                best, prev = router._search(targets, mode, season, closed)
                links = [0] * len(nodes)
                for key, (nxt, eid) in prev.items():
                    links[nodes[key]] = indices[eid] * (
                        1 if router.edges[eid]["from_node"] == key else -1
                    )
                trips = {}
                for place in places:
                    m, d, w, end = best.get(router.stops[place]["node_id"], (None,) * 4)
                    if option == "named":
                        target, cost = expected[f"{place}/{service}/{name}"]
                    else:
                        r = plan["places"][place][option][name]
                        target, cost = r["destination"], r["minutes"]
                    if target != end or cost != m:
                        raise ValueError(
                            f"Itinerary differs from published result for {place} {service} {name}"
                        )
                    if end:
                        trips[place] = [round(m, 7), round(d), w, end]
                runs[f"{service}/{option}/{name}"] = dict(
                    links=links, trips=trips, targets=targets
                )
    data = dict(
        places=places,
        services=services,
        coasts=coasts,
        lakes=lakes,
        streams=streams,
        roads=roads,
        runs=runs,
        edges=[
            [
                nodes[e["from_node"]],
                nodes[e["to_node"]],
                [coords(*p) for p in e["coordinates"]],
            ]
            for e in edges
        ],
    )
    raw = json.dumps(
        data, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).replace("<", r"\u003C")
    html = (ROOT / "scripts/national_explorer.html").read_text(encoding="utf-8")
    (folder / "Access.html").write_text(
        html.replace("%%RELIEF%%", raster).replace("%%ATLAS%%", raw), encoding="utf-8"
    )


if __name__ == "__main__":
    gdal.UseExceptions()
    ogr.UseExceptions()
    build(Path(sys.argv[1]))
