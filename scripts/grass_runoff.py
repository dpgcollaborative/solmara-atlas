"""Run inside a fresh GRASS EPSG:32744 project. Python standard library only."""

import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

BASE = Path(__file__).parent


def run(name, *args, **params):
    cmd = [name, "--quiet", *args, *(f"{key}={value}" for key, value in params.items())]
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def ingest(name):
    run("r.in.gdal", input=BASE / (name + ".tif"), output=name)


def export(name, source=None):
    run(
        "r.out.gdal",
        "-c",
        "-m",
        input=source or name,
        output=BASE / (name + ".tif"),
        type="Float64",
        nodata=-9999,
        format="GTiff",
        createopt="COMPRESS=DEFLATE,PREDICTOR=3",
    )


def watershed():
    for key in ["ground", "conditioned", "excess"]:
        ingest(key)
    run("g.region", raster="ground")
    # Let water reach measured exits before encountering a NULL neighbour.
    # This one-cell receiving strip has zero area and zero rainfall weight.
    run("r.neighbors", input="ground", output="expand", method="maximum", size=3)
    for name, expr in [
        ("dem", "if(isnull(ground),if(!isnull(expand),-0.1,null()),ground)"),
        ("inc", "if(isnull(ground),if(!isnull(expand),-0.1,null()),conditioned)"),
        ("weight", "if(isnull(ground),0.0,1.0)"),
        ("rain", "if(isnull(ground),0.0,excess)"),
    ]:
        run("r.mapcalc", expression=name + " = " + expr)
    for name, elevation in [
        ("sfd", "dem"),
        ("mfd", "dem"),
        ("mfd_conditioned", "inc"),
        ("flow_conditioned", "inc"),
    ]:
        kwargs = {"flow": "rain" if name.startswith("flow") else "weight"}
        run(
            "r.watershed",
            "-sa" if name == "sfd" else "-a",
            elevation=elevation,
            convergence=5,
            accumulation=name,
            drainage=name + "_dir",
            **kwargs,
        )
        # Floating point millions keep the GDAL palette builder in range.
        # The host restores physical units before checking each balance.
        tmp = "millions_" + name
        run("r.mapcalc", expression=f"{tmp} = {name}/1000000.0")
        export(name, tmp)
        export(name + "_dir")


def local(site):
    dem = site + "_dem"
    for suffix in ("_dem", "_rough", "_light", "_severe"):
        ingest(site + suffix)
    run("g.region", raster=dem)
    run("r.slope.aspect", "-e", elevation=dem, dx=site + "_dx", dy=site + "_dy")
    interface = ET.fromstring(
        subprocess.check_output(["r.sim.water", "--interface-description"])
    )
    opts = {p.attrib["name"] for p in interface.findall("parameter")}
    settings = {}
    for case, seed in [("light", 137), ("severe", 137), ("replicate", 871)]:
        output = site + "_" + case + "_depth"
        kwargs = {"duration" if "duration" in opts else "niterations": 30}
        seed_name = "random_seed" if "random_seed" in opts else "seed"
        if seed_name not in opts:
            raise RuntimeError("The simulation needs reproducible walker seeds")
        kwargs[seed_name] = seed
        if "nprocs" in opts:
            kwargs["nprocs"] = 1
        kwargs["nwalkers"] = 1500000
        settings[case] = kwargs
        rain = site + ("_light" if case == "light" else "_severe")
        run(
            "r.sim.water",
            elevation=dem,
            dx=site + "_dx",
            dy=site + "_dy",
            rain=rain,
            man=site + "_rough",
            depth=output,
            output_step=30,
            **kwargs,
        )
        export(output)
    (BASE / "pulse_settings.json").write_text(json.dumps(settings))


if __name__ == "__main__":
    version = subprocess.check_output(["g.version", "-g"], text=True)
    (BASE / "grass_version.json").write_text(
        json.dumps(dict(s.split("=", 1) for s in version.splitlines() if "=" in s))
    )
    if "national" in sys.argv:
        watershed()
    for site in ("marindi", "orvan"):
        if site in sys.argv:
            local(site)
