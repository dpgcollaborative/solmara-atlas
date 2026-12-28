"""An offline, self-contained view of the four studies and operational rerouting."""

import argparse
import json
from pathlib import Path
import math
import base64
import tempfile
import numpy as np
from osgeo import ogr, gdal
from national_explorer import relief
from surface_plates import plates


def excess_maps(folder):
    """Classify co-registered excess in mm, retaining an explicit sea mask."""
    images = {}
    colours = np.array(
        [
            [238, 217, 155],
            [176, 203, 141],
            [96, 184, 158],
            [39, 137, 156],
            [29, 79, 132],
        ]
    )
    for event in ("rainy", "drained", "cyclone"):
        with gdal.Open(
            str(folder.parent / "studies/runoff" / (event + "_excess_mm.tif"))
        ) as ds:
            z = ds.ReadAsArray()
        canvas = gdal.GetDriverByName("MEM").Create(
            "", z.shape[1], z.shape[0], 4, gdal.GDT_Byte
        )
        code = np.digitize(z, [10, 40, 80, 120])
        for i in range(3):
            canvas.GetRasterBand(i + 1).WriteArray(colours[code, i].astype("u1"))
        canvas.GetRasterBand(4).WriteArray(np.where(z >= 0, 255, 0).astype("u1"))
        canvas.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "map.webp"
            with gdal.Translate(
                str(path), canvas, format="WEBP", creationOptions=["LOSSLESS=YES"]
            ) as ds:
                ds.FlushCache()
            images[event] = "data:image/webp;base64," + base64.b64encode(
                path.read_bytes()
            ).decode("ascii")
    return images


def render(folder):
    gt, raster = relief(folder.parent / "national/elevation_100m.tif")

    def coords(x, y, *_):
        return [round(v, 1) for v in gdal.ApplyGeoTransform(gt, x, y)]

    def path(line):
        return "M" + " ".join("%g,%g" % tuple(coords(*p)) for p in line)

    def polygon(g):
        if g.GetGeometryName() == "POLYGON":
            return "".join(path(r.GetPoints()) + "Z" for r in g)
        return "".join(polygon(part) for part in g)

    summary = json.loads((folder / "summary.json").read_text())
    with ogr.Open(str(folder / "solmara.gpkg")) as db:

        def table(name):
            return db.GetLayerByName(name)

        def xy(row):
            return coords(*row.geometry().GetPoint_2D(0))

        def data(f, *keys):
            return {k: f[k] for k in keys}

        places = {
            f["id"]: {
                **f.items(),
                "xy": xy(f),
                "storm": {},
                "radio": [],
                "care": {},
                "waterRun": {},
                "routes": {},
            }
            for f in table("current_places")
        }
        for f in table("storm_places"):
            places[f["place_id"]]["storm"][f["scenario"]] = [
                f["rain_mm"],
                f["excess_mm"],
            ]
        for f in table("radio_retrofits"):
            if f["both"]:
                places[f["place_id"]]["radio"].append(f["site_id"])
        for f in table("care_access"):
            places[f["place_id"]]["care"][f["layout"] + "/" + f["scenario"]] = [
                f[k]
                for k in (
                    "accessmod_minutes",
                    "served",
                    "unmet",
                    "beyond_hour",
                    "unreachable",
                    "unknown",
                    "accessmod_status",
                )
            ]
        for f in table("water_pressure"):
            places[f["place_id"]]["waterRun"][f["scenario"]] = [
                round(f[k], 3)
                for k in (
                    "min_pressure_m",
                    "max_pressure_m",
                    "hours_below_15m",
                    "requested_m3",
                    "delivered_m3",
                )
            ]
        for f in table("water_elevation"):
            places[f["place_id"]]["waterRun"]["elevation"] = [
                round(f[k], 3)
                for k in (
                    "revised_min_m",
                    "revised_max_m",
                    "hours_below_15m",
                    "requested_m3",
                    "delivered_m3",
                )
            ]
        for f in table("operational_access"):
            if f["category"] == "hospital":
                places[f["place_id"]]["routes"][f["scenario"]] = [
                    f["minutes"],
                    f["service_id"],
                ]
        coast = "".join(polygon(f.geometry()) for f in table("islands"))
        lakes = "".join(polygon(f.geometry()) for f in table("lakes"))
        streams = [
            "".join(
                path(f.geometry().GetPoints())
                for f in table("water_reaches")
                if f["kind"] == "river" and (f["area_km2"] >= 40) == major
            )
            for major in [False, True]
        ]
        roads = [
            "".join(
                path(f.geometry().GetPoints())
                for f in table("net_edges")
                if f["class"] in kinds and not f["modelled"]
            )
            for kinds in (("local road", "causeway"), ("main road",), ("ferry",))
        ]
        crossing = {}
        river = {f["reach_id"]: f["river_name"] for f in table("water_reaches")}
        for f in table("storm_crossings"):
            key = f["crossing_id"]
            loc = xy(f)
            if key not in crossing:
                near = min(places.values(), key=lambda p: math.dist(p["xy"], loc))
                crossing[key] = dict(
                    xy=loc,
                    label=river[f["reach_id"]] or near["name"],
                    kind=f["kind"],
                    near=near["name"],
                    flags={},
                )
            crossing[key]["flags"][f["scenario"]] = f["flag"]
        for f in table("net_edges"):
            key = f["ferry_id"]
            if key:
                mid = f.geometry().Value(f.geometry().Length() / 2)
                crossing[key] = dict(
                    xy=coords(*mid.GetPoint_2D(0)),
                    label={"FR-01": "Nor", "FR-02": "Pyr"}[key],
                    kind="ferry",
                    flags={},
                )
        sites = [
            dict(
                xy=xy(f),
                **data(
                    f,
                    "layout",
                    "scenario",
                    "name",
                    "status",
                    "beds",
                    "capacity",
                    "served",
                ),
            )
            for f in table("care_sites")
        ]
        hospitals = {
            f["id"]: f["name"]
            for f in table("services")
            if f["kind"].endswith("-hospital")
        }
        towers = {
            f["id"]: dict(xy=xy(f), **data(f, "name", "service", "backhaul", "power"))
            for f in table("radio_stations")
        }
        tanks = [xy(f) for f in table("water_tanks")]
        feeders = "".join(
            path(f.geometry().GetPoints()) for f in table("water_feeders")
        )
        changes = {}
        for f in table("restoration_changes"):
            changes.setdefault(f["run_id"], {})[f["place_id"]] = [
                f["minutes"],
                f["service_id"],
            ]
        capacity = {
            f["id"]: data(
                f,
                "homes_55",
                "homes_60",
                "homes_65",
                "served",
                "maximum_served",
                "allocation_gap",
            )
            for f in table("care_capacity")
        }
        restore = [
            data(f, "scenario", "asset_a", "asset_b", "reconnected", "new_within_hour")
            for f in table("restoration")
        ]
    local = plates(folder)
    pulse = json.loads((folder.parent / "studies/runoff/audit.json").read_text())[
        "pulse"
    ]
    for key, item in local.items():
        item["audit"] = pulse[key]
    payload = dict(
        local=local,
        places=places,
        excess=excess_maps(folder),
        coast=coast,
        lakes=lakes,
        streams=streams,
        roads=roads,
        crossing=crossing,
        sites=sites,
        hospitals=hospitals,
        towers=towers,
        tanks=tanks,
        feeders=feeders,
        capacity=capacity,
        changes=changes,
        restore=restore,
        closed=summary["restrictions"],
        events=summary["runoff"],
        release=summary["release"],
    )
    raw = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    html = Path(__file__).with_suffix(".html").read_text()
    (folder / "Simulations.html").write_text(
        html.replace("__DATA__", raw).replace("__RELIEF__", raster)
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    render(cli.parse_args().folder.resolve())
