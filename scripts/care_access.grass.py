"""Run inside a fresh GRASS project with AccessMod's r.walk.accessmod installed."""

import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
JOB = json.loads((HERE / "job.json").read_text())


def run(*args, **kwargs):
    return subprocess.run([*args, "--quiet"], check=True, **kwargs)


def load(name):
    run("r.in.gdal", f"input={HERE}/{name}.tif", f"output={name}")


def check_engine():
    """A 100 m ascent to the hospital, then an impassable cell."""
    run("g.region", "s=8900000", "n=8900100", "w=300000", "e=300400", "res=100")
    run("r.mapcalc", "expression=test_dem = if(col() == 1, 0., 10.)")
    run("r.mapcalc", "expression=test_speed = if(col() == 3, null(), 1003000)")
    run(
        "r.walk.accessmod",
        "-st",
        "elevation=test_dem",
        "friction=test_speed",
        "start_coordinates=300150,8900050",
        "output=check_seconds",
    )
    result = run(
        "r.what",
        "map=check_seconds",
        "null_value=NA",
        input="300050 8900050\n300150 8900050\n300350 8900050\n",
        text=True,
        stdout=subprocess.PIPE,
    )
    trip, target, blocked = (line.split("|")[-1] for line in result.stdout.splitlines())
    if (
        not math.isclose(float(trip), 120 * math.exp(0.35), rel_tol=1e-6)
        or float(target) != 0
        or blocked != "NA"
    ):
        raise ValueError(
            f"AccessMod slope, direction, time unit or barrier failed: {result.stdout}"
        )
    return float(trip)


info = {
    "module_sha256": hashlib.sha256(
        Path(shutil.which("r.walk.accessmod")).read_bytes()
    ).hexdigest(),
    "grass": subprocess.check_output(["g.version", "-g"], text=True).splitlines()[0],
    "uphill_check_seconds": check_engine(),
}
(HERE / "runtime.json").write_text(json.dumps(info))
load("terrain")
run("g.region", "raster=terrain")
samples = "".join(f"{x} {y}\n" for x, y in JOB["points"])
for scenario in JOB["scenarios"]:
    load(scenario)
    for i, (x, y) in enumerate(JOB["sites"]):
        print(f"{scenario} / {i + 1} of {len(JOB['sites'])}", flush=True)
        run(
            "r.walk.accessmod",
            "-st",
            "elevation=terrain",
            f"friction={scenario}",
            f"start_coordinates={x},{y}",
            "output=seconds",
            "--overwrite",
        )
        with (HERE / f"{scenario}_{i}.txt").open("w") as out:
            run(
                "r.what",
                "map=seconds",
                "null_value=NA",
                input=samples,
                text=True,
                stdout=out,
            )
