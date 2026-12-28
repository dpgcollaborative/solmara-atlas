"""Optional same-settlement walking routes to I1 cash desks on the M2 baseline."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import gzip
from heapq import heappush, heappop
from io import TextIOWrapper
from math import isfinite
from pathlib import Path

import population_households as ph
from population_verify import check_identity
from reference_release import digest, read

M2 = "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43"
# The M2 link table carries five decimal places. Sum integers so exact ties
# cannot flip with the order along a route.
SCALE = 100000


def network(doors, links):
    """Fold each door's private chain into one cost, wholly outside the shared graph."""
    graph = defaultdict(list)
    private = defaultdict(list)
    for a, b, length, source in links:
        if not isfinite(length) or length <= 0:
            raise ValueError("Invalid M2 link length")
        cost = round(length * SCALE)
        if cost <= 0 or abs(cost - length * SCALE) > 1e-5:
            raise ValueError("Unsupported M2 link precision")
        if source and source.startswith(("D-", "ENTRY:")):
            key = source.removeprefix("ENTRY:")
            if key not in doors:
                raise ValueError(f"Unrecognised private link {source}")
            private[key].append((a, b, cost))
        else:
            graph[a].append((b, cost))
            graph[b].append((a, cost))
    if private.keys() != doors.keys():
        raise ValueError("Missing private leg")
    ends = {}
    for key, legs in private.items():
        node, total = doors[key], 0
        while legs:
            choices = [i for i, (a, b, _) in enumerate(legs) if node in (a, b)]
            if len(choices) != 1:
                raise ValueError(f"Broken or branching gate at {key}")
            a, b, cost = legs.pop(choices[0])
            node = a if node == b else b
            total += cost
        ends[key] = node, total
    return graph, ends


def matches(graph, ends, homes, sites):
    """Multi-source Dijkstra. Strictly shorter wins, then the smallest site ID."""
    same = {}
    best = {}
    queue = []
    for site, door in sorted(sites):
        same.setdefault(door, site)
        node, cost = ends[door]
        if node not in best or (cost, site) < best[node]:
            best[node] = cost, site
            heappush(queue, (cost, site, node))
    while queue:
        cost, site, node = heappop(queue)
        if (cost, site) != best[node]:
            continue
        for v, weight in graph.get(node, ()):
            candidate = cost + weight, site
            if v not in best or candidate < best[v]:
                best[v] = candidate
                heappush(queue, (*candidate, v))
    for door in homes:
        node, cost = ends[door]
        if door in same:
            yield door, same[door], 0
        elif node in best:
            length, site = best[node]
            yield door, site, (length + cost) / SCALE


def verify(reference, population, mobility):
    if (
        digest(reference / "SHA256SUMS") != ph.G2
        or digest(mobility / "SHA256SUMS") != M2
    ):
        raise ValueError("Expected G2 and M2 manifests")
    for folder, files in (
        (reference, ("reference.json",)),
        (population, ("population.json", "people.sqlite")),
        (mobility, ("edition.json", "mobility.gpkg")),
    ):
        hashes = set((folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
        for file in files:
            if f"{digest(folder / file)}  {file}" not in hashes:
                raise ValueError(f"Different or missing {file}")
    check_identity(read(population / "population.json"))
    metadata = read(mobility / "edition.json")
    if (
        metadata["edition"] != "2026.8-M2"
        or metadata["parent"] != "2026.8-G2"
        or metadata["manifest_sha256"] != ph.G2
    ):
        raise ValueError("M2 parent mismatch")


def targets(sites):
    destinations = defaultdict(lambda: defaultdict(list))
    seen = set()
    for s in sites:
        if s["cash_out"] != "1":
            continue
        key, door = s["site_id"], s["door_id"]
        if not door or key in seen:
            raise ValueError(f"Duplicate site or missing door at {key}")
        seen.add(key)
        groups = destinations[s["place_id"]]
        groups["cash"].append((key, door))
        if s["service"] == "moneyAgents":
            groups["wallet"].append((key, door))
            if s["outdoor"] == "stronger":
                groups["signal_loss"].append((key, door))
    return destinations


def route(db, people, destinations):
    rows = []
    # Match P1's occupied residential entrances, including mixed-use shops.
    occupied = {
        r[0]: r[1:]
        for r in people.execute(
            "SELECT door_id,place_id,building_id,residents,households FROM doors"
        )
    }
    for door, place, building, residents, households in db.execute(
        "SELECT id,place_id,building_id,residents,households FROM doors WHERE residents>0"
    ):
        if occupied.pop(door, None) != (place, building, residents, households):
            raise ValueError(f"M2/P1 residential mismatch at {door}")
    if occupied:
        raise ValueError("P1 doors absent in M2")
    for place, groups in sorted(destinations.items()):
        homes = []
        doors = {}
        for door, node, residents in db.execute(
            "SELECT id,node,residents FROM doors WHERE place_id=?", (place,)
        ):
            doors[door] = node
            if residents:
                homes.append(door)
        if any(door not in doors for _, door in groups["cash"]):
            raise ValueError(f"Missing M2 site door in {place}")
        links = db.execute(
            "SELECT from_node,to_node,length_m,source_id FROM links "
            "WHERE place_id=? AND phase IN (0,1)",
            (place,),
        )
        graph, ends = network(doors, links)
        for group, sites in groups.items():
            for door, site, length in matches(graph, ends, homes, sites):
                rows.append((group, door, site, length))
        del graph, ends
    return sorted(rows)


def build(reference: Path, population: Path, out: Path):
    mobility = reference.parent / "mobility-national"
    folder = out / "local"
    if folder.exists() or any(
        root.resolve() in folder.resolve().parents
        for root in (reference, population, mobility)
    ):
        raise FileExistsError("Use a fresh local folder outside M2, P1 and G2")
    verify(reference, population, mobility)
    groups = targets(ph.read_csv(out / "sites.csv"))
    with (
        closing(ph.open_db(mobility / "mobility.gpkg")) as db,
        closing(ph.open_db(population / "people.sqlite")) as people,
    ):
        rows = route(db, people, groups)
    folder.mkdir()
    with (
        (folder / "nearest.csv.gz").open("xb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream,
        TextIOWrapper(stream, encoding="utf-8", newline="") as text,
    ):
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow(("service", "door_id", "site_id", "metres"))
        writer.writerows(rows)
    result = dict(
        edition="2026.8-I1",
        reference_manifest_sha256=ph.G2,
        population_manifest_sha256=digest(population / "SHA256SUMS"),
        mobility_manifest_sha256=M2,
        sites_sha256=digest(out / "sites.csv"),
        matches=Counter(r[0] for r in rows),
        same_door=Counter(r[0] for r in rows if r[3] == 0),
        destinations=Counter(
            k for place in groups.values() for k, v in place.items() for _ in v
        ),
        places=Counter(k for place in groups.values() for k in place),
        speeds_kmh={"dry": 3, "rainy": 2},
        interpretation="Same-settlement M2 baseline distances. Private legs only at either endpoint. No accessibility or operating-status test.",
    )
    ph.write_json(folder / "summary.json", result)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    result = build(ph.ROOT / "data/reference", ph.ROOT / "data/population", args.out)
    print(result["matches"])
