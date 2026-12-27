"""Recompute G2 journeys over the shared regional graph, with S1 approaches."""

from contextlib import closing
from pathlib import Path
import argparse
import json
from reference_register import FIELD, ADDRESS, attach, read
import field_walks
import hillside_access


def graph_check(national):
    """The staged graph must have identical costs and destinations for reuse."""
    with closing(read(national)) as db:
        attach(db, "base", FIELD / "solmara.gpkg")
        for table in ("net_edges", "net_nodes", "net_stops", "services"):
            for left, right in (("main", "base"), ("base", "main")):
                if db.execute(
                    f"select * from {left}.{table} except select * from {right}.{table} limit 1"
                ).fetchone():
                    raise ValueError(
                        f"Different {table}, recalculate against final graph"
                    )


def build(folder):
    national = folder / "solmara.gpkg"
    if not national.exists():
        national = FIELD / "solmara.gpkg"
    graph_check(national)
    edition, review = hillside_access.check_approaches(folder)
    if edition not in (ADDRESS, "DRAFT-A4", "STAGED-A4") or len(review) != 13:
        raise ValueError("Expected A4 with the 13 split terraces")
    out = folder / "walks"
    report = field_walks.calculate(folder, national, out)
    if report["walks"] != 252263 or report["terrace_walks"] != 26:
        raise ValueError("Missing G2 walk or terrace")
    report.update(edition=ADDRESS, site_revision="2026.8-S1")
    rules = report["assumptions"]
    for key, value in rules.items():
        if isinstance(value, str):
            rules[key] = value.replace("A3", "A4")
    rules["steps"] = (
        "The 26 S1 approaches count exterior risers only. Local step-lane status is unknown in G2. A zero is not evidence of step-free access."
    )
    rules["grade"] = (
        "Maximum terrain grade along the plan, using a 25 m grid in Orvan and 100 m elsewhere. Missing grades remain unknown."
    )
    rules["no_steps_min"] = (
        "Screen the known S1 door-to-gate steps only. Do not compare this screen with A3 or infer accessible journeys."
    )
    (out / "summary.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(build(cli.parse_args().folder.resolve())["walks"], "walks")
