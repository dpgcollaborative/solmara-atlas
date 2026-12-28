"""Verify the offline exercise against the pinned G2 and C3 records."""

import csv
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import emergency_geography as model  # noqa: E402


class EmergencyGeography(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = model.geography()

    def test_require_the_original_manifest_even_if_the_pointer_changes(self):
        self.assertEqual(self.data["edition"], "2026.8-G2")
        self.assertEqual(
            self.data["manifest_sha256"],
            "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b",
        )
        with patch.object(model, "MANIFEST_SHA256", "0" * 64):
            with self.assertRaisesRegex(ValueError, "manifest"):
                model.geography()

    def test_six_public_stops_same_inspection_policy(self):
        places = self.data["places"]
        self.assertEqual(
            [
                (
                    p["id"],
                    p["name"],
                    p["households"],
                    p["residents"],
                    p["rain_mm"],
                    round(p["base_minutes"], 2),
                    p["mobile"],
                )
                for p in places
            ],
            [
                ("ST-0012", "Eastmere", 20308, 79200, 116.64, 162.09, "reliable-4g"),
                ("LC-040101-02", "Merel", 610, 2380, 154.85, 203.10, "reliable-4g"),
                ("LC-040101-03", "Valindi", 253, 987, 109.80, 343.45, "patchy-4g"),
                ("ST-0909", "Olvessa", 848, 3476, 143.39, 175.31, "reliable-4g"),
                ("LC-040105-02", "Galora", 678, 2780, 136.90, 181.47, "reliable-4g"),
                ("LC-040105-03", "Fioreta", 31, 127, 165.34, 255.76, "none"),
            ],
        )
        self.assertEqual({p["hospital_id"] for p in places}, {"HF-003"})
        self.assertEqual(places[0]["storm_minutes"], places[0]["base_minutes"])
        self.assertTrue(all(p["storm_minutes"] is None for p in places[1:]))
        self.assertEqual(sum(p["residents"] for p in places[1:]), 9750)

    def test_service_sites_match_independent_climate_inventory(self):
        services = self.data["services"]
        self.assertEqual(
            [s["id"] for s in services],
            ["EM-001", "HF-005", "BK-003", "PS-010", "ID-005", "SC-008", "HF-003"],
        )
        with (ROOT / "data/reference/climate/service_sites.csv").open() as stream:
            sites = {s["service_id"]: s for s in csv.DictReader(stream)}
        for service in services:
            site = sites[service["id"]]
            self.assertEqual(service["name"], site["name"])
            self.assertEqual(service["place_id"], site["place_id"])
            self.assertEqual(service["lon"], float(site["longitude"]))
            self.assertEqual(service["lat"], float(site["latitude"]))
        self.assertEqual(services[1]["kind"], "health-centre")
        self.assertEqual(services[-1]["kind"], "district-hospital")
        self.assertEqual(services[-1]["place_id"], "ST-0013")

    def test_local_feature_collection_preserves_the_original_vertices(self):
        layer = self.data["map"]
        self.assertEqual(layer["type"], "FeatureCollection")
        self.assertEqual(self.data, json.loads(json.dumps(self.data, allow_nan=False)))
        features = {f["properties"]["id"]: f for f in layer["features"]}
        self.assertEqual(len(features), len(layer["features"]))
        for code, count, first in (
            ("XS-040101", 48, [80.0208039, -9.9869172]),
            ("XS-040105", 29, [79.9749487, -10.0526676]),
        ):
            f = features[code]
            self.assertEqual(f["geometry"]["type"], "MultiPolygon")
            ring = f["geometry"]["coordinates"][0][0]
            self.assertEqual(len(ring), count)
            self.assertEqual(ring[0], first)
            self.assertEqual(ring[-1], first)
        roads = [f for f in features.values() if f["properties"]["kind"] == "road"]
        self.assertTrue(30 < len(roads) < 100)
        self.assertTrue(all(f["geometry"]["type"] == "LineString" for f in roads))
        self.assertIn("Island Road", {f["properties"]["name"] for f in roads})
        self.assertIn("trail", {f["properties"]["class"] for f in roads})
        for p in self.data["places"]:
            self.assertEqual(
                features[p["commune_code"]]["properties"]["name"], p["commune_name"]
            )
            self.assertTrue(
                any(
                    [p["lon"], p["lat"]] in f["geometry"]["coordinates"] for f in roads
                ),
                p["name"],
            )

    def test_polygon_holes_survive_conversion(self):
        outer = [[0, 0], [4, 0], [0, 4], [0, 0]]
        hole = [[1, 1], [1, 2], [2, 1], [1, 1]]
        blob = b"GP\x00\x01" + struct.pack("<iBII", 4326, 1, 3, 2)
        for ring in [outer, hole]:
            blob += struct.pack("<I", len(ring))
            blob += b"".join(struct.pack("<dd", *p) for p in ring)
        self.assertEqual(model.geometry(blob)["coordinates"], [outer, hole])


if __name__ == "__main__":
    unittest.main()
