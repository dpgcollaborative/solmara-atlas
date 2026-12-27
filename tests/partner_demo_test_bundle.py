"""Cross-product handoffs, deterministic packaging and offline distribution."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo as bundle  # noqa: E402


class DemoPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = bundle.files()

    def test_pins_manifest_links_and_portability(self):
        manifest = json.loads(self.out["manifest.json"])
        self.assertEqual(
            manifest["inputs"],
            {"G2": bundle.model.G2, "P2": bundle.model.P2, "history": bundle.HISTORY},
        )
        self.assertEqual(manifest["shared_health_sites"], 261)
        self.assertEqual(manifest["as_of"], "2026-01-01")
        visible = {k: v for k, v in self.out.items() if k != "SHA256SUMS"}
        self.assertEqual(
            self.out["SHA256SUMS"].decode().splitlines(),
            [
                f"{hashlib.sha256(visible[name]).hexdigest()}  {name}"
                for name in sorted(visible)
            ],
        )
        for name, body in self.out.items():
            self.assertNotIn(str(ROOT).encode(), body)
            if name.endswith(".md"):
                for link in re.findall(r"\]\(([^)#]+)", body.decode()):
                    if not link.startswith("https://"):
                        self.assertIn(str(Path(name).parent / link), self.out, name)
        self.assertIn("dhis2/tracker-guide.md", self.out)
        self.assertIn("opencrvs/rehearsals.json", self.out)
        self.assertIn("opencrvs/statistics.csv", self.out)
        self.assertIn("opencrvs/check-locations.py", self.out)
        self.assertIn("dhis2/islands-climate.json", self.out)
        self.assertIn("openspp/README.md", self.out)
        self.assertIn("Azgaar-MIT.txt", self.out)

    def test_reject_stale_history_and_unsealed_extra_source(self):
        sha = bundle.model.sha
        for target in (
            "infrastructure-history/SHA256SUMS",
            "reconciled/population/places.csv",
            "reference/climate/monthly.csv",
        ):
            with patch.object(
                bundle.model,
                "sha",
                side_effect=lambda p: (
                    "wrong" if p.as_posix().endswith(target) else sha(p)
                ),
            ):
                with self.assertRaisesRegex(ValueError, "history|places|climate"):
                    bundle.files()

    def test_reject_divergent_facility_delivery_or_intake(self):
        for name, old, new in [
            (
                "opencrvs/crosswalk.csv",
                b"HF-002,Marindi District Hospital,ST-0516,XS-020205",
                b"HF-002,Marindi District Hospital,ST-0516,XS-020206",
            ),
            ("dhis2/tracker-readback.csv", b"2026-03-12", b"2026-03-13"),
            ("opencrvs/rehearsals.json", b"2026-03-17", b"2026-03-16"),
            ("openspp/people.csv", b"P-001,HH-0000001", b"P-001,HH-0000002"),
            ("openspp/timeline.csv", b"2026-03-24", b"2026-03-23"),
        ]:
            with self.subTest(name=name):
                self.assertIn(old, self.out[name])
                damaged = dict(self.out)
                damaged[name] = self.out[name].replace(old, new)
                with self.assertRaisesRegex(ValueError, "disagree"):
                    bundle.reconcile(damaged)

    def test_cli_build_elsewhere_and_detect_drift_without_overwriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Rehearsal kit"

            def invoke(mode, ok, *args):
                r = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(ROOT / "scripts/partner_demo.py"),
                        mode,
                        str(root),
                        *args,
                    ],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(r.returncode == 0, ok, r.stderr)
                if ok:
                    self.assertFalse(r.stderr)
                else:
                    self.assertNotIn("Traceback", r.stderr)
                return r.stderr

            invoke("build", True)
            invoke("check", True)
            self.assertEqual(
                {
                    p.relative_to(root).as_posix(): p.read_bytes()
                    for p in root.rglob("*")
                    if p.is_file()
                },
                self.out,
            )
            addon = Path(tmp) / "spp_demo_solmara"
            data = addon / "data"
            data.mkdir(parents=True)
            for name in (root / "openspp").glob("*.csv"):
                (data / name.name).write_bytes(name.read_bytes())
            invoke("check", True, "--openspp", str(addon))
            (data / "people.csv").write_bytes(b"old edition")
            self.assertIn("people.csv", invoke("check", False, "--openspp", str(addon)))
            self.assertEqual((data / "people.csv").read_bytes(), b"old edition")
            stray = root / "rogue.csv"
            stray.write_bytes(b"untouched")
            self.assertIn("rogue.csv", invoke("check", False))
            self.assertIn("exist", invoke("build", False))
            self.assertEqual(stray.read_bytes(), b"untouched")
            stray.unlink()
            (root / "dhis2/education.json").write_bytes(b"changed")
            self.assertIn("education.json", invoke("check", False))
