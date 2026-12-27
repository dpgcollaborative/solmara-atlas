"""Explore one outage or vary a journey assumption using only standard Python.

Use 'rank power' to find dependent places, then 'fail power LINK_ID' to list
exposed residents. 'access hospital rainy_mixed' provides travel sensitivity.
"""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

SYSTEMS = ("power", "water", "fibre", "mast")


def rank(db, system):
    """Exposure to a single break without emergency repair or rerouting."""
    if system == "mast":
        return [
            dict(id=site, places=n, residents=r)
            for site, n, r in db.execute("""
          SELECT t.id,count(a.id),coalesce(sum(a.residents),0) FROM tower_supply t
          LEFT JOIN availability a ON t.id=a.sole_mast
          GROUP BY t.id ORDER BY 3 DESC,t.id""")
        ]
    return [
        dict(id=key, places=n, residents=r)
        for key, n, r in db.execute(
            """
      SELECT link_id,count(*),sum(residents) FROM utility_routes r
      JOIN availability a ON a.id=r.place_id WHERE utility=?
      GROUP BY link_id ORDER BY 3 DESC,1""",
            (system,),
        )
    ]


def outage(db, system, asset):
    if not any(r["id"] == asset for r in rank(db, system)):
        raise ValueError(f"Unknown {system} asset {asset}")
    if system == "mast":
        sql = "SELECT id FROM availability WHERE sole_mast=?"
        params = (asset,)
        basis = "Only geometric sightline lost. Outdoor reception and subscriptions are separate."
    else:
        sql = "SELECT place_id FROM utility_routes WHERE utility=? AND link_id=?"
        params = (system, asset)
        basis = "Place lies downstream on a modelled corridor. No restoration or alternate feed."
    places = sorted({r[0] for r in db.execute(sql, params)})
    population = Counter()
    for key, n, h in db.execute("SELECT id,residents,households FROM availability"):
        if key in places:
            population.update(residents=n, households=h)
    states = Counter()
    for place, state in db.execute("SELECT place_id,on_grid_loss FROM facility_supply"):
        if place in places:
            states[state if system == "power" else "review"] += 1
    return dict(
        asset=asset,
        system=system,
        basis=basis,
        place_ids=places,
        places=len(places),
        households=population["households"],
        residents=population["residents"],
        sites=sum(states.values()),
        facility_state=dict(states),
    )


def sensitivity(db, category, scenario):
    """Travel speeds ±20%. Scheduled waiting time stays fixed.

    The alternative approach adds an illustrative walk from each residential
    point to its own place centre. It does not assert an accessible straight
    path or a shortest route from the door.
    """
    base = list(
        db.execute(
            """SELECT residents,minutes,wait_min,season
             FROM service_access WHERE category=? AND scenario=?""",
            (category, scenario),
        )
    )
    if not base:
        raise ValueError(f"Unknown service or scenario: {category} {scenario}")
    speed = 4 if base[0][3] == "dry" else 3

    def tally(pairs):
        counts = dict(population=0, unreachable=0, within30=0, within60=0, within120=0)
        for pop, m in pairs:
            counts["population"] += pop
            if m is None:
                counts["unreachable"] += pop
            else:
                for t in (30, 60, 120):
                    if m <= t:
                        counts[f"within{t}"] += pop
        return counts

    result = {}
    for name, factor in [("anchor", 1), ("slower", 0.8), ("faster", 1.2)]:
        result[name] = tally(
            (n, None if m is None else (m - w) / factor + w) for n, m, w, _ in base
        )
    result["via_anchor"] = tally(
        db.execute(
            """SELECT o.residents, a.minutes+o.anchor_m*0.06/?
            FROM residential_points o JOIN service_access a ON o.place_id=a.place_id
            WHERE a.category=? AND a.scenario=?""",
            (speed, category, scenario),
        )
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    sub = parser.add_subparsers(dest="operation", required=True)
    for name in ("rank", "fail"):
        option = sub.add_parser(name)
        option.add_argument("system", choices=SYSTEMS)
        if name == "fail":
            option.add_argument("asset")
        else:
            option.add_argument("--top", type=int, default=10)
    access = sub.add_parser("access")
    access.add_argument("category")
    access.add_argument("scenario")
    args = parser.parse_args()
    try:
        with closing(
            sqlite3.connect(args.package.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            if args.operation == "rank":
                if args.top < 1:
                    raise ValueError("Specify a positive number of results")
                result = rank(db, args.system)[: args.top]
            elif args.operation == "fail":
                result = outage(db, args.system, args.asset)
            else:
                result = sensitivity(db, args.category, args.scenario)
        print(json.dumps(result, indent=2))
    except (ValueError, sqlite3.Error) as error:
        parser.error(str(error))
