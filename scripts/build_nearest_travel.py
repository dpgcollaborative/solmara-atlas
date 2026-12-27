"""Refresh the nearest hospital and office trips in the regional travel tables and the web map.

Run with QGIS Python. This is the original settlement-centre comparison,
separate from P2 door journeys. It uses the same fourteen hospitals, twenty-two
public counters and Navaro city proxy as the coordinated geography build.
Use rebuild_geography.py when changing the network or refreshing QGIS exports.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from build_network import context_trips, export_context, open_network, regional
from rebuild_geography import ROOT, install


def main():
    context = Path("data/context")
    asset = Path("assets/atlas-data.js")
    name, payload = (ROOT / asset).read_text(encoding="utf-8").split("=", 1)
    web = json.loads(payload.rstrip().removesuffix(";"))
    db = open_network(ROOT / "data/geography/solmara.gpkg")
    trips = context_trips(*regional(db))
    with TemporaryDirectory() as work:
        stage = Path(work)
        (stage / context).mkdir(parents=True)
        (stage / asset.parent).mkdir()
        export_context(*trips, output=stage / context)
        outputs = [context / "travel-times.csv"]
        # Keep the exported precision, per-segment durations and sailing intervals.
        for kind in ("times", "routes"):
            path = context / f"travel-{kind}.geojson"
            web["travel"][kind] = json.loads((stage / path).read_text(encoding="utf-8"))
            outputs.append(path)
        payload = json.dumps(
            web, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        (stage / asset).write_text(f"{name}= {payload};\n", encoding="utf-8")
        install(stage, [*outputs, asset])


if __name__ == "__main__":
    main()
