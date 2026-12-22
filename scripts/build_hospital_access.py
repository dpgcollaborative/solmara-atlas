"""Estimate the trip from each commune seat to the nearest of the 14 hospitals.

Uses the road, trail and ferry network behind the facility trips. A trip ends at
the centre of the hospital's town, because the new hospitals are not on that network.
"""

import argparse
import csv
import json
from pathlib import Path

from build_travel import MODES, SEASONS, adjacency, shortest_paths

DATA = Path(__file__).resolve().parents[1] / "data"


def build():
    network = json.loads((DATA / "country/network.json").read_text(encoding="utf-8"))
    points = {k: tuple(v) for k, v in network["points"].items()}
    with (DATA / "health/facilities.csv").open(encoding="utf-8") as source:
        hospitals = [r for r in csv.DictReader(source) if "hospital" in r["level"]]
    seats = sorted(k for k in points if k.startswith("ST-"))
    for index, season in enumerate(SEASONS):
        for mode in MODES:
            graph = adjacency(network["edges"], mode, index)
            for seat in seats:
                best, _ = shortest_paths(graph, points[seat])
                trips = [
                    (best[points[h["settlementId"]]][0], h["id"])
                    for h in hospitals
                    if points[h["settlementId"]] in best
                ]
                minutes, hospital = min(trips, default=(None, ""))
                yield {
                    "settlementId": seat,
                    "season": season,
                    "mode": mode,
                    "minutes": "" if minutes is None else round(minutes),
                    "hospitalId": hospital,
                }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA / "health")
    rows = sorted(build(), key=lambda r: (r["settlementId"], r["season"], r["mode"]))
    path = parser.parse_args().output / "hospital-access.csv"
    with path.open("w", encoding="utf-8", newline="") as dest:
        writer = csv.DictWriter(dest, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
