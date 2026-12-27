"""Screen outdoor LTE downlinks from the national register. See RADIO.md."""

import argparse
from collections import Counter
from contextlib import nullcontext
import csv
import hashlib
import json
import math
from pathlib import Path
import platform
import sqlite3
import struct
from zipfile import ZipFile

import numpy as np
import PIL
from PIL import Image
import Py1812
from Py1812 import P1812
import scipy
from scipy.ndimage import distance_transform_edt, map_coordinates

NATIONAL = Path(__file__).resolve().parents[1] / "data/national"
FILES = ("national.gpkg", "elevation_100m.tif", "water_100m.tif", "landcover.tif")
FREQUENCY = 942.5
HIGH_BAND = 1842.5
POWER, GAIN, FEEDER, SUBCARRIERS = 46, 15, 3, 600
REFERENCE_EIRP = POWER + GAIN - FEEDER - 10 * math.log10(SUBCARRIERS)
HANDSET_GAIN, BODY_LOSS = -3, 4
RX_BUDGET = REFERENCE_EIRP + HANDSET_GAIN - BODY_LOSS
MIN_KM, RADIUS_KM = 0.25, 16
POWER_REDUCTION = 6
LOWER, UPPER = -115, -105
RX_HEIGHT = 1.5
LIFT = 10
SCENARIOS = (
    "baseline",
    "radius_16km",
    "high_band",
    "bare",
    "low_power",
    "raised",
    "all_sites",
)
# Table 2, in Atlas order. Extra fine-grid land outside the coarser shore is open.
CLUTTER = np.array([0, 0, 10, 0, 0, 15, 0], dtype=float)
MAPS = {
    "N050": "bee2e16be6282a38fe968aaaa51085196e7d9c92fcd310cbf13babb6e837cc69",
    "DN50": "78afa815241627c2d6c1ce363e8a79fcd239e3a67985ac6b006fdf8001aec855",
}


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1048576), b""):
            sha.update(chunk)
    return sha.hexdigest()


def reference_error(rows, loss):
    """SG3 writes basic transmission loss to ten significant figures."""
    expected = next(float(row[3]) for row in rows if row and row[0] == "Lb (dB)")
    error = abs(expected - loss)
    if not error <= 1e-7:
        raise ValueError(f"ITU reference loss differs by {error} dB")
    return error


def validate(reference=None):
    """Reproduce the upstream field-strength comparisons before any local run."""
    source = Path(P1812.__file__).resolve()
    if (
        digest(source)
        != "de5de35d2cda26677e654f92ab13183f9f9f40b06bb57a2fa46070efeea4ec2e"
    ):
        raise ValueError("Use the pinned Py1812 source described in RADIO.md")
    for key, expected in MAPS.items():
        values = P1812.DigitalMaps[key].astype("<f8").tobytes()
        if hashlib.sha256(values).hexdigest() != expected:
            raise ValueError(f"Unexpected ITU grid: {key}")
    profiles = sorted((source.parents[2] / "tests/validation_profiles").glob("*.csv"))
    errors, loss_errors = [], []
    for file in profiles:
        case = P1812.read_sg3_measurements2(str(file), "Fryderyk_csv")
        for i in range(case.Ndata):
            loss, field = P1812.bt_loss(
                case.frequency[i] / 1000,
                case.TimePercent[i],
                case.x,
                case.h_gamsl,
                case.h_ground_cover,
                case.radio_met_code,
                case.hTx[i],
                case.hRx[i],
                case.polHVC[i],
                case.TxLAT,
                case.RxLAT,
                case.TxLON,
                case.RxLON,
                DN=case.DN,
                N0=case.N0,
                Ptx=10 ** (case.ERPMaxTotal[i] / 10) / 1000,
            )
            errors.append(abs(field - case.MeasuredFieldStrength[i]))
            if reference is not None:
                filename = f"validation_results/{file.stem}_{i + 1}.csv"
                rows = csv.reader(reference.read(filename).decode().splitlines())
                loss_errors.append(reference_error(rows, loss))
    if len(profiles) != 19 or len(errors) != 63 or not np.all(np.array(errors) <= 1e-8):
        raise ValueError(
            f"Py1812 reference validation failed: {len(errors)} cases, maximum error {max(errors, default=None)}"
        )
    result = dict(profiles=len(profiles), cases=len(errors), max_error_db=max(errors))
    if loss_errors:
        result.update(
            itu_cases=len(loss_errors), itu_max_loss_error_db=max(loss_errors)
        )
    return result


def arc(tx, rx, step_m=100):
    """Uniform spherical interpolation on the 6,371 km sphere used by Py1812."""
    lon, lat = np.radians([tx, rx]).T
    a, b = np.column_stack(
        (np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat))
    )
    angle = 2 * math.asin(np.linalg.norm(a - b) / 2)
    km = angle * 6371
    t = np.linspace(0, 1, max(5, math.ceil(km / (step_m / 1000)) + 1))
    x, y, z = np.outer(a, np.sin((1 - t) * angle)) + np.outer(b, np.sin(t * angle))
    return (
        km * t,
        np.degrees(np.arctan2(y, x)),
        np.degrees(np.arctan2(z, np.hypot(x, y))),
    )


def coast(d, zones):
    """Zone changes halfway between points, counting from each terminal."""
    sea = np.flatnonzero(zones == 1)
    if not len(sea):
        return 500, 500  # unused by P.1812 for land-only profiles
    i, j = sea[0], sea[-1]
    return (d[i - 1] + d[i]) / 2, d[-1] - (d[j] + d[j + 1]) / 2


class Terrain:
    def __init__(self):
        with Image.open(NATIONAL / "elevation_100m.tif") as image:
            dem = np.asarray(image, dtype=float)
            self.dx, self.dy, _ = image.tag_v2[33550]
            self.left, self.top = image.tag_v2[33922][3:5]
        with Image.open(NATIONAL / "water_100m.tif") as image:
            self.water = np.asarray(image)
        with Image.open(NATIONAL / "landcover.tif") as image:
            cover = np.asarray(image)
        self.clutter = CLUTTER[np.where(cover == -9999, 0, cover)]
        if (
            dem.shape != (1441, 1441)
            or cover.shape != (361, 361)
            or not np.array_equal(dem == -9999, self.water == -9999)
        ):
            raise ValueError("Unexpected national grids or inconsistent coast")
        self.height = np.maximum(dem, 0)
        self.max_coast_km = distance_transform_edt(dem != -9999).max() / 10
        if self.max_coast_km >= 50:
            raise ValueError("Apply the 50 km inland cutoff for this geography")

    def sample(self, lon, lat):
        # All three grids are pixel areas. Coarse centre i coincides with fine 4i.
        rc = np.array([(self.top - lat) / self.dy, (lon - self.left) / self.dx]) - 0.5
        water = map_coordinates(self.water, rc, order=0, cval=-9999)
        sea = water == -9999
        if sea[0] or sea[-1]:
            raise ValueError("A terminal lies outside the national land grid")
        h = map_coordinates(self.height, rc, order=1)
        h[sea] = 0
        zone = np.where(sea, 1, np.where(h <= 100, 3, 4))
        clutter = map_coordinates(self.clutter, rc / 4, order=0)
        clutter[sea | (water == 2)] = 0
        clutter[[0, -1]] = 0
        return h, clutter, zone


def read_register():
    def record(row):
        data = dict(row)
        geom = data.pop("geom")
        # National GeoPackage POINT, little endian, EPSG:4326, no envelope.
        if geom[:13] != bytes.fromhex("47500001e61000000101000000"):
            raise ValueError("Unexpected national point encoding")
        data["lon"], data["lat"] = struct.unpack("<dd", geom[13:])
        return data

    db = sqlite3.connect((NATIONAL / "national.gpkg").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        places = [
            record(r)
            for r in db.execute("""
            SELECT p.place_id,p.name,p.geom,a.mobile,a.visible_masts,a.review
            FROM places p JOIN availability a ON p.place_id=a.id ORDER BY p.place_id""")
        ]
        stations = [
            record(r)
            for r in db.execute("""
            SELECT m.site_id,m.name,m.geom,m.kind,m.height_m,m.ground_m,
                   m.frequency_mhz,m.service,t.operator,t.shared,t.backhaul,t.power
            FROM masts m JOIN tower_supply t ON t.id=m.site_id ORDER BY m.site_id""")
        ]
    finally:
        db.close()
    if (len(places), len(stations)) != (415, 29) or any(
        t["frequency_mhz"] != 900 for t in stations
    ):
        raise ValueError("Expected the 2026.6 register and nominal 900 MHz masts")
    return places, stations


def path(terrain, station, place, step_m):
    tx = station["lon"], station["lat"]
    rx = place["lon"], place["lat"]
    d, lon, lat = arc(tx, rx, step_m)
    base = dict(
        place_id=place["place_id"],
        site_id=station["site_id"],
        service=station["service"],
        distance_km=d[-1],
    )
    if d[-1] < MIN_KM:
        return dict(
            base,
            samples=0,
            inland_samples=0,
            coastal_samples=0,
            sea_samples=0,
            tx_coast_km=None,
            rx_coast_km=None,
            loss_db=None,
            high_band_db=None,
            bare_db=None,
            raised_db=None,
        )
    h, clutter, zone = terrain.sample(lon, lat)
    dct, dcr = coast(d, zone)

    def loss(mhz=FREQUENCY, obstacles=clutter, lift=0):
        value, _ = P1812.bt_loss(
            mhz / 1000,
            50,
            d,
            h,
            obstacles,
            zone,
            station["height_m"] + lift,
            RX_HEIGHT,
            2,
            tx[1],
            rx[1],
            tx[0],
            rx[0],
            dct=dct,
            dcr=dcr,
        )
        if not math.isfinite(value):
            raise ValueError(f"Invalid transmission loss for {base}")
        return float(value)

    if step_m == 50:
        # Isolate sampling effects at the baseline frequency and mast height.
        return dict(base, loss_db=loss())

    return dict(
        base,
        samples=len(d),
        inland_samples=int(np.count_nonzero(zone == 4)),
        coastal_samples=int(np.count_nonzero(zone == 3)),
        sea_samples=int(np.count_nonzero(zone == 1)),
        tx_coast_km=None if dct == 500 else dct,
        rx_coast_km=None if dcr == 500 else dcr,
        loss_db=loss(),
        high_band_db=loss(HIGH_BAND),
        bare_db=loss(obstacles=np.zeros_like(h)),
        raised_db=loss(lift=LIFT),
    )


def screen(rsrp):
    if rsrp is None:
        return "unmodelled"
    if not math.isfinite(rsrp):
        raise ValueError("Invalid signal level")
    return "stronger" if rsrp >= UPPER else "marginal" if rsrp >= LOWER else "below"


def strongest(place, paths, scenario):
    if scenario != "all_sites":
        paths = [r for r in paths if r["service"] != "voice-only"]
    eligible = [r for r in paths if r["loss_db"] is not None]
    too_close = len(paths) - len(eligible)
    if scenario == "radius_16km":
        eligible = [r for r in eligible if r["distance_km"] <= RADIUS_KM]
    key = {"high_band": "high_band_db", "bare": "bare_db", "raised": "raised_db"}.get(
        scenario, "loss_db"
    )
    best = min(eligible, key=lambda x: x[key], default={})
    loss = best.get(key)
    budget = RX_BUDGET
    if scenario == "low_power":
        budget -= POWER_REDUCTION
    rsrp = None if loss is None else budget - loss
    return dict(
        place,
        scenario=scenario,
        site_id=best.get("site_id"),
        distance_km=best.get("distance_km"),
        loss_db=loss,
        rsrp_dbm=rsrp,
        screen=screen(rsrp),
        paths=len(eligible),
        too_close=too_close,
    )


def sampling(baseline, finer):
    changed = baseline["screen"] != finer["screen"]
    return dict(
        place_id=baseline["place_id"],
        site_100m=baseline["site_id"],
        rsrp_100m_dbm=baseline["rsrp_dbm"],
        screen_100m=baseline["screen"],
        site_50m=finer["site_id"],
        rsrp_50m_dbm=finer["rsrp_dbm"],
        screen_50m=finer["screen"],
        changed=int(changed),
        assessment="uncertain"
        if changed or baseline["too_close"]
        else baseline["screen"],
    )


def retrofit(area, candidate, baseline_short):
    """Test one extra LTE carrier without removing the current best link."""
    short = bool(baseline_short or candidate["loss_db"] is None)
    row = dict(place_id=area["place_id"], site_id=candidate["site_id"])
    for step, col in (("100m", "loss_db"), ("50m", "loss_50m_db")):
        before = area[f"rsrp_{step}_dbm"]
        row[f"old_{step}_dbm"] = before
        row[f"new_{step}_dbm"] = (
            None if short else max(before, RX_BUDGET - candidate[col])
        )
    for step in ("100m", "50m"):
        row[f"crossed_{step}"] = (
            None
            if short
            else int(row[f"old_{step}_dbm"] < LOWER <= row[f"new_{step}_dbm"])
        )
    row["both"] = None if short else int(row["crossed_100m"] and row["crossed_50m"])
    row["too_close"] = int(short)
    return row


def write_csv(file, rows):
    with file.open("x", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()}
            )


def build(out, reference=None):
    with ZipFile(reference) if reference else nullcontext() as archive:
        validation = validate(archive)
    if reference:
        validation["itu_archive_sha256"] = digest(reference)
    terrain = Terrain()
    places, stations = read_register()
    links, winners, comparison, upgrades = [], [], [], []
    for place in places:
        paths = [path(terrain, t, place, 100) for t in stations]
        finer = [path(terrain, t, place, 50) for t in stations]
        for original, fine in zip(paths, finer, strict=True):
            original["loss_50m_db"] = fine["loss_db"]
        links.extend(paths)
        runs = {s: strongest(place, paths, s) for s in SCENARIOS}
        winners.extend(runs.values())
        area = sampling(runs["baseline"], strongest(place, finer, "baseline"))
        comparison.append(area)
        upgrades.extend(
            retrofit(area, candidate, runs["baseline"]["too_close"])
            for candidate in paths
            if candidate["service"] == "voice-only"
        )
    audit = dict(
        edition="2026.6",
        model="ITU-R P.1812-8",
        validation=validation,
        software=dict(
            python=platform.python_version(),
            numpy=np.__version__,
            scipy=scipy.__version__,
            pillow=PIL.__version__,
            Py1812=Py1812.__version__,
            source_sha256=digest(Path(P1812.__file__)),
        ),
        maps_sha256_f64le=MAPS,
        inputs_sha256={file: digest(NATIONAL / file) for file in FILES},
        parameters=dict(
            mhz=FREQUENCY,
            high_band_mhz=HIGH_BAND,
            height_lift_m=LIFT,
            receiver_m=RX_HEIGHT,
            carrier_dbm=POWER,
            gain_dbi=GAIN,
            feeder_db=FEEDER,
            handset_gain_dbi=HANDSET_GAIN,
            body_loss_db=BODY_LOSS,
            subcarriers=SUBCARRIERS,
            low_power_reduction_db=POWER_REDUCTION,
            min_path_km=MIN_KM,
            max_step_m=100,
            sensitivity_step_m=50,
            radius_test_km=RADIUS_KM,
            thresholds_dbm=[LOWER, UPPER],
            reference_eirp_dbm=REFERENCE_EIRP,
            clutter_m=CLUTTER.tolist(),
            polarization="vertical",
            time_percent=50,
            locations_percent=50,
            max_coast_km=terrain.max_coast_km,
        ),
        pairs=len(links),
        excluded_short=sum(p["samples"] == 0 for p in links),
        over_sea=sum(p["sea_samples"] > 0 for p in links),
        sampling=Counter(r["assessment"] for r in comparison),
        retrofits_both=Counter(r["site_id"] for r in upgrades if r["both"]),
        screens={
            s: Counter(p["screen"] for p in winners if p["scenario"] == s)
            for s in SCENARIOS
        },
    )
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in [
        ("stations", stations),
        ("paths", links),
        ("places", winners),
        ("sampling", comparison),
        ("retrofit", upgrades),
    ]:
        write_csv(out / f"{name}.csv", rows)
    (out / "audit.json").write_text(
        json.dumps(audit, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(audit["screens"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="New directory for the study files"
    )
    parser.add_argument(
        "--reference",
        type=Path,
        help="Check transmission loss against the ITU P_1812_8.zip archive too",
    )
    args = parser.parse_args()
    if args.directory.exists():
        parser.error("Output directory already exists")
    build(args.directory, args.reference)
