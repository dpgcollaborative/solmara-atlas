"""Build one offline cross-agency workshop from the verified story inputs."""

import argparse
import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path

if __package__:
    from .journeys_cases import halvi, nela, orra
    from .journeys_sources import load_sources
else:
    from journeys_cases import halvi, nela, orra
    from journeys_sources import load_sources

ROOT = Path(__file__).resolve().parents[1]
RESULTS = {
    "nela": ("credited", 600, 0),
    "halvi": ("collected", 1600, 0),
    "orra": ("redeemed", 0, 1),
}
PREDECESSORS = {
    "nela": {
        "authorize": {"confirm", "correct"},
        "trace": {"authorize"},
        "credited": {"authorize", "trace"},
    },
    "halvi": {
        "hold": {"early", "rebook"},
        "review": {"hold"},
        "collected": {"early", "rebook", "review"},
    },
    "orra": {"issued": {"verify", "revisit"}, "redeemed": {"issued"}},
}


def validate(data):
    references = []
    for key, (final, amount, packs) in RESULTS.items():
        case = data["cases"][key]
        steps = case["steps"]
        seen = set()

        def walk(name, previous):
            if name not in steps or name in previous:
                raise ValueError(f"Invalid transition for {key} to {name}")
            node = steps[name]
            seen.add(name)
            if not all(
                node[field].strip()
                for field in ("office", "title", "reason", "evidence", "notice")
            ):
                raise ValueError(f"Incomplete handoff for {key}/{name}")
            if (node["xsl"], node["packs"]) != (
                (amount, packs) if name == final else (0, 0)
            ):
                raise ValueError(f"Unexpected delivery for {key}/{name}")
            if name == final and node["next"]:
                raise ValueError(f"Duplicate delivery possible for {key}/{name}")
            for child, label in node["next"].items():
                if not label.strip():
                    raise ValueError(f"Missing option for {key}/{name}")
                allowed = PREDECESSORS[key].get(child)
                if allowed and name not in allowed:
                    raise ValueError(f"Missing prerequisite for {key}/{child}")
                walk(child, previous | {name})

        walk("start", set())
        if final not in seen or steps.keys() != seen:
            raise ValueError(f"Unreachable outcome for {key}")
        dates = []
        for item in case["history"]:
            references.extend(item["ids"])
            dates.append(item["date"])
            if any(
                data["events"][event]["date"] != item["date"] for event in item["ids"]
            ):
                raise ValueError(f"Conflicting dates in {key}")
        if sorted(dates) != dates or date.fromisoformat(
            dates[-1]
        ) >= date.fromisoformat(case["date"]):
            raise ValueError(f"Invalid exercise date for {key}")
    if Counter(references) != Counter(data["events"].keys()):
        raise ValueError("Each timeline record must appear once")


def geography(root, data):
    # A small locator shows settlement centres, never door-level positions.
    areas = "data/administrative/solmara-adm1.geojson"
    gazetteer = "data/administrative/solmara-gazetteer.csv"
    data["sources"].update(areas=areas, gazetteer=gazetteer)
    with (root / gazetteer).open(encoding="utf-8-sig", newline="") as file:
        places = {row["place_id"]: row for row in csv.DictReader(file)}
    regions = json.loads((root / areas).read_bytes())["features"]
    rings = []
    for feature in regions:
        geometry = feature["geometry"]
        polygons = geometry["coordinates"]
        if geometry["type"] == "Polygon":
            polygons = [polygons]
        rings.extend(polygon[0] for polygon in polygons)
    xs, ys = zip(*(point[:2] for ring in rings for point in ring))
    west, north = min(xs), max(ys)
    scale = min(168 / (max(xs) - west), 106 / (north - min(ys)))

    def point(x, y):
        return [round(6 + (x - west) * scale, 1), round(6 + (north - y) * scale, 1)]

    for case in data["cases"].values():
        place = places[data["homes"][case["household"]]["place"]]
        case["place"] = place["name"]
        case["province"] = place["province_name"]
        case["point"] = point(float(place["longitude"]), float(place["latitude"]))
    data["map"] = "".join(
        "M" + " ".join(f"{x},{y}" for x, y in (point(*p[:2]) for p in ring)) + "Z"
        for ring in rings
    )


def build(root, published=None):
    data = load_sources(root, published)
    data["cases"] = {"nela": nela(), "halvi": halvi(data["trips"]), "orra": orra()}
    data["sources"]["policy"] = "COUNTRY.md"
    for case in data["cases"].values():
        case["history"] = [
            dict(title=title, ids=ids, date=data["events"][ids[0]]["date"])
            for title, *ids in case["history"]
        ]
    geography(root, data)
    validate(data)
    return data


def render(root, data):
    scripts = root / "scripts"
    template = (scripts / "journeys_view.html").read_text(encoding="utf-8")
    content = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    return (
        template.replace(
            "/* STYLE */", (scripts / "journeys_view.css").read_text(encoding="utf-8")
        )
        .replace(
            "/* REPLAY */", (scripts / "journeys_view.js").read_text(encoding="utf-8")
        )
        .replace("/* DATA */", content)
    )


def write_page(target, page, *, check):
    encoded = page.encode("utf-8")
    if check:
        if not target.exists() or target.read_bytes() != encoded:
            raise ValueError(
                f"{target} is missing or stale. Run scripts/journeys_build.py"
            )
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without writing")
    parser.add_argument(
        "--published", type=Path, help="use the public ZIP for the health timeline"
    )
    args = parser.parse_args()
    target = ROOT / "journeys/index.html"
    try:
        data = build(ROOT, args.published)
        write_page(target, render(ROOT, data), check=args.check)
    except (ValueError, FileNotFoundError) as error:
        parser.error(str(error))
    print(
        "Verified" if args.check else "Built",
        "journeys/index.html with 3 cases and 13 event records.",
    )


if __name__ == "__main__":
    main()
