"""Rebuild one complete G2 delivery offline in a fresh directory outside the checkout."""

import argparse
import os
import shutil
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def workspace(path):
    path = path.resolve()
    if path.exists() or path.is_relative_to(ROOT):
        raise ValueError("Choose a fresh workspace outside the checkout")
    path.mkdir()
    return path


def run(base, *args):
    print("Running", *args, flush=True)
    env = os.environ.copy()
    env.update(TMPDIR=str(base), QT_QPA_PLATFORM="offscreen", GDAL_PAM_ENABLED="NO")
    subprocess.run(
        [sys.executable, "-B", ROOT / args[0], *args[1:]], check=True, cwd=ROOT, env=env
    )


def local_inputs(base):
    local = base / "local"
    run(base, "scripts/reference_register.py", "geometry", local)
    run(base, "scripts/reference_register.py", "labels", local)
    run(base, "scripts/hillside.py", local / "terraces")
    shutil.copytree(ROOT / "data/field/market", local / "market")
    run(base, "scripts/reference_walks.py", local)
    return local


def complete(base, local):
    """Only the national sample depends on the draft. Parent digests run forward from there."""
    out = base / "reference"
    run(base, "scripts/g2_national.py", "build", out, local)
    shutil.copyfile(local / "addresses/labels.json", out / "addresses/labels.json")
    run(base, "scripts/reference_register.py", "seal", out)
    for step in ("view", "climate", "history", "comparison"):
        run(base, f"scripts/reference_{step}.py", out)
    run(base, "world/bake_reference.py", out)
    import g2_views

    g2_views.build(out)
    guide = (
        (ROOT / "REFERENCE.md")
        .read_text()
        .partition("\n## Use the shared selection")[0]
    )
    with (out / "REFERENCE.md").open("x") as stream:
        stream.write(guide.replace("](data/reference/", "]("))
    run(base, "scripts/g2_national.py", "inventory", out)
    run(base, "scripts/reference_release.py", "seal", out)
    run(base, "scripts/g2_national.py", "verify", out)
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("workspace", type=Path)
    base = workspace(cli.parse_args().workspace)
    print(complete(base, local_inputs(base)))
