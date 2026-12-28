"""Check the movable package, all scenario joins and the embedded map."""

import csv
import json
import re
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseline_options as options  # noqa: E402

STAGE = (
    Path(sys.argv.pop(1)).resolve()
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
    else ROOT / "data/baseline-options"
)


class Options(unittest.TestCase):
    def test_parent_contract(self):
        meta = json.loads((STAGE / "options.json").read_text())
        self.assertEqual(
            meta["parents"]["national"],
            json.loads((STAGE / "drainage/summary.json").read_text())["parents"][
                "national"
            ],
        )
        self.assertEqual(
            meta["parents"]["reconciled"],
            json.loads((ROOT / "data/services.json").read_text())["manifest_sha256"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "atlas.json").write_text((ROOT / "data/atlas.json").read_text())
            wrong = json.loads((ROOT / "data/services.json").read_text())
            wrong["current"] = "2026.8-P1"
            (d / "services.json").write_text(json.dumps(wrong))
            with self.assertRaisesRegex(ValueError, "services selection"):
                options.parents(d)

    def test_isolated_stages_and_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "readme.txt").write_text("leave intact")
            with self.assertRaisesRegex(ValueError, "fresh"):
                options.build(ROOT / "data", d)
            self.assertEqual((d / "readme.txt").read_text(), "leave intact")

    def test_relocated_integrity(self):
        self.assertGreater(options.verify(STAGE), 35)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "SHA256SUMS").write_bytes((STAGE / "SHA256SUMS").read_bytes())
            with self.assertRaisesRegex(ValueError, "[Mm]issing|[Mm]odified"):
                options.verify(d)

    def test_embedded(self):
        page = (STAGE / "index.html").read_text()
        payload = json.loads(page.split('id="archive">')[1].split("</script>")[0])
        self.assertEqual(len(payload["places"]), 415)
        self.assertEqual(sum(p["n"] for p in payload["places"]), 1318200)
        self.assertEqual(len(payload["storms"]), 96)
        for r in payload["storms"]:
            self.assertEqual(
                r["isolated"], sum(payload["places"][i]["n"] for i in r["off"])
            )
            self.assertEqual(len(r["x"]), r["crossings"])
        self.assertEqual(len(payload["school"]), 1092)
        self.assertEqual(len(payload["walk"]["rows"]), 64)
        self.assertTrue(payload["base"]["relief"])
        self.assertNotIn("__ARCHIVE__", page)
        for file in payload["files"]:
            self.assertTrue((STAGE / file).is_file(), file)

    def test_packaged_methods(self):
        for source, target in [
            ("LICENSE", "LICENSE"),
            ("licenses/Azgaar-MIT.txt", "Azgaar-MIT.txt"),
        ]:
            self.assertEqual(
                (ROOT / source).read_bytes(), (STAGE / target).read_bytes()
            )
        for file in STAGE.glob("*.md"):
            for name in re.findall(r"\]\(([^)#]+)", file.read_text()):
                if name.startswith("https://"):
                    continue
                self.assertTrue((STAGE / name).exists(), (file.name, name))

    def test_route_agreement(self):
        with (STAGE / "routes/journeys.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 195)
        affected = {
            (r["exercise"], r["stage"], r["profile"], r["variant"])
            for r in rows
            if int(r["outbound_conflicts"]) and r["variant"] != "test"
        }
        self.assertEqual(
            affected,
            {
                ("cyclone", s, p, v)
                for s, p in (
                    ("before", "chair"),
                    ("response", "walk"),
                    ("response", "chair"),
                )
                for v in ("base", "alt")
            },
        )
        self.assertEqual(
            [r["visit_fits"] for r in rows if r["variant"] == "test"],
            ["true", "false", "true"],
        )


if __name__ == "__main__":
    unittest.main()
