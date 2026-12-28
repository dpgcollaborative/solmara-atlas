"""Write reproducible crossing and seasonal comparisons from the regional graph."""

import argparse
import json
from itertools import pairwise
from pathlib import Path

from osgeo import ogr
from simulate_access import simulate

ROOT = Path(__file__).resolve().parents[1]


def examples(package):
    # The crossing identifier is deliberately pinned. A different first
    # crossing on a future revision is a different intervention.
    for name, closed in (("dry", None), ("detour", "TC-TN--44476558_-7200000")):
        yield (
            "marindi-" + name,
            simulate(package, "ST-0516", "ST-0649", "road", "dry", closed),
        )
    for season in ("dry", "rainy"):
        for name, key, mode in (
            ("orvan", "ST-0904", "foot"),
            ("pyr", "ST-0739", "ferry"),
        ):
            yield name + "-" + season, simulate(package, key, "ST-0271", mode, season)


def export(directory):
    package = directory / "solmara.gpkg"
    ogr.UseExceptions()
    db = ogr.Open(str(package), 0)
    segments = {
        row["edge_id"]: (row["from_node"], row["to_node"], row.geometry().GetPoints())
        for row in db.GetLayerByName("transport_edges")
    }
    features = []
    for key, route in examples(package):
        if route["status"] != "reachable":
            raise ValueError(f"{key} now {route['status']}")
        path = []
        for edge, (a, b) in zip(
            route["edge_ids"], pairwise(route["node_ids"]), strict=True
        ):
            start, end, line = segments[edge]
            if (start, end) == (b, a):
                line = line[::-1]
            elif (start, end) != (a, b):
                raise ValueError(f"{edge} is disconnected on {key}")
            if path and path[-1] != line[0]:
                raise ValueError(f"Gap at {edge} on {key}")
            path.extend(line[1:] if path else line)
        features.append(
            dict(
                type="Feature",
                id=key,
                properties=route,
                geometry=dict(type="LineString", coordinates=path),
            )
        )
        print(key, route["km"], "km,", route["minutes"], "min")
    result = dict(type="FeatureCollection", features=features)
    (directory / "Solmara-scenarios.geojson").write_text(
        json.dumps(result, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, nargs="?", default=ROOT / "data/geography"
    )
    export(parser.parse_args().directory)
