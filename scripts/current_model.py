"""Integrate the four field studies without mutating their common parent."""

import argparse
from collections import Counter
import csv
import json
from itertools import combinations
import math
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile

from osgeo import ogr, gdal
import national_catalog as nc
from study_catalog import RELEASE, PRODUCTS, verify
from national_services import layer, CLASSES, groups, summarize
from national_transport import Router

ROOT = nc.ROOT
BASE = ROOT / "data/national"
STUDIES = ROOT / "data/studies"
ogr.UseExceptions()


def restrictions(rows):
    """Test postponement scenarios. No assumption of structural failure."""
    flags = {}
    for r in rows:
        k, s = r["crossing_id"], r["scenario"]
        group = flags.setdefault(k, {})
        if s in group or r["flag"] not in ("all", "upper", "central", "none"):
            raise ValueError(f"Invalid crossing record {k}/{s}")
        group[s] = r["flag"]
    if not flags or any(
        set(g) != {"rainy", "cyclone", "drained"} for g in flags.values()
    ):
        raise ValueError("Incomplete crossing comparison")
    both = {k for k, g in flags.items() if g["cyclone"] == g["drained"] == "all"}
    high = {k for k, g in flags.items() if g["cyclone"] == "all"}
    ferries = {"FR-01", "FR-02"}
    return dict(
        sailings_paused=sorted(ferries),
        inspect=sorted(both),
        combined=sorted(both | ferries),
        expanded=sorted(high | ferries),
    )


def value(s):
    if s == "":
        return None
    if re.fullmatch(r"-?0[0-9]+", s):
        return s
    try:
        x = float(s)
    except ValueError:
        return s
    if not math.isfinite(x):
        raise ValueError(f"Unexpected nonfinite value {s!r}")
    return int(s) if re.fullmatch(r"-?[0-9]+", s) else x


def indexed(rows, *keys):
    result = {}
    for r in rows:
        key = tuple(r[k] for k in keys)
        key = key[0] if len(key) == 1 else key
        if key in result:
            raise ValueError(f"Duplicate row for {key}")
        result[key] = r
    return result


PARTS = "served unmet beyond_hour unreachable unknown".split()


def check_home(r):
    n = [r[k] for k in PARTS]
    if min(n) < 0 or sum(n) != r["residents"] or n[0] + n[1] != r["homes_within_hour"]:
        raise ValueError(f"Inconsistent resident counts for {r['place_id']}")


def csv_rows(path):
    with path.open(newline="", encoding="utf-8") as file:
        return [{k: value(v) for k, v in row.items()} for row in csv.DictReader(file)]


def inventory(package):
    with ogr.Open(str(package)) as db:
        return {
            name: {
                f[nc.KEYS.get(name, "id")]: dict(
                    **f.items(), xy=f.geometry().GetPoint_2D(0)
                )
                for f in db.GetLayerByName(name)
            }
            for name in (
                "places",
                "availability",
                "net_crossings",
                "services",
                "facility_supply",
            )
        }


def journeys(package, tables, closures):
    router = Router(package)
    rows = []
    overview = {}
    for run, closed in closures.items():
        overview[run] = {}
        for cat in sorted(CLASSES):
            targets = [
                k
                for k, s in tables["services"].items()
                if cat in groups(s["kind"]) or (cat == "shelter" and s["shelter"])
            ]
            result = router.targets(
                targets, mode="mixed", season="rainy", closed=closed
            )
            block = []
            for key, place in tables["places"].items():
                minutes, metres, wait, site = result.get(key, (None,) * 4)
                block.append(
                    dict(
                        id=f"{key}/{cat}/{run}",
                        scenario=run,
                        category=cat,
                        place_id=key,
                        service_id=site,
                        residents=place["residents"],
                        minutes=minutes,
                        metres=metres,
                        wait_min=wait,
                        status="reachable" if site else "unreachable",
                    )
                )
            overview[run][cat] = summarize(block)
            rows.extend(block)
    return rows, overview


def inspection_cases(package, tables, sets, closures):
    router = Router(package)
    hospitals = [
        k for k, s in tables["services"].items() if "hospital" in groups(s["kind"])
    ]
    rows = []
    for label, params in sets.items():
        for case in ("combined", "expanded"):
            keys = params[case]
            paused = sorted(keys + ["FR-01", "FR-02"])
            if label == "default" and paused != closures[case]:
                raise ValueError(f"Different inspection set after rounding: {case}")
            trips = router.targets(
                hospitals, mode="mixed", season="rainy", closed=paused
            )
            rows.append(
                dict(
                    id=label + "/" + case,
                    scenario=case,
                    parameter=label,
                    manning_multiplier=params["manning_multiplier"],
                    min_grade=params["min_grade"],
                    crossings=len(keys),
                    paused_json=json.dumps(paused),
                    **summarize(
                        [
                            dict(
                                minutes=trips[k][0] if k in trips else None,
                                residents=p["residents"],
                            )
                            for k, p in tables["places"].items()
                        ]
                    ),
                )
            )
    return rows


def benefits(places, before, after):
    restored = gain = 0
    for k, r in places.items():
        a = before[k][0] if k in before else math.inf
        b = after[k][0] if k in after else math.inf
        if b > a + 1e-6:
            raise ValueError(f"Access became worse after reopening for {k}")
        if not math.isfinite(a) and math.isfinite(b):
            restored += r["residents"]
        if a > 60 >= b:
            gain += r["residents"]
    return restored, gain


def reopen(package, tables, closures):
    router = Router(package)
    hospitals = [
        k for k, s in tables["services"].items() if "hospital" in groups(s["kind"])
    ]

    def result(keys):
        return router.targets(hospitals, mode="mixed", season="rainy", closed=keys)

    rows, changes = [], []
    for run in ("combined", "expanded"):
        closed = set(closures[run])
        before = result(closed)
        for size in (1, 2):
            for assets in combinations(sorted(closed), size):
                after = result(closed - set(assets))
                n, within = benefits(tables["places"], before, after)
                key = run + "/" + "/".join(assets)
                for k in tables["places"]:
                    if before.get(k) == after.get(k):
                        continue
                    minutes, metres, wait, site = after[k]
                    changes.append(
                        dict(
                            id=key + "/" + k,
                            run_id=key,
                            place_id=k,
                            before_id=f"{k}/hospital/{run}",
                            service_id=site,
                            minutes=minutes,
                            metres=metres,
                            wait_min=wait,
                        )
                    )
                rows.append(
                    dict(
                        id=key,
                        scenario=run,
                        asset_a=assets[0],
                        asset_b=assets[1] if size == 2 else None,
                        reconnected=n,
                        new_within_hour=within,
                    )
                )
    return rows, changes


# Each input is a complete scenario table, never an accidental concatenation
# of resident counts over time, mitigation options or different site layouts.
SOURCES = {
    "storm_places": (
        "runoff/places",
        "place_id scenario",
        "24 h event rainfall and excess at a place centre, mm.",
    ),
    "storm_crossings": (
        "runoff/crossings",
        "crossing_id scenario",
        "Screen relative to an assumed bank, not a bridge or deck level. Select one event.",
    ),
    "storm_buffers": (
        "runoff/mouth_sensitivity",
        "river_id radius_m",
        "Alternative mouth buffer radii, metres. Each exit counted at most once per radius.",
    ),
    "storm_estuaries": (
        "runoff/estuaries",
        "river_id",
        "Nearest disjoint outlet groups within 700 m of each primary river mouth, km² and m³.",
    ),
    "radio_stations": (
        "radio/stations",
        "site_id",
        "Modelled radio inputs. A voice-only site is inactive for baseline LTE.",
    ),
    "radio_paths": (
        "radio/paths",
        "place_id site_id",
        "Link diagnostics. Three near-field exclusions have no computed loss.",
    ),
    "radio_levels": (
        "radio/places",
        "place_id scenario",
        "Strongest eligible outdoor downlink at each centre, 100 m spacing. Use radio_sampling for confidence.",
    ),
    "radio_sampling": (
        "radio/sampling",
        "place_id",
        "Paired 100 m and 50 m signal estimates. Both sample the same DEM.",
    ),
    "radio_retrofits": (
        "radio/retrofit",
        "place_id site_id",
        "One added LTE carrier at a time. Both means a crossing of the lower threshold at both spacings.",
    ),
    "water_systems": (
        "water/systems",
        "source_id scenario",
        "EPANET supply areas, storage and demand on the reporting day.",
    ),
    "water_tanks": (
        "water/sites",
        "zone_id",
        "Proposed tank pads or short towers checked against the DEM. Capacity in m³.",
    ),
    "water_pipes": (
        "water/pipes",
        "pipe_id",
        "Pressures along distribution links. Several segments can share a corridor.",
    ),
    "water_elevation": (
        "water/elevation",
        "place_id",
        "Terrain instead of registered outlet elevations. Adjusted pump duty. Fixed-pump failures are diagnostic only.",
    ),
    "water_curves": (
        "water/elevation_curves",
        "zone_id",
        "Source elevation and hypothetical duty changes. Fixed-pump runs can deplete storage.",
    ),
    "water_pressure": (
        "water/places",
        "place_id scenario",
        "Pressure-dependent supply at piped centres, daily volumes and hours below pressure thresholds.",
    ),
    "care_steps": (
        "barriers/steps",
        "step_id",
        "Grid steps across a mapped river. Flagged when the nearest registered crossing is over 200 m away. EPSG:32744.",
    ),
    "care_barriers": (
        "barriers/places",
        "place_id",
        "Named rainy home catchment sensitivity to removing distant grid crossings, in residents. Independent SciPy calculation.",
    ),
    "care_access": (
        "care/places",
        "layout scenario place_id",
        "Hospital journeys at centres plus home-weighted resident equivalents for one hour and assumed capacity.",
    ),
    "care_sites": (
        "care/hospitals",
        "layout scenario site_id",
        "Hospital locations and illustrative annual workload converted to resident equivalents. Filter layout and scenario.",
    ),
    "care_flows": (
        "care/catchments",
        "layout scenario place_id site_id",
        "Nearest and capacity-constrained resident equivalents from homes. Two distinct assignments.",
    ),
}

DERIVED = {
    "water_feeders": "Straight paired supply and gravity return alignments. A channel sample requires review.",
    "operational_access": "Rainy mixed travel to each service category after specified precautions. Null time for no route.",
    "care_capacity": "One-hour allocation with shortest trips first versus feasible maximum. Counts at 55, 60 and 65 minutes and admission rates per thousand.",
    "inspection_sensitivity": "Mixed rainy hospital journeys under two soil screens and four channel parameter choices. Both ferries paused.",
    "restoration_changes": "Hospital routes changed by reopening. Join unchanged origins from operational_access by scenario.",
    "restoration": "Change to rainy mixed hospital access if one or two links reopen, holding other pauses fixed. Cases overlap.",
    "current_places": "One row per place. Cyclone rain, outdoor LTE, adjusted and stressed water, named rainy hospital access and combined inspection case.",
    "service_readiness": "Named site dependencies. Pressure and outdoor radio use place centres. Service availability is not inferred.",
}

LINKS = {
    "storm_places.place_id": "places",
    "storm_crossings.crossing_id": "net_crossings",
    "storm_crossings.reach_id": "water_reaches",
    "storm_estuaries.river_id": "rivers",
    "storm_buffers.river_id": "rivers",
    "radio_stations.site_id": "masts",
    "radio_sampling.site_100m": "masts?",
    "radio_sampling.site_50m": "masts?",
    "radio_sampling.place_id": "places",
    "radio_levels.place_id": "places",
    "radio_levels.site_id": "masts?",
    "radio_retrofits.place_id": "places",
    "radio_retrofits.site_id": "masts",
    "radio_paths.place_id": "places",
    "radio_paths.site_id": "masts",
    "water_systems.source_id": "places",
    "restoration_changes.place_id": "places",
    "restoration_changes.service_id": "services",
    "restoration_changes.run_id": "restoration",
    "restoration_changes.before_id": "operational_access",
    "water_elevation.place_id": "places",
    "water_elevation.source_id": "places",
    "water_elevation.zone_id": "water_tanks",
    "water_curves.zone_id": "water_tanks",
    "water_curves.source_id": "places",
    "water_pressure.source_id": "places",
    "water_pressure.place_id": "places",
    "water_pressure.tank_id": "water_tanks?",
    "water_pipes.link_id": "utility_links",
    "water_pipes.source_id": "places",
    "water_tanks.source_id": "places",
    "water_feeders.id": "water_tanks",
    "water_feeders.source_id": "places",
    "care_steps.crossing_id": "net_crossings",
    "care_barriers.place_id": "places",
    "care_access.place_id": "places",
    "care_access.am_hospital": "care_sites?",
    "care_access.graph_hospital": "care_sites?",
    "care_sites.named_id": "services?",
    "care_sites.candidate_id": "hospital_candidates?",
    "care_flows.place_id": "places",
    "care_flows.hospital_id": "care_sites",
    "care_flows.origin_id": "care_access",
    "operational_access.place_id": "places",
    "operational_access.service_id": "services?",
    "current_places.id": "places",
    "current_places.commune_code": "adm3",
    "current_places.district_code": "adm2",
    "current_places.zone_id": "water_tanks?",
    "current_places.hospital_id": "services?",
    "current_places.stress_id": "services?",
    "service_readiness.id": "services",
    "service_readiness.place_id": "current_places",
}


def rows_from_source(name, studies, tables):
    stem, columns, _ = SOURCES[name]
    rows = csv_rows(studies / (stem + ".csv"))
    for r in rows:
        r["id"] = "/".join(str(r[k]) for k in columns.split())
        if name == "storm_crossings":
            crossing = tables["net_crossings"][r["crossing_id"]]
            if r["reach_id"] != crossing["reach_id"]:
                raise ValueError(f"Different reach for {r['id']}")
            r["xy"] = crossing["xy"]
        if name in ("storm_estuaries", "water_tanks", "radio_stations"):
            r["xy"] = (r["lon"], r["lat"])
        if name == "water_pressure":
            r["tank_id"] = r["zone_id"] if r["scenario"] != "initial" else None
        if name == "care_steps":
            r["xy"] = [(r["x1"], r["y1"]), (r["x2"], r["y2"])]
        if name in ("care_access", "care_flows", "care_sites"):
            prefix = r["layout"] + "/" + r["scenario"] + "/"
            if name == "care_access":
                check_home(r)
                for key, col in (
                    ("am_hospital", "accessmod_site"),
                    ("graph_hospital", "graph_site"),
                ):
                    r[key] = prefix + r[col] if r[col] else None
            if name == "care_sites":
                r.update(
                    xy=(r["longitude"], r["latitude"]),
                    named_id=r["site_id"] if r["status"] == "named" else None,
                    candidate_id=r["site_id"]
                    if r["status"] == "hypothetical"
                    else None,
                )
            if name == "care_flows":
                r.update(
                    hospital_id=prefix + r["site_id"], origin_id=prefix + r["place_id"]
                )
    indexed(rows, "id")
    return rows


def feeders(rows, tables):
    fields = (
        "id",
        "source_id",
        "distance_m",
        "feeder_mm",
        "channel_cells",
        "feeder_min_m",
        "feeder_max_m",
    )
    return [
        dict(
            **{key: r[key] for key in fields},
            xy=[tables["places"][r["source_id"]]["xy"], r["xy"]],
        )
        for r in rows
    ]


def current(tables, model, package):
    def lookup(table, *cols):
        return indexed(model[table], *cols)

    storms = lookup("storm_places", "place_id", "scenario")
    terrain = lookup("water_elevation", "place_id")
    screening = lookup("care_barriers", "place_id")
    pressure = lookup("water_pressure", "place_id", "scenario")
    paired = lookup("radio_sampling", "place_id")
    care = lookup("care_access", "layout", "scenario", "place_id")
    impacts = lookup("operational_access", "scenario", "category", "place_id")
    with ogr.Open(str(package)) as db:
        access = db.GetLayerByName("service_access")
        access.SetAttributeFilter("category='hospital' AND scenario='rainy_mixed'")
        normal = {f["place_id"]: f.items() for f in access}
    places = []
    for key, p in tables["places"].items():
        supply = tables["availability"][key]
        piped = supply["water"] == "piped"
        if piped != ((key, "adjusted") in pressure):
            raise ValueError(f"Water footprint changed for {key}")
        adjusted, peak, loss = [
            pressure[key, s] if piped else {} for s in ("adjusted", "peak", "outage")
        ]
        wet = care["named", "rainy_drive", key]
        dry = care["named", "dry_drive", key]
        expanded = care["max_60", "rainy_drive", key]
        rain = storms[key, "cyclone"]
        stress = impacts["combined", "hospital", key]
        radio = paired[key]
        if screening[key]["reference"] != wet["homes_within_hour"]:
            raise ValueError(f"Different catchment baseline at {key}")
        if (
            wet["residents"] != p["residents"]
            or piped
            and (
                adjusted["residents"] != p["residents"]
                or adjusted["source_id"] != supply["water_source"]
            )
        ):
            raise ValueError(f"Different service population at {key}")
        places.append(
            dict(
                id=key,
                xy=p["xy"],
                name=p["name"],
                residents=p["residents"],
                district_code=p["district_code"],
                commune_code=p["commune_code"],
                district=p["district_name"],
                elevation_m=p["elevation_m"],
                water=supply["water"],
                power=supply["supply"],
                pressure_m=adjusted.get("min_pressure_m"),
                terrain_pressure_m=terrain[key]["revised_min_m"] if piped else None,
                elevation_sensitive=terrain[key]["band_changed"] if piped else None,
                tank_empty_fixed=terrain[key]["fixed_empty"] if piped else None,
                zone_id=adjusted.get("zone_id"),
                peak_m=peak.get("min_pressure_m"),
                outage_m=loss.get("min_pressure_m"),
                peak_low=int(peak["min_pressure_m"] < 15) if piped else None,
                outage_low=int(loss["min_pressure_m"] < 15) if piped else None,
                rain_mm=rain["rain_mm"],
                excess_mm=rain["excess_mm"],
                drained_mm=storms[key, "drained"]["excess_mm"],
                rainy_mm=storms[key, "rainy"]["rain_mm"],
                mobile=p["mobile"],
                assessment=radio["assessment"],
                rsrp_100m_dbm=radio["rsrp_100m_dbm"],
                rsrp_50m_dbm=radio["rsrp_50m_dbm"],
                hospital_min=normal[key]["minutes"],
                hospital_id=normal[key]["service_id"],
                stress_min=stress["minutes"],
                stress_id=stress["service_id"],
                accessmod_min=wet["accessmod_minutes"],
                accessmod_status=wet["accessmod_status"],
                homes_within_hour=wet["homes_within_hour"],
                screened_homes=screening[key]["screened"],
                **{k: wet[k] for k in PARTS},
                dry_served=dry["served"],
                expanded_served=expanded["served"],
                capacity_pct=round(100 * wet["served"] / p["residents"], 4),
            )
        )
    return places


def readiness(tables, places):
    places = indexed(places, "id")
    rows = []
    for key, site in tables["facility_supply"].items():
        r = places[site["place_id"]]
        rows.append(
            dict(
                id=key,
                name=tables["services"][key]["name"],
                **{
                    k: site[k]
                    for k in (
                        "place_id",
                        "xy",
                        "power",
                        "on_grid_loss",
                        "connection",
                        "water",
                    )
                },
                paired_outdoor=r["assessment"],
                outage_low=r["outage_low"] if site["water"] == "piped" else None,
                peak_low=r["peak_low"] if site["water"] == "piped" else None,
            )
        )
    return rows


def check_study_inputs(name, report, base):
    fields = {
        "radio": "inputs_sha256",
        "water": "inputs",
        "care": "input_sha256",
        "runoff": "inputs",
    }
    data = report[fields[name]]
    if "national.gpkg" not in data:
        raise ValueError(f"Missing common source for {name}")
    nc.validate_sources(base, data)
    if name == "runoff":
        nc.validate_sources(base.parent / "country", report["country_inputs"])


def reports():
    studies = {}
    for name in ("runoff", "care", "water", "radio"):
        path = STUDIES / name / ("summary.json" if name == "care" else "audit.json")
        studies[name] = json.loads(path.read_text())
        check_study_inputs(name, studies[name], BASE)
    studies["barriers"] = json.loads((STUDIES / "barriers/audit.json").read_text())
    nc.validate_sources(ROOT, studies["barriers"]["input_sha256"])
    nc.validate_sources(STUDIES / "water", studies["water"]["outputs"])
    return studies


def capacity_checks(audit):
    rows = []
    for layout, runs in audit["results"].items():
        for scenario, r in runs.items():
            n = r["residents_within_minutes"]["accessmod_homes"]
            workloads = r["sensitivity_served_per_1000"]
            rows.append(
                dict(
                    id=layout + "/" + scenario,
                    layout=layout,
                    scenario=scenario,
                    homes_55=n["55"],
                    homes_60=n["60"],
                    homes_65=n["65"],
                    served=r["served"],
                    maximum_served=r["maximum_served"],
                    allocation_gap=r["allocation_gap"],
                    served_85=workloads["85"],
                    served_130=workloads["130"],
                )
            )
    return rows


def scenario_inputs(parent):
    names = [
        "data/national/SHA256SUMS",
        "data/national/catalog.json",
        "data/national/national.gpkg",
    ]
    names.extend(
        "scripts/" + k
        for k in (
            "current_model.py",
            "study_catalog.py",
            "study_view.py",
            "study_view.html",
            "study_project.py",
            "care_access.py",
            "care_barriers.py",
            "care_access.grass.py",
            "radio_paths.py",
            "water_supply.py",
            "grass_runoff.py",
            "storm_runoff.py",
            "surface_balance.py",
            "surface_plates.py",
        )
    )
    for stem, _, _ in SOURCES.values():
        names.append(f"data/studies/{stem}.csv")
    for topic in ("water", "radio", "runoff", "care", "barriers"):
        names.append(
            f"data/studies/{topic}/"
            + ("summary.json" if topic == "care" else "audit.json")
        )
    names.extend(
        f"data/studies/water/{s}.inp"
        for s in (
            "initial",
            "adjusted",
            "peak",
            "outage",
            "elevation",
            "elevation_fixed",
        )
    )
    grids = {"cover": "Event cover codes 1 to 6"}
    for s in ("rainy", "drained", "cyclone"):
        grids[s + "_mm"] = f"{s}, 24 h rainfall (mm)"
        grids[s + "_excess_mm"] = f"{s}, direct runoff (mm)"
    for s in ("sfd", "mfd", "mfd_conditioned"):
        grids[s + "_km2"] = s + " upstream area (km²)"
    grids["flow_conditioned_m3"] = (
        "Projected multiple-flow storm routing diagnostic (m³)"
    )
    for s in ("marindi", "orvan"):
        for t in ("light", "severe", "replicate"):
            grids[s + "_" + t + "_simwe_pct"] = (
                s
                + " "
                + t
                + " relative GRASS SIMWE flow response, percentile within tile"
            )
        for t in ("light", "severe", "refined"):
            grids[s + "_" + t + "_depth"] = (
                s + " " + t + " local 30 min simulated overland depth (m)"
            )
    raster = {}
    for stem, desc in grids.items():
        name = "data/studies/runoff/" + stem + ".tif"
        names.append(name)
        with gdal.Open(str(ROOT / name)) as ds:
            band = ds.GetRasterBand(1)
            raster[name] = dict(
                description=desc,
                crs="EPSG:" + ds.GetSpatialRef().GetAuthorityCode(None),
                size=[ds.RasterXSize, ds.RasterYSize],
                transform=ds.GetGeoTransform(),
                nodata=band.GetNoDataValue(),
                datatype=gdal.GetDataTypeName(band.DataType),
            )
    return {**parent["inputs"], **{n: nc.sha(ROOT / n) for n in names}}, raster


def metadata(package, parent, inputs):
    # The copied register retains the exact custody and revision of old layers.
    layers = nc.describe(package)
    changes = set(layers) - set(parent["layers"])
    if changes != set(SOURCES) | set(DERIVED) or any(
        row["sha256"] != layers[k]["sha256"] for k, row in parent["layers"].items()
    ):
        raise ValueError("Unexpected change to the inherited model")
    with sqlite3.connect(package) as db:
        db.execute(
            "insert into model_releases(id,parent,valid_on,scope) values(?,?,?,?)",
            (
                RELEASE,
                nc.RELEASE,
                nc.DATE,
                "Runoff, water pressure, outdoor signal, hospital capacity and closure scenarios",
            ),
        )
        db.executemany(
            "insert into model_inputs(id,sha256) values(?,?)",
            [(k, inputs[k]) for k in sorted(inputs.keys() - parent["inputs"].keys())],
        )
        db.executemany(
            "insert into model_links(id,target,target_key,optional) values(?,?,?,?)",
            [
                (
                    key,
                    t.rstrip("?"),
                    nc.KEYS.get(t.rstrip("?"), "id"),
                    int(t.endswith("?")),
                )
                for key, t in sorted(LINKS.items())
            ],
        )
        for name in sorted(changes):
            r = layers[name]
            steward = {"water": "SW", "radio": "STEL / LUMA", "care": "MOH"}.get(
                name.split("_")[0], "GEO"
            )
            source = (
                "data/studies/" + SOURCES[name][0] + ".csv"
                if name in SOURCES
                else "scripts/current_model.py"
            )
            db.execute(
                "insert into model_layers(id,key_column,features,description,revision,valid_on,steward,source,source_revision,digest) values(?,?,?,?,?,?,?,?,?,?)",
                (
                    name,
                    "id",
                    r["count"],
                    r["description"],
                    RELEASE,
                    nc.DATE,
                    steward,
                    source,
                    RELEASE,
                    r["sha256"],
                ),
            )
    return layers


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def integrate(folder):
    """Build the GeoPackage once from the sealed parent and the published model runs."""
    from osgeo_utils.samples import validate_gpkg

    nc.verify(BASE)
    parent = json.loads((BASE / "catalog.json").read_text())
    nc.validate_sources(ROOT, parent["inputs"])
    audit = reports()
    inputs, grids = scenario_inputs(parent)
    path = folder / "solmara.gpkg"
    if path.exists():
        raise FileExistsError(path)
    shutil.copyfile(BASE / "national.gpkg", path)
    tables = inventory(path)
    model = {k: rows_from_source(k, STUDIES, tables) for k in SOURCES}
    model["care_capacity"] = capacity_checks(audit["care"])
    model["water_feeders"] = feeders(model["water_tanks"], tables)
    closed = restrictions(model["storm_crossings"])
    model["inspection_sensitivity"] = inspection_cases(
        path, tables, audit["runoff"]["sensitivity"], closed
    )
    model["operational_access"], overview = journeys(path, tables, closed)
    model["restoration"], model["restoration_changes"] = reopen(path, tables, closed)
    places = model["current_places"] = current(tables, model, path)
    model["service_readiness"] = readiness(tables, places)
    with ogr.Open(str(path), 1) as db:
        for name, rows in model.items():
            kind = (
                ogr.wkbLineString
                if name in ("water_feeders", "care_steps")
                else ogr.wkbPoint
                if "xy" in rows[0]
                else ogr.wkbNone
            )
            layer(
                db,
                name,
                SOURCES[name][2] if name in SOURCES else DERIVED[name],
                rows,
                kind,
                epsg=32744 if name == "care_steps" else 4326,
            )
    nc.index(path)
    links = parent["joins"] | LINKS
    nc.validate_links(path, links)
    layers = metadata(path, parent, inputs)
    if errors := validate_gpkg.check(
        str(path), abort_at_first_error=False, extra_checks=True, warning_as_error=True
    ):
        raise ValueError(str(errors[:3]))
    scenarios = {
        **parent["scenarios"],
        **{
            k: dict(mode="mixed", season="rainy", closures=v) for k, v in closed.items()
        },
    }
    nc.write(
        folder / "catalog.json",
        dict(
            parent=nc.RELEASE,
            release=RELEASE,
            title="Solmara national model with four simulation studies",
            reference_date=nc.DATE,
            administrative_revision=parent["administrative_revision"],
            vertical_reference=parent["vertical_reference"],
            geometry=parent["geometry"],
            status=parent["status"],
            services=parent["services"],
            layers=layers,
            inputs=inputs,
            joins=links,
            study_grids=grids,
            scenarios=scenarios,
            parent_catalog="data/national/catalog.json",
        ),
    )
    write_csv(
        folder / "current_places.csv",
        [
            dict(
                **{k: v for k, v in row.items() if k != "xy"},
                longitude=row["xy"][0],
                latitude=row["xy"][1],
            )
            for row in places
        ],
    )
    write_csv(folder / "restoration.csv", model["restoration"])
    nc.write(
        folder / "summary.json",
        dict(
            release=RELEASE,
            places=len(places),
            residents=sum(r["residents"] for r in places),
            restrictions=closed,
            operational_access=overview,
            paired_signal=Counter(r["assessment"] for r in places),
            hospital={
                k: sum(r[k] for r in places)
                for k in [*PARTS, "homes_within_hour", "dry_served", "expanded_served"]
            },
            water={
                s: row["low_pressure_places"]
                for s, row in audit["water"]["cases"].items()
            },
            runoff=audit["runoff"]["events"],
            crossings=audit["runoff"]["crossings"],
        ),
    )


def build(check=False):
    import subprocess
    import sys
    from study_view import render

    dest = ROOT / "data/current"
    if check:
        verify(dest)
    if not check and dest.exists():
        raise FileExistsError(
            "Use --check for a fresh validation build. Preserve existing editions."
        )
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work) / "data/current"
        stage.mkdir(parents=True)
        for directory in ("national", "studies"):
            (stage.parent / directory).symlink_to(
                ROOT / "data" / directory, target_is_directory=True
            )
        for name in ("scripts", "miniature"):
            (Path(work) / name).symlink_to(ROOT / name, target_is_directory=True)
        parent = json.loads((BASE / "catalog.json").read_text())
        for group in {
            Path(p).parts[1] for p in parent["inputs"] if p.startswith("data/")
        }:
            (stage.parent / group).symlink_to(
                ROOT / "data" / group, target_is_directory=True
            )
        integrate(stage)
        render(stage)
        subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/study_project.py"), str(stage)],
            check=True,
        )
        nc.seal(stage, [stage / name for name in PRODUCTS])
        verify(stage)
        if check:
            diff = nc.changes(dest / "solmara.gpkg", stage / "solmara.gpkg")
            if diff:
                raise ValueError(f"Model changed in {sorted(diff)}")
            for name in PRODUCTS - {"Studies.qgz", "solmara.gpkg"}:
                if nc.sha(dest / name) != nc.sha(stage / name):
                    raise ValueError("Rebuild changed " + name)
        else:
            shutil.copytree(stage, dest)
            verify(dest)
        print(f"Verified Solmara {RELEASE} and {len(PRODUCTS)} products")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Rebuild and compare without installing"
    )
    build(parser.parse_args().check)
