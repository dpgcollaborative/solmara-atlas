"""Build the timetable study alongside G2, M2 and J1 without editing them."""

import argparse
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import csv
import hashlib
import json
import shutil
import subprocess

from service_journey_regional import paths

ROOT = Path(__file__).resolve().parents[1]
J = ROOT / "data/service-journeys"
PARENTS = {
    "service-journeys": "89a57c7d1ea4d761b23f85bb7c0ebc3f36b5b731c97fcdbb3b7c3b9da3511ba9",
    "reference": "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b",
    "mobility-national": "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43",
}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read():
    pointer = json.loads((ROOT / "data/atlas.json").read_text())
    if (
        pointer["current"] != "2026.8-G2"
        or pointer["manifest_sha256"] != PARENTS["reference"]
    ):
        raise ValueError("G2 pointer changed")
    for name, expected in PARENTS.items():
        file = ROOT / "data" / name / "SHA256SUMS"
        if digest(file) != expected:
            raise ValueError("Unexpected edition " + name)
        if name == "service-journeys":
            for line in file.read_text().splitlines():
                if digest(file.parent / line[66:]) != line[:64]:
                    raise ValueError("Modified J1 file " + line[66:])
    return json.loads(
        (J / "journeys.js")
        .read_text()
        .strip()
        .removeprefix("const study=")
        .removesuffix(";")
    )


# Endpoints, first departure from each terminus, interval and last start in minutes.
PATTERNS = [
    ("0208", "0516", 345, 365, 60, 1110),
    ("0516", "0370", 330, 350, 90, 1080),
    ("0516", "0457", 355, 375, 60, 1100),
    ("0457", "0012", 335, 360, 60, 1110),
    ("0012", "0272", 330, 345, 45, 1140),
    ("0272", "0271", 320, 335, 60, 1100),
    ("0272", "0649", 340, 355, 45, 1150),
    ("0457", "0238", 360, 300, 180, 900),
    ("0238", "0703", 365, 330, 180, 930),
    ("0012", "0649", 355, 345, 60, 1125),
]


def timetable(data):
    net = deepcopy(data["network"])
    labels = {net["places"][p["key"]]: p["name"] for p in data["places"]}
    nodes = {}
    neighbours = defaultdict(list)
    for e in net["edges"]:
        if not e["vehicle"][0]:
            e["mixed"] = [None, None]
        for k, pos in [("a", 0), ("b", -1)]:
            nodes[e[k]] = e["xy"][pos]
            neighbours[e[k]].append(e)
    lines = []
    for j, (a, b, t, u, h, end) in enumerate(PATTERNS, 1):
        a, b = "ST-" + a, "ST-" + b
        route = paths(net, a, "mixed", "dry")[b]["edges"]
        chain = [net["places"][a]]
        for ref in route:
            chain.append(net["edges"][abs(ref) - 1]["b" if ref > 0 else "a"])
        calls = [0]
        distance = 0
        for i, node in enumerate(chain[1:], 1):
            distance += net["edges"][abs(route[i - 1]) - 1]["m"]
            incident = neighbours[node]
            if (
                node in labels
                or (len(incident) > 2 and distance >= 1400)
                or distance >= 5500
            ):
                calls.append(i)
                distance = 0
        lines.append(
            dict(
                id=f"B{j:02d}",
                mode="bus",
                times=[list(range(x, end + 1, h)) for x in (t, u)],
                edges=route,
                nodes=chain,
                calls=calls,
            )
        )
    for i, e in enumerate(net["edges"], 1):
        if not e["ferry"]:
            continue
        nor = e["ferry"] == "FR-01"
        times = (
            [list(range(395, 1100, 120)), list(range(330, 1090, 120))]
            if nor
            else [[645, 1065], [405, 855]]
        )
        chain = [e["b"], e["a"]]
        labels.update(
            zip(
                chain,
                ("Nor jetty", "Salvet pier") if nor else ("Pyr jetty", "Carrowen pier"),
            )
        )
        lines.append(
            dict(
                id=e["ferry"],
                mode="ferry",
                times=times,
                edges=[-i],
                nodes=chain,
                calls=[0, 1],
            )
        )
    # Make every shared change point a call on each intersecting line.
    shared = defaultdict(set)
    for line in lines:
        for i, k in enumerate(line["nodes"]):
            if 0 < i < len(line["nodes"]) - 1:
                shared[k].add(
                    tuple(sorted((line["nodes"][i - 1], line["nodes"][i + 1])))
                )
        shared[line["nodes"][0]].add(())
        shared[line["nodes"][-1]].add(())
    stops = {k for k, v in shared.items() if len(v) > 1}
    stops.update(line["nodes"][i] for line in lines for i in line["calls"])
    stops.add("NN-800557200000_-104621600000")
    labels["NN-800557200000_-104621600000"] = "Orvan trailhead"
    for line in lines:
        line["calls"] = [i for i, k in enumerate(line["nodes"]) if k in stops]
        for i in line["calls"]:
            k = line["nodes"][i]
            if k not in labels:
                near = min(
                    data["places"],
                    key=lambda p: (
                        (p["x"] - nodes[k][0]) ** 2 + (p["y"] - nodes[k][1]) ** 2
                    ),
                )
                labels[k] = f"{near['name']} turn · {line['id']}/{i}"
    return dict(edition="2026.8-R1", parents=PARENTS, lines=lines, labels=labels)


def prepare(out):
    data = read()
    table = timetable(data)
    out.mkdir(parents=True)
    for f in ("journeys.js", "rules.js", "graph.js", "cost.js"):
        shutil.copyfile(J / f, out / f)
    shutil.copytree(J / "places", out / "places")
    (out / "timetable.js").write_text(
        "const timetable="
        + json.dumps(table, separators=(",", ":"), ensure_ascii=False)
        + ";\n"
    )
    with (out / "stops.csv").open("x", newline="") as f:
        w = csv.writer(f)
        w.writerow(["line", "sequence", "node_id", "name", "easting_m", "northing_m"])
        for line in table["lines"]:
            for j, i in enumerate(line["calls"]):
                k = line["nodes"][i]
                num = line["edges"][i - 1 if i else 0]
                e = data["network"]["edges"][abs(num) - 1]
                w.writerow(
                    [
                        line["id"],
                        j,
                        k,
                        table["labels"][k],
                        *e["xy"][0 if k == e["a"] else -1],
                    ]
                )


def engine(out):
    scripts = ROOT / "scripts"
    for src, dst in [("engine.js", "engine.js"), ("query.cjs", "query.cjs")]:
        shutil.copyfile(scripts / ("regional_access_" + src), out / dst)
    source = "\n".join(
        (out / f).read_text() for f in ("rules.js", "cost.js", "graph.js", "engine.js")
    )
    (out / "model.cjs").write_text(
        source + "\nmodule.exports={regionalEngine,Graph,rules};\n"
    )


def web(out):
    engine(out)
    for suffix in ("index.html", "view.css", "map.js", "view.js"):
        shutil.copyfile(ROOT / "scripts" / ("regional_access_" + suffix), out / suffix)


def spatial(out):
    from pyproj import Transformer

    inverse = Transformer.from_crs(32744, 4326, always_xy=True)
    table = json.loads(
        (out / "timetable.js")
        .read_text()
        .strip()
        .removeprefix("const timetable=")
        .removesuffix(";")
    )
    network = read()["network"]
    board = {}
    with (out / "stops.csv").open() as f:
        for row in csv.DictReader(f):
            key = row["node_id"]
            if key not in board:
                xy = inverse.transform(
                    float(row["easting_m"]), float(row["northing_m"]), errcheck=True
                )
                board[key] = dict(
                    type="Feature",
                    geometry=dict(type="Point", coordinates=xy),
                    properties=dict(
                        node_id=key, name=row["name"], lines=[], basis="R1 scenario"
                    ),
                )
            board[key]["properties"]["lines"].append(row["line"])
    for record in board.values():
        properties = record["properties"]
        properties["lines"] = " ".join(properties["lines"])
    shapes = []
    for line in table["lines"]:
        path = []
        wet = True
        for ref in line["edges"]:
            e = network["edges"][abs(ref) - 1]
            if line["mode"] == "bus" and not e["vehicle"][1]:
                wet = False
            segments = e["xy"] if ref > 0 else e["xy"][::-1]
            path.extend(
                inverse.transform(*p, errcheck=True)
                for p in segments[int(bool(path)) :]
            )
        shapes.append(
            dict(
                type="Feature",
                geometry=dict(type="LineString", coordinates=path),
                properties=dict(
                    line=line["id"],
                    mode=line["mode"],
                    start=table["labels"][line["nodes"][0]],
                    end=table["labels"][line["nodes"][-1]],
                    calls=len(line["calls"]),
                    rain=wet,
                    storm=wet and line["mode"] == "bus",
                    basis="R1 scenario",
                ),
            )
        )
    for name, records in (("lines", shapes), ("boarding", list(board.values()))):
        (out / (name + ".geojson")).write_text(
            json.dumps(
                dict(type="FeatureCollection", features=records),
                ensure_ascii=False,
                separators=(",", ":"),
            )
            + "\n"
        )


def seal(out):
    for name in ("REGIONAL-ACCESS.md", "REGIONAL-ACCESS-SOURCES.md"):
        guide = (ROOT / name).read_text().replace("](data/regional-access/", "](")
        for doc in ("TRANSPORT.md", "REFERENCE.md", "MOBILITY-SOURCES.md"):
            guide = guide.replace("](" + doc + ")", "](REGIONAL-ACCESS.md)")
        (out / name).write_text(guide)
    with (out / "SHA256SUMS").open("x") as f:
        for p in sorted(out.rglob("*")):
            if p.is_file() and not p.name.startswith(".") and p.name != "SHA256SUMS":
                f.write(f"{digest(p)}  {p.relative_to(out)}\n")


def build(out):
    prepare(out)
    web(out)
    spatial(out)
    subprocess.run(
        ["node", ROOT / "scripts/regional_access_audit.cjs", out], check=True
    )
    seal(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New folder for the standalone R1 study")
    build(parser.parse_args().out.resolve())
