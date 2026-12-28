"""Check story boundaries, decision paths and the portable workshop."""

import json
import re
import sys
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.journeys_build import build, render, validate, write_page  # noqa: E402


def paths(steps, key="start"):
    if not steps[key]["next"]:
        yield [key]
    for child in steps[key]["next"]:
        for rest in paths(steps, child):
            yield [key, *rest]


class Journeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build(ROOT)
        cls.cases = cls.data["cases"]

    def test_recorded_events_and_exercises_are_distinct(self):
        self.assertEqual(list(self.cases), ["nela", "halvi", "orra"])
        references = []
        for case in self.cases.values():
            dates = []
            for moment in case["history"]:
                references.extend(moment["ids"])
                dates.append(moment["date"])
                for key in moment["ids"]:
                    self.assertEqual(moment["date"], self.data["events"][key]["date"])
            self.assertEqual(dates, sorted(dates))
            self.assertLess(dates[-1], case["date"])
            self.assertIn(case["household"], self.data["homes"])
            self.assertIn("notice", case["steps"]["start"])
        self.assertEqual(Counter(references), Counter(self.data["events"].keys()))
        (birth,) = (m for m in self.cases["nela"]["history"] if "E-012" in m["ids"])
        self.assertEqual(birth["ids"], ["E-012", "E-159"])
        self.assertIn("pending", self.data["events"]["E-014"]["event"])
        self.assertIn("submitted", self.cases["halvi"]["boundary"].lower())
        self.assertIn("P-012", self.cases["orra"]["boundary"])

    def test_every_branch_ends_with_one_receipt_or_no_delivery(self):
        expected = {
            "nela": ("credited", 600, 0),
            "halvi": ("collected", 1600, 0),
            "orra": ("redeemed", 0, 1),
        }
        for key, (terminal, amount, packs) in expected.items():
            steps = self.cases[key]["steps"]
            seen = set()
            for path in paths(steps):
                with self.subTest(key=key, path=path):
                    seen.update(path)
                    self.assertEqual(len(path), len(set(path)))
                    for node in path:
                        step = steps[node]
                        for field in (
                            "title",
                            "office",
                            "evidence",
                            "notice",
                            "reason",
                        ):
                            self.assertTrue(step[field])
                        if step["next"]:
                            self.assertEqual((step["xsl"], step["packs"]), (0, 0))
                    delivered = path[-1] == terminal
                    self.assertEqual(
                        sum(steps[k]["xsl"] for k in path), amount if delivered else 0
                    )
                    self.assertEqual(
                        sum(steps[k]["packs"] for k in path), packs if delivered else 0
                    )
            self.assertEqual(seen, steps.keys())

    def test_refusal_review_and_recovery(self):
        expected = {
            "nela": [
                "start confirm authorize credited",
                "start missing confirm authorize credited",
                "start refuse uphold",
                "start refuse correct authorize credited",
                "start confirm authorize trace credited",
            ],
            "halvi": [
                "start early collected",
                "start late rebook collected",
                "start cancelled rebook collected",
                "start early hold unresolved",
            ],
            "orra": [
                "start verify issued redeemed",
                "start dispute revisit issued redeemed",
                "start dispute decline",
                "start verify issued expired",
            ],
        }
        for key, required in expected.items():
            actual = {" ".join(path) for path in paths(self.cases[key]["steps"])}
            self.assertLessEqual(set(required), actual)
        self.assertNotIn("vaccin", json.dumps(self.cases["nela"]["steps"]).lower())
        self.assertIn("12:39", self.cases["halvi"]["steps"]["early"]["reason"])
        self.assertIn("19:39", self.cases["halvi"]["steps"]["late"]["reason"])
        self.assertIn("FR-02", self.cases["halvi"]["steps"]["cancelled"]["reason"])

    def test_invalid_transitions_cannot_ship(self):
        for key, change in [
            ("start", {"next": {"unknown": "Go"}}),
            ("confirm", {"next": {"start": "Again"}}),
            ("authorize", {"xsl": 600}),
            ("credited", {"xsl": 1200}),
            ("credited", {"notice": ""}),
        ]:
            with self.subTest(key=key, change=change), self.assertRaises(ValueError):
                data = deepcopy(self.data)
                data["cases"]["nela"]["steps"][key].update(change)
                validate(data)

    def test_no_shortcut_to_a_payment_or_redemption(self):
        for key, node, shortcut in [
            ("nela", "start", "credited"),
            ("nela", "missing", "authorize"),
            ("halvi", "cancelled", "collected"),
            ("halvi", "hold", "collected"),
            ("orra", "start", "issued"),
            ("orra", "dispute", "redeemed"),
        ]:
            with self.subTest(case=key, source=node, target=shortcut):
                data = deepcopy(self.data)
                data["cases"][key]["steps"][node]["next"][shortcut] = "Skip a check"
                with self.assertRaisesRegex(ValueError, "prerequisite"):
                    validate(data)

    def test_assumed_payment_and_budget_terms(self):
        child = self.cases["nela"]
        self.assertIn("Marindi Community Bank", child["steps"]["credited"]["office"])
        self.assertIn("BK-001", child["assumption"])
        self.assertIn(
            "all month", self.cases["halvi"]["comparisons"]["ferry_cancelled"]
        )
        self.assertIn("quarter", self.cases["orra"]["comparisons"]["farm_late"])

    def test_portable_file_and_no_write_on_drift(self):
        data = deepcopy(self.data)
        data["events"]["E-012"]["event"] += "</script><img src=x>"
        page = render(ROOT, data)
        self.assertNotIn("</script><img", page)
        self.assertNotIn("<script src", page)
        self.assertNotIn("<link rel=", page)
        with TemporaryDirectory() as folder:
            target = Path(folder) / "index.html"
            write_page(target, page, check=False)
            write_page(target, page, check=True)
            with self.assertRaisesRegex(ValueError, "stale"):
                write_page(target, page + "!", check=True)
            self.assertEqual(target.read_text(), page)

    def test_facilitator_links_open_local_files_and_valid_choices(self):
        guide = (ROOT / "JOURNEYS.md").read_text(encoding="utf-8")
        starts, stops = set(), set()
        for href in re.findall(r"\]\(([^)]+)\)", guide):
            filename, _, fragment = href.partition("#")
            self.assertTrue((ROOT / filename).is_file(), href)
            if filename != "journeys/index.html" or not fragment:
                continue
            key, *choices = fragment.split("/")
            steps = self.cases[key]["steps"]
            current = "start"
            for choice in choices:
                self.assertIn(choice, steps[current]["next"], href)
                current = choice
            if not choices:
                starts.add(key)
            if not steps[current]["next"]:
                stops.add(key)
        self.assertEqual(starts, self.cases.keys())
        self.assertEqual(stops, self.cases.keys())


if __name__ == "__main__":
    unittest.main()
