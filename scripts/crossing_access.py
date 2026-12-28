"""Close one crossing or ferry at a time and recompute hospital access.

Print CSV with one independent experiment per row. All counts use residents
at settlement centres, under mixed-mode assumptions. Never sum across rows.
"""

import argparse
from contextlib import closing
import csv
import json
from pathlib import Path
import sys

from national_catalog import read
from national_transport import Router


def effects(rows, times):
    disconnected = delayed = lost = 0
    worst = hours = 0.0
    for place, n, before in rows:
        if before is None:
            continue
        after = times.get(place)
        if after is None:
            disconnected += n
        elif after < before - 1e-6:
            raise ValueError(f"Access improved after closure at {place}")
        elif after > before + 1e-6:
            delayed += n
            worst = max(worst, after - before)
            hours += n * (after - before) / 60
        if before <= 60 and (after is None or after > 60):
            lost += n
    return dict(
        newly_cut_off=disconnected,
        delayed=delayed,
        lost_within_hour=lost,
        max_delay_min=round(worst, 2),
        additional_person_hours=round(hours, 2),
    )


PLANS = ("named", "min_time", "max_60")


def screen(package, season, plan="named", *, runs=None):
    if plan not in PLANS:
        raise ValueError(f"Unknown hospital plan {plan}")
    router = Router(package)
    with closing(read(package)) as db:
        (release,) = db.execute(
            "SELECT id FROM model_releases ORDER BY fid DESC LIMIT 1"
        ).fetchone()
        assets = db.execute("""
           SELECT x.id,x.kind,r.river_name,x.modelled
           FROM net_crossings x LEFT JOIN water_reaches r ON r.reach_id=x.reach_id
           UNION SELECT ferry_id,'ferry',name,modelled FROM net_edges WHERE ferry_id IS NOT NULL
           ORDER BY 1
        """).fetchall()
        targets = [
            s
            for (s,) in db.execute(
                "SELECT id FROM services WHERE kind IN ('referral-hospital','district-hospital')"
            )
        ]
        rows = db.execute(
            """SELECT place_id,residents,minutes FROM service_access
                    WHERE category='hospital' AND scenario=?""",
            (season + "_mixed",),
        ).fetchall()
        if plan != "named":
            targets.extend(
                s
                for (s,) in db.execute(
                    f"SELECT id FROM hospital_candidates WHERE {plan}=1"
                )
            )
            rows = db.execute(
                """SELECT a.place_id,p.residents,a.minutes
                  FROM planning_access a JOIN places p ON a.place_id=p.place_id
                  WHERE a.plan=? AND a.scenario=?""",
                (plan, season + "_mixed"),
            ).fetchall()
    if not rows or not targets:
        raise ValueError("Missing national hospital scenario")
    for asset, kind, name, modelled in assets:
        times = router.targets(targets, mode="mixed", season=season, closed=(asset,))
        delta = effects(rows, {k: v[0] for k, v in times.items()})
        if runs is not None:
            points = []
            for key, _, before in rows:
                if before is None:
                    continue
                if key not in times:
                    points.append([key, None])
                elif times[key][0] > before + 1e-6:
                    points.append([key, round(times[key][0] - before, 3)])
            runs.setdefault(f"{season}/{plan}", {})[asset] = dict(
                cut=delta["newly_cut_off"],
                delay=delta["delayed"],
                hour=delta["lost_within_hour"],
                max=delta["max_delay_min"],
                points=points,
            )
        yield dict(
            release=release,
            season=season,
            plan=plan,
            asset=asset,
            kind=kind,
            river_or_ferry=name,
            modelled=modelled,
            **delta,
        )


def write_view(package, output, runs):
    """Add geographic context to independently computed closure outcomes."""
    from osgeo import ogr, gdal
    from national_explorer import relief

    gdal.UseExceptions()
    gt, surface = relief(package.parent / "elevation_100m.tif")

    def xy(p):
        return [round(v, 1) for v in gdal.ApplyGeoTransform(gt, *p[:2])]

    def point(f):
        return xy(f.geometry().GetPoint_2D(0))

    def path(g):
        if g.GetGeometryCount():
            return "".join(path(part) for part in g)
        return "M" + " ".join("%g,%g" % tuple(xy(p)) for p in g.GetPoints())

    with ogr.Open(str(package)) as db:
        table = db.GetLayerByName
        version = list(table("model_releases"))[-1]["id"]
        places = {
            f["place_id"]: dict(
                xy=point(f),
                n=f["residents"],
                name=f["name"],
                district=f["district_name"],
            )
            for f in table("places")
        }
        hospitals = {
            f["id"]: dict(xy=point(f), name=f["name"])
            for f in table("services")
            if f["kind"] in ("referral-hospital", "district-hospital")
        }
        options = {
            k: [f["id"] for f in table("hospital_candidates") if f[k]]
            for k in PLANS[1:]
        }
        rivers = {f["reach_id"]: f["river_name"] for f in table("water_reaches")}
        streams = "".join(
            path(f.geometry())
            for f in table("water_reaches")
            if f["kind"] == "river" and f["area_km2"] >= 25
        )
        shore = "".join(path(f.geometry()) for f in table("islands"))
        lakes = "".join(path(f.geometry()) for f in table("lakes"))
        roads, names, assets = [], {}, {}
        for f in table("net_edges"):
            if f["ferry_id"]:
                g = f.geometry()
                assets[f["ferry_id"]] = dict(
                    name=f["name"],
                    xy=xy(g.Value(g.Length() / 2).GetPoint_2D(0)),
                    kind="ferry",
                    route=path(g),
                    assumed=False,
                )
                continue
            if f["class"] in ("local road", "main road", "causeway"):
                roads.append(path(f.geometry()))
            label = f["name"]
            if label:
                for code in ("from_node", "to_node"):
                    names.setdefault(f[code], set()).add(label)
        for f in table("net_crossings"):
            coords = point(f)
            near = min(
                places.values(),
                key=lambda p: sum((a - b) ** 2 for a, b in zip(coords, p["xy"])),
            )
            road = next(
                (
                    name
                    for name in sorted(names.get(f["node_id"], ()))
                    if name not in places
                ),
                None,
            )
            river = rivers.get(f["reach_id"])
            name = road or f"{near['name']} {f['kind']}"
            if river:
                name += f" · {river}"
            assets[f["id"]] = dict(
                name=name,
                kind=f["kind"],
                near=near["name"],
                xy=coords,
                assumed=bool(f["modelled"]),
            )
    if set(runs) != {f"{s}/{p}" for s in ("dry", "rainy") for p in PLANS} or any(
        a.keys() != assets.keys() for a in runs.values()
    ):
        raise ValueError("Incomplete crossing results")
    payload = json.dumps(
        dict(
            version=version,
            places=places,
            sites=hospitals,
            options=options,
            assets=assets,
            shore=shore,
            lakes=lakes,
            roads="".join(roads),
            streams=streams,
            runs=runs,
        ),
        sort_keys=True,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("<", r"\u003C")
    source = Path(__file__).with_name("crossing_view.html").read_text(encoding="utf-8")
    with output.open("x", encoding="utf-8") as file:
        file.write(source.replace("%%SURFACE%%", surface).replace("%%ATLAS%%", payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument(
        "--view",
        type=Path,
        help="Write the offline report to a new HTML file next to your CSV",
    )
    args = parser.parse_args()
    runs = {} if args.view else None
    writer = None
    for season in ("dry", "rainy"):
        for plan in PLANS:
            for record in screen(args.package, season, plan, runs=runs):
                if writer is None:
                    writer = csv.DictWriter(
                        sys.stdout, fieldnames=record.keys(), lineterminator="\n"
                    )
                    writer.writeheader()
                writer.writerow(record)
    if args.view:
        write_view(args.package, args.view, runs)
