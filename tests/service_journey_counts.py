"""Reconcile direct access and inter-settlement journeys to authored G2 doors."""

import csv
from contextlib import nullcontext
import gzip
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import service_journey_counts as counts  # noqa: E402
import service_journey_regional as regional  # noqa: E402
from service_journey_sites import sites  # noqa: E402


class JourneyCounts(unittest.TestCase):
    def test_resolved_times_include_assistance_and_exact_limits(self):
        actual = counts.direct(
            np.array([0, 1, 0, 2, 3]),
            np.array([1800, 3600, 3601, 1, np.inf]),
            np.array([2, 3, 5, 7, 11]),
        )
        self.assertEqual(list(actual), [7, 3, 7, 11, 2, 5])

    def test_direct_ignores_stop_and_disconnection_wins_over_blocked(self):
        people = np.array([12, 20, 30])
        first_blocked = np.array([12, 5, 8])
        connected = np.array([True, True, False])
        local = [5, 4, 2, 1, 7, 9]
        for last in range(4):
            values = counts.combine(people, first_blocked, connected, last, 0, local)
            self.assertEqual(list(values[0]), [5, 4, 2, 1, 0, 7, 9])
            self.assertEqual(
                list(values[1]),
                [0, 0, 0, 20, 0, 0, 0] if last == 3 else [0, 0, 15, 5, 0, 0, 0],
            )
            self.assertEqual(list(values[2]), [0, 0, 0, 0, 30, 0, 0])

    def test_marindi_direct_agrees_with_both_published_m2_targets(self):
        m2 = ROOT / "data/mobility-national"
        data = counts.m2_data.load(m2, "ST-0516")
        targets = {"MK-001": 0, "HC-001": 1}
        offers = [r for r in sites(ROOT / "data/reference") if r["site_id"] in targets]
        rows = counts._local(m2, "ST-0516", offers, 62800, data["stop"])
        checked = set()
        for site, (profile, weather, phase), direct, _, _ in rows:
            key = f"{targets[site]}/{profile}/{weather}/{phase}"
            self.assertEqual(direct[:4], data["counts"][key])
            checked.add(key)
        self.assertEqual(checked, set(data["counts"]))

    def test_carrowen_harbour_all_profiles_and_both_destinations(self):
        reference = ROOT / "data/reference"
        m2 = ROOT / "data/mobility-national"
        offers = [r for r in sites(reference) if r["place_id"] == "ST-0271"]
        offers.append(dict(source="scenario", site_id="unplaced"))
        out = MagicMock()
        streams = {
            "local.csv": io.StringIO(),
            "places.csv.gz": io.BytesIO(),
            "national.csv": io.StringIO(),
        }

        def opened(name):
            file = MagicMock()
            file.open.return_value = nullcontext(streams[name])
            return file

        out.__truediv__.side_effect = opened
        with patch.object(regional, "paths", wraps=regional.paths) as paths:
            counts.build(m2, regional.build(reference), offers, out)
            self.assertEqual(paths.call_count, 6)
        local = list(csv.DictReader(streams["local.csv"].getvalue().splitlines()))
        national = list(csv.DictReader(streams["national.csv"].getvalue().splitlines()))
        self.assertEqual(len(local), 96)
        self.assertEqual(len(national), 192)
        self.assertEqual({r["site_id"] for r in local}, {"SC-006", "BK-006"})
        self.assertEqual(
            {sum(int(r[c]) for c in counts.STATUSES) for r in local}, {25000}
        )
        fields = [
            *counts.STATUSES,
            "disconnected",
            "local_resolved_30min",
            "local_resolved_60min",
        ]

        def key(r):
            return tuple(
                r[c] for c in ("site_id", "profile", "weather", "mode", "proposal")
            )

        place_bytes = streams["places.csv.gz"].getvalue()
        self.assertEqual(place_bytes[4:8], bytes(4))
        self.assertEqual(place_bytes[3], 0)
        by_place = {}
        for row in csv.DictReader(io.StringIO(gzip.decompress(place_bytes).decode())):
            group = by_place.setdefault(key(row), {})
            self.assertNotIn(row["place_id"], group)
            group[row["place_id"]] = [int(row[c]) for c in fields]
        self.assertEqual(len(by_place), 192)
        for row in national:
            totals = [int(row[c]) for c in fields]
            self.assertEqual(sum(totals[:5]), 1318200)
            self.assertLessEqual(totals[5], totals[6])
            self.assertLessEqual(totals[6], totals[0] + totals[1])
            places = by_place[key(row)]
            self.assertEqual(len(places), 415)
            self.assertEqual(list(np.sum(list(places.values()), axis=0)), totals)
            self.assertEqual(places["ST-0271"][5:], totals[5:])
            island = places["ST-0739"]
            if row["mode"] == "walk" or row["weather"] == "storm":
                self.assertEqual(sum(island[:4]), 0)
                self.assertGreater(island[4], 0)
            else:
                self.assertEqual(island[4], 0)


if __name__ == "__main__":
    unittest.main()
