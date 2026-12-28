"""Model lifeline corridors, mast visibility and access to named services."""

import csv
from collections import Counter, defaultdict

import networkx as nx
import numpy as np
from osgeo import ogr, gdal, osr
from pyproj import Transformer

from national_catalog import ROOT

# Outdoor service, permanent connections at particular facilities and
# geometric visibility of masts are independent questions.
CONNECTION = {
    "unknown": "unknown",
    "none": "offline",
    "voice-only": "voice-sms",
    "patchy-4g": "intermittent",
    "reliable-4g": "mobile-data",
}
CLASSES = {
    "hospital": {"referral-hospital", "district-hospital"},
    "health": {
        "referral-hospital",
        "district-hospital",
        "health-centre",
        "nursing-station",
    },
    "primary": {"primary-school", "combined-school"},
    "civil": {"civil-registration-office", "cr-office"},
    "identity": {"id-centre"},
    "bank": {"bank-branch"},
    "welfare": {"welfare-office"},
    "shelter": set(),
}
COUNTS = {
    "primarySchools": "primary",
    "secondarySchools": {"secondary-school", "combined-school"},
    "hospitals": "hospital",
    "healthCentres": {"health-centre"},
    "nursingStations": {"nursing-station"},
    "idCentres": "identity",
    "bankBranches": "bank",
    "atms": {"atm"},
    "moneyAgents": {"agent-shop"},
    "civilOffices": "civil",
    "welfareOffices": "welfare",
}
RUNS = {
    "dry_walk": ("walk", "dry", ()),
    "dry_mixed": ("mixed", "dry", ()),
    "rainy_walk": ("walk", "rainy", ()),
    "rainy_mixed": ("mixed", "rainy", ()),
    "pyr_suspended": ("mixed", "rainy", ("FR-02",)),
    "nor_suspended": ("mixed", "rainy", ("FR-01",)),
    "bridge_closed": ("mixed", "dry", ("TC-TN--44476558_-7200000",)),
}
GENERATORS = ["ST-0012", "ST-0014", "ST-0649"]
EXCHANGES = ["ST-0012", "ST-0013", "ST-0516", "ST-0271", "ST-0649"]
CRS = 32744


def connection(mobile):
    if mobile not in CONNECTION:
        raise ValueError(f"Unexpected reception category {mobile}")
    return CONNECTION[mobile]


def groups(kind):
    return {k for k, v in CLASSES.items() if kind in v}


def disruption(power, failed):
    if power == "solar-battery":
        return "independent"
    if not failed:
        return "normal"
    return "backup" if power == "grid-backup" else "interrupted"


def summarize(rows):
    by_time = [(r["minutes"], r["residents"]) for r in rows]
    return dict(
        population=sum(p for _, p in by_time),
        unreachable=sum(p for m, p in by_time if m is None),
        **{
            f"within{t}": sum(p for m, p in by_time if m is not None and m <= t)
            for t in (30, 60, 120)
        },
    )


def read_csv(path):
    with (ROOT / "data" / path).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def points(db, layer, key):
    return {
        r[key]: dict(r.items(), xy=r.geometry().GetPoint_2D(0))
        for r in db.GetLayerByName(layer)
    }


def layer(db, name, desc, rows, kind=ogr.wkbNone, epsg=4326):
    """Write a typed feature or attribute table with a portable description."""
    spatial = kind != ogr.wkbNone
    crs = None
    if spatial:
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(epsg)
        crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if db.GetLayerByName(name) is not None:
        raise ValueError("Layer already exists: " + name)
    out = db.CreateLayer(name, crs, kind, options=[f"DESCRIPTION={desc}"])
    cols = list(rows[0].keys())
    if spatial:
        cols.remove("xy")
    for col in cols:
        values = {type(r[col]) for r in rows if r[col] is not None}
        typ = (
            ogr.OFTString
            if str in values or not values
            else ogr.OFTReal
            if float in values
            else ogr.OFTInteger64
        )
        out.CreateField(ogr.FieldDefn(col, typ))
    out.StartTransaction()
    try:
        for record in rows:
            f = ogr.Feature(out.GetLayerDefn())
            for key in cols:
                if record[key] is not None:
                    f.SetField(key, record[key])
            if spatial:
                g = ogr.Geometry(kind)
                if kind == ogr.wkbPoint:
                    g.AddPoint_2D(*record["xy"])
                else:
                    for p in record["xy"]:
                        g.AddPoint_2D(*p)
                f.SetGeometry(g)
            out.CreateFeature(f)
        out.CommitTransaction()
    except Exception:
        out.RollbackTransaction()
        raise


def viewsheds(dem, destination, towers, places):
    """GDAL line of sight on a metre grid. Curvature coefficient 6/7,
    target 1.5 m, fixed distance limit. Sea can be crossed by radio.
    """
    trans = Transformer.from_crs(4326, CRS, always_xy=True)
    mem = gdal.Warp(
        "",
        str(dem),
        format="MEM",
        dstSRS=f"EPSG:{CRS}",
        xRes=100,
        yRes=100,
        resampleAlg="bilinear",
        dstNodata=-9999,
    )
    b = mem.GetRasterBand(1)
    z = b.ReadAsArray()
    sea = z == b.GetNoDataValue()
    b.WriteArray(np.where(sea, 0, z))
    b.DeleteNoDataValue()
    inv = gdal.InvGeoTransform(mem.GetGeoTransform())

    def pixel(x, y):
        col, row = gdal.ApplyGeoTransform(inv, x, y)
        return int(row), int(col)

    total = np.zeros(z.shape, np.uint8)
    single = np.zeros(z.shape, np.int16)
    ids = sorted(towers)
    for i, ident in enumerate(ids, 1):
        site = towers[ident]
        x, y = trans.transform(*site["xy"])
        image = gdal.ViewshedGenerate(
            b,
            "MEM",
            "",
            [],
            x,
            y,
            float(site["height_m"]),
            1.5,
            1,
            0,
            0,
            0,
            6 / 7,
            gdal.GVM_Edge,
            16000,
        )
        data = image.ReadAsArray()
        gt = image.GetGeoTransform()
        r, c = pixel(*gdal.ApplyGeoTransform(gt, 0.5, 0.5))
        h, w = data.shape
        sl = np.s_[r : r + h, c : c + w]
        total[sl] += data
        single[sl][data == 1] = i
    counts = {}
    for place, p in places.items():
        r, c = pixel(*trans.transform(*p["xy"]))
        if sea[r, c]:
            # Coastal points can miss a projected centre by half a cell.
            rr, cc = np.where(~sea[r - 1 : r + 2, c - 1 : c + 2])
            if len(rr) == 0:
                counts[place] = (None, None)
                continue
            j = np.argmin((rr - 1) ** 2 + (cc - 1) ** 2)
            r, c = r - 1 + rr[j], c - 1 + cc[j]
        count = int(total[r, c])
        counts[place] = count, ids[single[r, c] - 1] if count == 1 else None
    with gdal.GetDriverByName("GTiff").Create(
        str(destination),
        mem.RasterXSize,
        mem.RasterYSize,
        1,
        gdal.GDT_Byte,
        options=["COMPRESS=DEFLATE", "TILED=YES"],
    ) as ds:
        ds.SetProjection(mem.GetProjection())
        ds.SetGeoTransform(mem.GetGeoTransform())
        band = ds.GetRasterBand(1)
        band.SetNoDataValue(255)
        band.SetDescription("Masts in geometric line of sight at 1.5 m within 16 km")
        band.WriteArray(np.where(sea, 255, total))
    return counts


def reconcile(services):
    """Measure inventory gaps. Never invent locations for unassigned counts."""
    rows = []
    for district in read_csv("country/districts.csv"):
        code = district["districtCode"]
        for field, items in COUNTS.items():
            kinds = CLASSES[items] if isinstance(items, str) else items
            actual = sum(
                s["kind"] in kinds and s["districtCode"] == code
                for s in services.values()
            )
            n = int(district[field])
            if n < actual:
                raise ValueError(
                    f"{code}/{field} has {actual} mapped, only {n} planned"
                )
            rows.append(
                dict(
                    id=f"{code}/{field}",
                    district_code=code,
                    service=field,
                    planned=n,
                    authored=actual,
                    unplaced=n - actual,
                )
            )
    return rows


def access(db, router, places, services):
    all_rows = []
    measure = {}
    overview = {
        k: dict(id=k, xy=p["xy"], name=p["name"], residents=p["residents"])
        for k, p in places.items()
    }
    for name, (mode, season, closed) in RUNS.items():
        results = {}
        for category in CLASSES:
            targets = [
                k
                for k, s in services.items()
                if category in groups(s["kind"])
                or (category == "shelter" and s["shelter"])
            ]
            if not targets:
                raise ValueError("No destinations for " + category)
            best = router.targets(targets, mode=mode, season=season, closed=closed)
            block = []
            for key, p in places.items():
                minutes, metres, wait, site = best.get(key, (None,) * 4)
                row = dict(
                    id=f"{key}/{category}/{name}",
                    scenario=name,
                    season=season,
                    mode=mode,
                    category=category,
                    place_id=key,
                    district_code=p["district_code"],
                    residents=p["residents"],
                    households=p["households"],
                    service_id=site,
                    minutes=minutes,
                    metres=metres,
                    wait_min=wait,
                    status="reachable" if site else "unreachable",
                )
                block.append(row)
                if category == "hospital":
                    overview[key][name] = None if minutes is None else round(minutes, 2)
                    overview[key][name + "_site"] = site
            all_rows.extend(block)
            results[category] = dict(destinations=len(targets), **summarize(block))
        measure[name] = results
    for p in overview.values():
        a, b = p["dry_mixed"], p["rainy_mixed"]
        p["delay_min"] = round(b - a, 2) if a is not None and b is not None else None
    layer(
        db,
        "service_access",
        "Time to nearest mapped service from place anchors, minutes including waits. Repeated population across runs.",
        all_rows,
    )
    layer(
        db,
        "hospital_access",
        "Minutes by scenario. Each matching _site field gives the fastest hospital. Null means no route.",
        list(overview.values()),
        ogr.wkbPoint,
    )
    layer(
        db,
        "district_supply",
        "District inventory compared with named service sites. Combined schools count at both levels.",
        reconcile(services),
    )
    return measure


def profiles(router, elevation):
    """Minimum and maximum ground every ≤50 nominal metres along a corridor."""
    from scipy.ndimage import map_coordinates

    with gdal.Open(str(elevation)) as dem:
        z = dem.ReadAsArray()
        gt = gdal.InvGeoTransform(dem.GetGeoTransform())
        active = z != dem.GetRasterBand(1).GetNoDataValue()
    data = np.where(active, z, 0)
    parts = []
    index = {}
    i = 0
    for key, e in router.edges.items():
        if e["ferry_id"]:
            continue
        coords = np.array(e["coordinates"])
        start = i
        for a, b in zip(coords, coords[1:]):
            length = float(np.hypot(*((b - a) * [109450, 110610])))
            k = 1 + int(np.ceil(length / 50))
            parts.append(np.linspace(a, b, k))
            i += k
        index[key] = slice(start, i)
    lon, lat = np.vstack(parts).T
    pos = [gt[3] + lat * gt[5] - 0.5, gt[0] + lon * gt[1] - 0.5]
    weight = map_coordinates(active.astype("f4"), pos, order=1)
    heights = map_coordinates(data, pos, order=1) / np.maximum(weight, 1e-8)
    return {
        key: (float(np.min(heights[s])), float(np.max(heights[s])))
        if np.all(weight[s] > 0.01)
        else None
        for key, s in index.items()
    }


def corridors(db, router, places, services, towers, counts, ground):
    """Use terrestrial rights of way. Edges shared by several destinations
    appear once on the map. Route rows preserve each dependency and its order.
    """
    graph = nx.Graph()
    for eid, e in sorted(router.edges.items()):
        if e["ferry_id"] or e["kind"] == "approach":
            continue
        a, b = e["from_node"], e["to_node"]
        length = e["length_m"]
        # A construction penalty for routes without vehicle access favours
        # shared road easements. Physical length is stored separately.
        cost = length * (1 if e["dry_vehicle"] else 4)
        if not graph.has_edge(a, b) or graph[a][b]["weight"] > cost:
            graph.add_edge(a, b, weight=cost, edge=eid)

    def node(key):
        return router.stops[key]["node_id"]

    def paths(keys):
        return nx.multi_source_dijkstra_path(
            graph, [node(k) for k in keys], weight="weight"
        )

    def edge_ids(path):
        return [graph[a][b]["edge"] for a, b in zip(path, path[1:])]

    grid, fiber = paths(GENERATORS), paths(EXCHANGES)
    seats = {f["admin_code"]: f["seat_id"] for f in db.GetLayerByName("adm3")}
    water = {
        code: nx.single_source_dijkstra_path(
            graph, node(seat), cutoff=12000, weight="weight"
        )
        for code, seat in seats.items()
        if node(seat) in graph
    }
    profiles = {s["id"]: s for s in read_csv("context/facilities.csv")}
    fixed = {s["settlementId"] for s in profiles.values() if s["connection"] == "fixed"}
    authored_grid = {
        s["settlementId"] for s in profiles.values() if s["power"].startswith("grid")
    }
    hub = {node(k): k for k in (GENERATORS + EXCHANGES)}
    uses = defaultdict(Counter)
    routes = []

    def add(place, kind, path):
        length = 0
        for seq, eid in enumerate(edge_ids(path), 1):
            uses[eid][kind] += 1
            length += router.edges[eid]["length_m"]
            routes.append(
                dict(
                    id=f"{place}/{kind}/{seq}",
                    place_id=place,
                    utility=kind,
                    seq=seq,
                    link_id="U-" + eid,
                    from_node=path[seq - 1],
                    to_node=path[seq],
                )
            )
        return round(length, 1)

    rows = {}
    for key, p in places.items():
        dest = node(key)
        remote = p["zone"] in ("remote-highland", "outer-island")
        code = p["commune_code"]
        mains = grid.get(dest)
        span = sum(
            router.edges[e]["length_m"]
            for e in edge_ids(mains or [])
            if not router.edges[e]["dry_vehicle"]
        )
        served = bool(mains and not remote and (span <= 2500 or key in authored_grid))
        water_path = water.get(code, {}).get(dest)
        lift = p["elevation_m"] - places[seats[code]]["elevation_m"]
        # Screen the whole longitudinal profile. A pipe to a low endpoint
        # can still need to cross a ridge above the available pumping head.
        terrain = [ground[eid] for eid in edge_ids(water_path or [])]
        profile = [0.0, lift]
        for pair in terrain:
            if pair is not None:
                profile.extend(h - places[seats[code]]["elevation_m"] for h in pair)
        crest, trough = max(profile), min(profile)
        piped = bool(
            water_path
            and not remote
            and None not in terrain
            and trough >= -180
            and crest <= 100
        )
        fiber_path = fiber.get(dest)
        wired = bool(
            fiber_path
            and served
            and (key in fixed or key == seats[code] or p["residents"] >= 3000)
            and (span <= 700 or key in fixed)
        )
        visible, sole = counts[key]
        rows[key] = dict(
            id=key,
            xy=p["xy"],
            name=p["name"],
            residents=p["residents"],
            households=p["households"],
            supply="grid" if served else "local-solar",
            power_source=hub[mains[0]] if served else None,
            power_m=add(key, "power", mains) if served else None,
            water="piped"
            if piped
            else "rain-storage"
            if p["zone"] == "outer-island"
            else "local-source",
            water_source=seats[code] if piped else None,
            water_m=add(key, "water", water_path) if piped else None,
            lift_m=round(lift, 1) if piped else None,
            crest_m=round(crest, 1) if piped else None,
            trough_m=round(trough, 1) if piped else None,
            exchange=hub[fiber_path[0]] if wired else None,
            fibre_m=add(key, "fibre", fiber_path) if wired else None,
            mobile=p["mobile"],
            visible_masts=visible,
            sole_mast=sole,
            review="unassessed"
            if p["mobile"] == "unknown" or visible is None
            else "service-shadow"
            if p["mobile"] != "none" and visible == 0
            else "visible-gap"
            if p["mobile"] == "none" and visible > 0
            else "consistent",
        )
    links = []
    for eid, usage in sorted(uses.items()):
        e = router.edges[eid]
        links.append(
            dict(
                id="U-" + eid,
                xy=e["coordinates"],
                edge_id=eid,
                length_m=e["length_m"],
                power=int(usage["power"] > 0),
                water=int(usage["water"] > 0),
                fibre=int(usage["fibre"] > 0),
                power_ends=usage["power"],
                water_ends=usage["water"],
                fibre_ends=usage["fibre"],
            )
        )
    layer(
        db,
        "utility_links",
        "Shared terrestrial corridors. Booleans mark assumed power, water and fibre. Ends count dependent places.",
        links,
        ogr.wkbLineString,
    )
    layer(
        db,
        "utility_routes",
        "Ordered link dependencies from source to each place. The source place itself requires no links.",
        routes,
    )
    layer(
        db,
        "availability",
        "Potential supply at mapped places. Outdoor mobile scenario is independent of 100 m line of sight.",
        list(rows.values()),
        ogr.wkbPoint,
    )
    sources = []
    for kind, keys, operator in [
        ("power", GENERATORS, "SE"),
        ("fibre", EXCHANGES, "STEL"),
        (
            "water",
            sorted({r["water_source"] for r in rows.values() if r["water_source"]}),
            "SW",
        ),
    ]:
        for key in keys:
            sources.append(
                dict(
                    id=f"{kind}/{key}",
                    xy=places[key]["xy"],
                    place_id=key,
                    operator=operator,
                    utility=kind,
                    name=places[key]["name"],
                )
            )
    layer(
        db,
        "utility_sites",
        "Illustrative supply hubs at settlement centres. Locations represent service areas.",
        sources,
        ogr.wkbPoint,
    )
    facilities = []
    for ident, f in services.items():
        p = rows[f["settlementId"]]
        info = profiles.get(ident)
        energy = (
            info["power"]
            if info
            else "grid"
            if p["supply"] == "grid"
            else "solar-battery"
        )
        digital = info["connection"] if info else connection(p["mobile"])
        if energy.startswith("grid") and p["supply"] != "grid":
            raise ValueError(f"No grid connection for {ident}")
        if digital == "fixed" and not p["exchange"]:
            raise ValueError(f"No fixed network at {ident}")
        facilities.append(
            dict(
                id=ident,
                xy=f["xy"],
                place_id=p["id"],
                power=energy,
                connection=digital,
                water=p["water"],
                basis="facility" if info else "place scenario",
                on_grid_loss=disruption(energy, True),
            )
        )
    layer(
        db,
        "facility_supply",
        "Facility energy and connectivity. Basis distinguishes authored records from assumptions.",
        facilities,
        ogr.wkbPoint,
    )
    masts = []
    project = Transformer.from_crs(4326, CRS, always_xy=True).transform
    for key, t in towers.items():
        x, y = project(*t["xy"])
        distance, place = min(
            (float(np.hypot(*(np.subtract(project(*p["xy"]), (x, y))))), key)
            for key, p in places.items()
        )
        ident = key.removeprefix("M-") if t["kind"] == "community" else place
        p = rows[ident]
        masts.append(
            dict(
                id=key,
                xy=t["xy"],
                place_id=ident,
                operator="STEL",
                shared=int(t["service"] == "reliable-4g"),
                power="grid-backup" if p["supply"] == "grid" else "solar-battery",
                backhaul="fibre" if p["exchange"] else "wireless",
                single_view_pop=sum(
                    r["residents"] for r in rows.values() if r["sole_mast"] == key
                ),
            )
        )
    layer(
        db,
        "tower_supply",
        "Assumed mast power and backhaul. Shared means SolTel plus Luma. Single views are a screening measure.",
        masts,
        ogr.wkbPoint,
    )
    return {
        col: dict(Counter(r[col] for r in rows.values()))
        for col in ("supply", "water", "review", "mobile")
    }


def build_services(folder):
    from national_transport import Router

    package = folder / "national.gpkg"
    router = Router(package)
    with ogr.Open(str(package), 1) as db:
        places = points(db, "places", "place_id")
        services = points(db, "services", "id")
        towers = points(db, "masts", "site_id")
        counts = viewsheds(
            folder / "elevation_100m.tif", folder / "visibility.tif", towers, places
        )
        ground = profiles(router, folder / "elevation_100m.tif")
        utility = corridors(db, router, places, services, towers, counts, ground)
        results = access(db, router, places, services)
        return dict(utilities=utility, access=results)
