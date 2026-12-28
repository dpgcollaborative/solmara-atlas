"""Pipe the dated Python results into the offline viewer parity check."""

from datetime import date, timedelta
import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history as bundle  # noqa: E402
import infrastructure_history_model as model  # noqa: E402


def examples(rows):
    boundaries = {r[k] for r in rows for k in ("start", "recorded", "end") if r[k]}
    previous = {
        (date.fromisoformat(d) - timedelta(days=1)).isoformat() for d in boundaries
    }
    dates = sorted((boundaries | previous | {bundle.months.REVIEW}) - {"2014-12-31"})

    def keys(result):
        return ",".join(sorted(r["key"] for r in result))

    for on in dates:
        for known in dates:
            yield (
                on,
                known,
                keys(model.visible(rows, on, known)),
                keys(model.ledger(rows, on, known)),
                ",".join(
                    f"{r['key']}={r['end']}/{r['calendar_days']}/{r['limit']}"
                    for r in model.intervals(rows, on, known)
                ),
            )


if __name__ == "__main__":
    changes = bundle.collect(bundle.DATA)["changes"]
    cases = list(examples([model.restore(r) for r in changes]))
    json.dump(dict(changes=changes[::-1], examples=cases), sys.stdout)
