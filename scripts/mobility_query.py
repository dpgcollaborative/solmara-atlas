"""Query one direction of travel in a sealed Solmara pedestrian pilot."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

import mobility_data as build
from mobility_profiles import BLOCKED, PROFILES, WEATHER, cost
from mobility_route import Network
from pyproj import Transformer

INVERSE = Transformer.from_crs(32744, 4326, always_xy=True)


def read_rules(folder):
    """Use the package assumptions without executing JavaScript."""
    text = (folder / "rules.js").read_text().strip()
    if not text.startswith("const rules=") or not text.endswith(";"):
        raise ValueError("Invalid rules.js")
    return json.loads(text[len("const rules=") : -1])


def _diagnostic(net, active, start, end):
    """One physical trace ignoring passability, solely to locate barriers."""
    graph = csr_matrix(
        (net.fields[0, active], (net.a[active], net.b[active])),
        shape=(net.size, net.size),
    )
    _, parent = dijkstra(graph, directed=False, indices=end, return_predecessors=True)
    trace = [start]
    while trace[-1] != end:
        node = int(parent[trace[-1]])
        if node < 0:
            return []
        trace.append(node)
    return trace


def _links(net, active, trace):
    """Map successive nodes to original GeoPackage edge indices in this phase."""
    pairs = [tuple(sorted(pair)) for pair in zip(trace, trace[1:])]
    needed = set(pairs)
    indices = {}
    for i in np.flatnonzero(active):
        pair = min(net.a[i], net.b[i]), max(net.a[i], net.b[i])
        if pair in needed:
            indices[pair] = int(i)
    return [indices[pair] for pair in pairs]


def route(
    data,
    rules,
    door_id,
    *,
    profile="chair",
    weather="dry",
    target=0,
    proposal=False,
    return_trip=False,
):
    """Return a single directed leg. A blocked leg never contains a path."""
    if not 0 <= target < len(data["targets"]):
        raise ValueError(f"Unknown target index {target} in {data['key']}")
    home = next((r[0] for r in data["doors"] if r[1] == door_id), None)
    if home is None:
        raise ValueError(f"Unknown door {door_id} in {data['key']}")
    goal, label = data["targets"][target]
    net = Network(data)
    (tree,) = net.solve(
        [goal], profile, weather, proposal, back=return_trip, config=rules
    )
    tier = int(tree.status[home])
    blocked = tier == BLOCKED
    nodes = tree.path(home)
    if return_trip:
        nodes.reverse()
    start, end = (goal, home) if return_trip else (home, goal)
    active = (net.phase == 0) | (net.phase == (2 if proposal else 1))
    trace = _diagnostic(net, active, start, end) if blocked else nodes
    edges = _links(net, active, trace)
    length, grade, width, steps, surface, cross, rail, hazard = net.fields[:, edges]
    forward = net.a[edges] == np.asarray(trace[:-1])
    evaluated = cost(
        profile,
        weather,
        length_m=length,
        grade_pct=np.where(forward, grade, -grade),
        width_m=width,
        steps=steps,
        surface=surface,
        crossfall_pct=cross,
        handrail=rail,
        barrier=hazard,
        config=rules,
    )
    issues = []
    for j in np.flatnonzero(evaluated.status >= (BLOCKED if blocked else 1)):
        i = edges[j]
        kind, source = data["edges"][i][2:4]
        issues.append(
            dict(
                edge_index=i,
                link_id=f"{data['key']}/E{i}",
                kind=kind,
                source_id=source or None,
                from_node=trace[j],
                to_node=trace[j + 1],
                status=rules["statuses"][evaluated.status[j]],
                reason=rules["reasons"][evaluated.reason[j]],
            )
        )
    report = dict(
        place_id=data["key"],
        door_id=door_id,
        target=target,
        target_label=label,
        profile=profile,
        weather=weather,
        proposal=proposal,
        direction="target_to_door" if return_trip else "door_to_target",
        from_node=start,
        to_node=end,
        tier=tier,
        status=rules["statuses"][tier],
        seconds=None,
        time_basis=[
            "modelled",
            "assistance assumed",
            "optimistic with unknown access",
            "no route",
        ][tier],
        nodes=nodes,
        edges=[] if blocked else edges,
        issues=issues,
        distance_m=None,
        ascent_m=None,
        descent_m=None,
        steps=None,
        known_steps=None,
    )
    if blocked:
        report["diagnostic"] = (
            "Barriers on one shortest physical trace ignoring access. Other barriers may exist."
            if trace
            else "Disconnected network."
        )
        return report
    if not np.isclose(evaluated.seconds.sum(), tree.seconds[home], rtol=1e-10):
        raise ValueError("Directional route time mismatch")
    dz = np.diff(np.asarray([data["nodes"][n][2] for n in nodes], dtype=float))
    if np.isfinite(dz).all():
        report["ascent_m"] = round(float(np.maximum(dz, 0).sum()), 5)
        report["descent_m"] = round(float(np.maximum(-dz, 0).sum()), 5)
    else:
        report["height_note"] = (
            "Some elevations are unknown. Those links use horizontal distance."
        )
    report["seconds"] = round(float(tree.seconds[home]), 5)
    report["distance_m"] = round(float(length.sum()), 5)
    report["known_steps"] = int(steps[steps > 0].sum())
    if np.all(steps >= 0):
        report["steps"] = report["known_steps"]
    return report


def feature(data, report):
    """GeoJSON in longitude, latitude order. Keep elevations in the report."""
    coords = [
        list(INVERSE.transform(*data["nodes"][n][:2], errcheck=True))
        for n in report["nodes"]
    ]
    geometry = None
    if len(coords) == 1:
        geometry = dict(type="Point", coordinates=coords[0])
    elif coords:
        geometry = dict(type="LineString", coordinates=coords)
    return dict(type="Feature", properties=report, geometry=geometry)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("place_id", choices=build.PILOTS)
    cli.add_argument("door_id")
    cli.add_argument("--profile", choices=PROFILES, default="chair")
    cli.add_argument("--weather", choices=WEATHER, default="dry")
    cli.add_argument(
        "--target", type=int, default=0, help="Local target index, starting at 0"
    )
    cli.add_argument(
        "--proposal", action="store_true", help="Apply the pilot improvement"
    )
    cli.add_argument(
        "--return-trip",
        action="store_true",
        help="Travel from the target to the door only",
    )
    cli.add_argument(
        "--geojson", action="store_true", help="Write an EPSG:4326 GeoJSON feature"
    )
    args = cli.parse_args(argv)
    folder = args.folder.resolve()
    try:
        if not (folder / "SHA256SUMS").is_file():
            raise ValueError("Missing SHA256SUMS. Supply a sealed pilot folder.")
        build.verify(folder)
        data = build.load(folder, args.place_id)
        result = route(
            data,
            read_rules(folder),
            args.door_id,
            profile=args.profile,
            weather=args.weather,
            target=args.target,
            proposal=args.proposal,
            return_trip=args.return_trip,
        )
        if args.geojson:
            result = feature(data, result)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
