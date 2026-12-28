"""Stream projected point layers from the offline Solmara Maps climate tiles.

Centres and crossing coordinates are EPSG:32744 metres. Month zero in the
normals layer means the full year, as in maps/explore/climate.mjs.
"""

from base64 import b64decode
from calendar import isleap
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITION = "2026.8-C3"
YEARS = range(1981, 2025)
POLICIES = ("combined", "expanded")


def read_tile(topic):
    wrapper = (ROOT / "maps/climate" / f"{topic}.js").read_text(encoding="utf-8")
    header = f'solmaraTile("climate-{topic}","'
    trailer = '","climate-v1");\n'
    if not wrapper.startswith(header) or not wrapper.endswith(trailer):
        raise ValueError(f"Unexpected Maps climate tile header for {topic}")
    encoded = wrapper[len(header) : -len(trailer)]
    tile = json.loads(gzip.decompress(b64decode(encoded, validate=True)))
    if tile["edition"] != EDITION:
        raise ValueError(f"Unexpected Maps climate edition for {topic}")
    return tile


def annual(temperatures, rain, year=None):
    february = 28.25 if year is None else 28 + isleap(year)
    days = (31, february, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    degrees = sum(t * n for t, n in zip(temperatures, days, strict=True))
    return degrees / sum(days), sum(rain)


def comparison(temp, rain, normal_temp, normal_rain):
    return dict(
        temp_c=temp,
        rain_mm=rain,
        normal_temp_c=normal_temp,
        normal_rain_mm=normal_rain,
        delta_temp_c=temp - normal_temp,
        delta_rain_mm=rain - normal_rain,
    )


def history(record):
    for i, (temp, rain) in enumerate(zip(record["temp"], record["rain"], strict=True)):
        year, month = YEARS[i // 12], i % 12
        yield dict(
            year=year,
            month=month + 1,
            month_start=f"{year}-{month + 1:02d}-01",
            **comparison(
                temp, rain, record["normalTemp"][month], record["normalRain"][month]
            ),
        )


def years(record):
    normal = annual(record["normalTemp"], record["normalRain"])
    for i, year in enumerate(YEARS):
        months = slice(i * 12, i * 12 + 12)
        values = annual(record["temp"][months], record["rain"][months], year)
        yield dict(year=year, **comparison(*values, *normal))


def normals(record):
    temps, rains = record["normalTemp"], record["normalRain"]
    temp, rain = annual(temps, rains)
    yield dict(month=0, temp_c=temp, rain_mm=rain)
    for month, (temp, rain) in enumerate(zip(temps, rains, strict=True), 1):
        yield dict(month=month, temp_c=temp, rain_mm=rain)


def projection(record):
    for case, values in record.items():
        start = 1995 if case == "baseline" else int(case.split("_")[1])
        row = dict(scenario=case, period=f"{start}-{start + 19}")
        # Use the supplied annual median independently of the two seasonal medians.
        for metric in ("temp", "rain", "dry", "wet"):
            field = metric + ("_c" if metric == "temp" else "_mm")
            for suffix in ("", "_p10", "_p90"):
                row[field + suffix] = values[metric + suffix]
            row["delta_" + field] = values[metric] - record["baseline"][metric]
        yield row


def coast(record, levels):
    for i, level in enumerate(levels):
        yield dict(
            level_cm=level,
            residents=record["residents"][i],
            households=record["households"][i],
            services=record["services"][i],
        )


def storm(record, levels):
    for i, increase in enumerate(levels):
        for policy in POLICIES:
            route = record[policy][i]
            yield dict(
                increase_pct=increase,
                policy=policy,
                rain_mm=record["rain"][i],
                runoff_mm=record["runoff"][i],
                delta_rain_mm=record["rain"][i] - record["rain"][0],
                delta_runoff_mm=record["runoff"][i] - record["runoff"][0],
                hospital_id=route["id"],
                minutes=route["minutes"],
                newly_unreachable=int(route["newly"]),
                reachable=int(route["minutes"] is not None),
            )


def point(x, y):
    return {"type": "Point", "coordinates": [x, y]}


def features(centres):
    """Emit each table contiguously, keeping only one decoded tile at a time."""
    for topic, tables in (
        (
            "history",
            (
                ("climate_history", history),
                ("climate_annual", years),
                ("climate_normals", normals),
            ),
        ),
        ("projection", (("climate_projection", projection),)),
        ("coast", (("climate_coast", coast),)),
        ("storm", (("climate_storm", storm),)),
    ):
        tile = read_tile(topic)
        if tile["places"].keys() != centres.keys():
            raise ValueError(f"{topic} climate places do not match settlement centres")
        args = (tile["levels"],) if "levels" in tile else ()
        for table, convert in tables:
            for place, record in tile["places"].items():
                geometry = point(*centres[place])
                for row in convert(record, *args):
                    yield table, dict(place_id=place, edition=EDITION, **row), geometry
        if topic == "storm":
            yield from crossings(tile)
        del tile


def crossings(tile):
    # The two paused ferry services have no point in the crossing inventory.
    for i, increase in enumerate(tile["levels"]):
        for policy in POLICIES:
            paused = set(tile["national"][policy][i]["paused"])
            for site in tile["crossings"]:
                row = dict(
                    crossing_id=site["id"],
                    edition=EDITION,
                    kind=site["kind"],
                    increase_pct=increase,
                    policy=policy,
                    paused=int(site["id"] in paused),
                )
                yield "storm_crossings", row, point(site["x"], site["y"])
