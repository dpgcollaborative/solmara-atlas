"""Rebuild door access in a new field folder and compare with the 2026.8 walks.

The original 13 sites with retaining heights over 3 m may change their
door-to-gate profiles. Keep every public join, onward route and weight fixed.
The separate weighted first-mile study uses the same terrace lengths.
"""

from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import sqlite3

import numpy as np

import field_walks
from map_districts import shapes

FIELD = Path(__file__).resolve().parents[1] / "data/field"


def sites(folder):
    with (folder / "terraces/terraces.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    result = {r["walk_id"]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError("Repeated terrace walk")
    return result


def check_approaches(folder):
    """Reconcile the routing CSV with the actual XYZ line and registered walk."""
    original = sites(FIELD)
    review = {k for k, r in original.items() if float(r["max_wall_m"]) > 3}
    pending = sites(folder)
    if pending.keys() != original.keys():
        raise ValueError("Changed terrace walk IDs")
    with (
        closing(field_walks.read(folder / "addresses/addresses.gpkg")) as db,
        closing(field_walks.read(folder / "terraces/terraces.gpkg")) as geo,
    ):
        geo.row_factory = sqlite3.Row
        for row in geo.execute("SELECT * FROM approaches"):
            key = row["walk_id"]
            values = pending.pop(key, None)
            if not values:
                raise ValueError(f"Unexpected approach at {key}")
            fixed = (
                "building_id",
                "door_id",
                "place_id",
                "parcel_id",
                "residents",
                "households",
                "run_m",
                "gate_m",
            )
            fields = (*fixed, "pad_m", "length_m", "steps")
            for name in fields:
                convert = str if name.endswith("_id") else float
                if convert(values[name]) != row[name] or (
                    (name in fixed or key not in review)
                    and convert(original[key][name]) != row[name]
                ):
                    raise ValueError(f"Unexpected {name} at {key}")
            (raw,) = db.execute(
                "SELECT geom FROM walks WHERE id=? AND door_id=?",
                (key, row["door_id"]),
            ).fetchone()
            path, walk = shapes([row["geom"], raw])
            xyz = np.asarray(path.coords)
            if (
                not path.has_z
                or not np.isfinite(xyz).all()
                or not np.allclose(xyz[[0, -1], :2], walk.coords[:2], atol=1e-6, rtol=0)
                or not np.allclose(
                    xyz[[0, -1], 2],
                    [row["pad_m"], row["gate_m"]],
                    atol=0.000051,
                    rtol=0,
                )
            ):
                raise ValueError(f"Door or gate mismatch at {key}")
            legs = np.diff(xyz, axis=0)
            length = np.linalg.norm(legs, axis=1).sum()
            vertical = np.linalg.norm(legs[:, :2], axis=1) < 1e-6
            if (
                abs(length - row["length_m"]) > 0.000051
                or np.count_nonzero(vertical) != row["steps"]
                or (legs[vertical, 2] == 0).any()
            ):
                raise ValueError(f"Incorrect 3D length or risers at {key}")
        if pending:
            raise ValueError(f"Missing approaches for {sorted(pending)}")
        ((edition,),) = db.execute("SELECT version FROM edition")
    return edition, review


def change(old, new):
    """Only the approach and the known-steps screen may affect travel time."""
    key = old["walk_id"]
    a, b = {}, {}
    for name, left in old.items():
        right = new[name]
        if name == "steps":
            a[name], b[name] = int(left), int(right)
        elif name == "effective_m" or name.endswith("_min"):
            a[name] = float(left) if left else None
            b[name] = float(right) if right else None
        elif left != right:
            raise ValueError(f"Unexpected change in {name} at {key}")
    delta = {}
    for season, speed in field_walks.SPEEDS.items():
        diff = (b["effective_m"] - a["effective_m"]) * 0.06 / speed
        for mode in ("walk", "hospital", "foot", "suspended"):
            name = f"{season}_{mode}_min"
            if a[name] is None and b[name] is None:
                continue
            # Distances in effective.csv are rounded to 0.1 mm, times to 1e-7 min.
            if (
                a[name] is None
                or b[name] is None
                or abs(b[name] - a[name] - diff) > 0.000004
            ):
                raise ValueError(f"Onward time changed for {name} at {key}")
        hospital = season + "_hospital_min"
        delta[season] = (
            None if a[hospital] is None else round((b[hospital] - a[hospital]) * 60, 6)
        )
        blocked = b["steps"] or float(new["step_lane_m"])
        if b[season + "_no_steps_min"] != (None if blocked else b[hospital]):
            raise ValueError(f"Incorrect known-steps screen at {key}")
    return dict(
        door_id=old["door_id"],
        place_id=old["place_id"],
        residents=int(old["residents"]),
        households=int(old["households"]),
        changed=a != b,
        hospital_delta_s=delta,
        before=a,
        after=b,
    )


def compare(out, review):
    """Check every output walk, keeping before and after costs for the 13 sites."""
    records = {}
    with (
        gzip.open(FIELD / "walks/effective.csv.gz", "rt", newline="") as previous,
        gzip.open(out / "effective.csv.gz", "rt", newline="") as current,
    ):
        before, after = csv.reader(previous), csv.reader(current)
        columns = next(before)
        if columns != next(after):
            raise ValueError("Changed walk schema")
        for old, new in zip(before, after, strict=True):
            key = old[0]
            if key not in review:
                if old != new:
                    raise ValueError(f"Unrelated walk changed at {key}")
                continue
            records[key] = change(
                dict(zip(columns, old, strict=True)),
                dict(zip(columns, new, strict=True)),
            )
    if records.keys() != review:
        raise ValueError("Incomplete hillside walk results")
    return records


def totals(folder, sites):
    summary = json.loads((folder / "walks/summary.json").read_text(encoding="utf-8"))
    counts = {k: v for k, v in summary.items() if isinstance(v, int)}
    counts["risers"] = sum(int(r["steps"]) for r in sites.values())
    return counts


def build(folder: Path):
    out = folder / "walks"
    if out.exists():
        raise FileExistsError(out)
    edition, review = check_approaches(folder)
    report = field_walks.calculate(folder, folder / "solmara.gpkg", out)
    if report["edition"] != edition:
        report["edition"] = edition
        (out / "summary.json").write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    records = compare(out, review)
    changed = [r for r in records.values() if r["changed"]]
    audit = dict(
        baseline="2026.8-A3",
        edition=edition,
        method="National counts use residents once per door. Risers cover all 26 terraces. Walks compare the 13 original walls over 3 m. Null means no route under the selected screen.",
        before=totals(FIELD, sites(FIELD)),
        after=totals(folder, sites(folder)),
        changed_walks=len(changed),
        changed_residents=sum(r["residents"] for r in changed),
        changed_households=sum(r["households"] for r in changed),
        walks=records,
    )
    with (out / "hillside.json").open("x", encoding="utf-8") as file:
        json.dump(audit, file, indent=2, allow_nan=False)
        file.write("\n")
    return report
