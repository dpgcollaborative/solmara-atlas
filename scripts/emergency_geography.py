"""Extract exercise maps from one verified G2 selection, without staging data."""

from contextlib import closing
import csv
from io import BytesIO
import sqlite3
import struct

import reference_release

MANIFEST_SHA256 = "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b"
PLACES = (
    "ST-0012",
    "LC-040101-02",
    "LC-040101-03",
    "ST-0909",
    "LC-040105-02",
    "LC-040105-03",
)
SERVICES = ("EM-001", "HF-005", "BK-003", "PS-010", "ID-005", "SC-008", "HF-003")


def geometry(blob):
    """Read the little-endian 2D GeoPackage records used by the pinned layers."""
    magic, version, flags, srid = struct.unpack_from("<2sBBi", blob)
    if (magic, version, srid) != (b"GP", 0, 4326) or flags not in (1, 3):
        raise ValueError("Expected a G2 geographic feature")
    stream = BytesIO(blob)
    stream.seek(40 if flags == 3 else 8)  # Optional XY envelope

    def count():
        return struct.unpack("<I", stream.read(4))[0]

    def point():
        return list(struct.unpack("<dd", stream.read(16)))

    def line():
        return [point() for _ in range(count())]

    def shape():
        if stream.read(1) != b"\x01":
            raise ValueError("Unexpected WKB byte order")
        kind = count()
        if kind == 1:
            return "Point", point()
        if kind == 2:
            return "LineString", line()
        if kind == 3:
            return "Polygon", [line() for _ in range(count())]
        if kind == 6:
            return "MultiPolygon", [shape()[1] for _ in range(count())]
        raise ValueError(f"Unexpected G2 geometry type {kind}")

    kind, coordinates = shape()
    return dict(type=kind, coordinates=coordinates)


def stops(root, db):
    storms = root / "climate/storms"
    records = {}
    for file, scenarios in (
        ("places.csv", ("cyclone_p14",)),
        ("hospital.csv", ("combined", "combined_p14")),
    ):
        with (storms / file).open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                key = row["place_id"], row["scenario"]
                if key[0] in PLACES and key[1] in scenarios:
                    if key in records:
                        raise ValueError(f"Duplicate C3 record {key}")
                    records[key] = row

    for place_id in PLACES:
        place = dict(
            db.execute(
                """SELECT place_id AS id, name, commune_code, commune_name,
                      households, residents, mobile, geom
               FROM places WHERE place_id = ?""",
                (place_id,),
            ).fetchone()
        )
        xy = geometry(place.pop("geom"))["coordinates"]
        rain = records[place_id, "cyclone_p14"]
        base = records[place_id, "combined"]
        storm = records[place_id, "combined_p14"]
        for row in (rain, base, storm):
            if [float(row["lon"]), float(row["lat"])] != xy:
                raise ValueError(f"C3 stop moved at {place_id}")
        for trip in (base, storm):
            if int(trip["residents"]) != place["residents"]:
                raise ValueError(f"C3 population mismatch at {place_id}")
        yield dict(
            **place,
            lon=xy[0],
            lat=xy[1],
            rain_mm=float(rain["rain_mm"]),
            hospital_id=base["service_id"],
            base_minutes=float(base["minutes"]),
            storm_minutes=None
            if storm["status"] == "unreachable"
            else float(storm["minutes"]),
        )


def local_map(db, places):
    features = []

    def add(kind, row):
        props = dict(row)
        geom = geometry(props.pop("geom"))
        features.append(
            dict(type="Feature", properties=dict(kind=kind, **props), geometry=geom)
        )

    for code in sorted({p["commune_code"] for p in places}):
        add(
            "commune",
            db.execute(
                "SELECT admin_code AS id, adm3_name AS name, geom FROM adm3 WHERE admin_code = ?",
                (code,),
            ).fetchone(),
        )

    # Keep whole links through the viewport, including the four village trails.
    # Neither commune nor the margin contains a G2 lake.
    vertices = [
        xy for f in features for poly in f["geometry"]["coordinates"] for xy in poly[0]
    ]
    x, y = zip(*vertices)
    bounds = min(x) - 0.005, max(x) + 0.005, min(y) - 0.005, max(y) + 0.005
    for row in db.execute(
        """SELECT e.id, e.name, e.class, e.geom
           FROM net_edges e JOIN rtree_net_edges_geom b ON e.fid = b.id
           WHERE b.maxx >= ? AND b.minx <= ? AND b.maxy >= ? AND b.miny <= ?
             AND e.class IN ('main road', 'local road', 'trail')
           ORDER BY e.id""",
        bounds,
    ):
        add("road", row)
    return dict(type="FeatureCollection", features=features)


def verified_root():
    root = reference_release.resolve()
    checksum = reference_release.digest(root / "SHA256SUMS")
    if checksum != MANIFEST_SHA256:
        raise ValueError("Unexpected emergency exercise manifest")
    return root


def sites(db, ids):
    results = []
    for service_id in ids:
        row = db.execute(
            """SELECT id, name, kind, longitude AS lon, latitude AS lat,
                  settlementId AS place_id FROM services WHERE id = ?""",
            (service_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Unknown G2 service {service_id}")
        results.append(dict(row))
    return results


def geography(root=None):
    root = root or verified_root()
    with closing(
        sqlite3.connect((root / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        places = list(stops(root, db))
        services = sites(db, SERVICES)
        # A nearby road may still end in a walking transfer. Keep the actual
        # network link for each single-approach stop in the freight exercise.
        approaches = {}
        for stop in ("EM-001", "LC-040105-02", "LC-040105-03"):
            (edge,) = db.execute(
                """SELECT e.id, e.class, e.length_m, e.rainy_vehicle, e.rainy_mixed_min
                   FROM net_stops s JOIN net_edges e
                     ON s.node_id IN (e.from_node, e.to_node) WHERE s.id = ?""",
                (stop,),
            )
            approaches[stop] = dict(edge)
        return dict(
            edition=reference_release.EDITION,
            approaches=approaches,
            manifest_sha256=MANIFEST_SHA256,
            places=places,
            services=services,
            map=local_map(db, places),
        )


def exercise_geography(root, spec):
    """Keep place-level measurements separate from the event inputs."""
    with (root / "climate/places.csv").open(encoding="utf-8", newline="") as stream:
        climate = {r["place_id"]: r for r in csv.DictReader(stream)}
    with (root / "current_places.csv").open(encoding="utf-8", newline="") as stream:
        utilities = {r["id"]: r for r in csv.DictReader(stream)}
    with closing(
        sqlite3.connect((root / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        places = []
        for key in spec["places"]:
            row = db.execute(
                """SELECT place_id AS id, name, commune_name, commune_code,
                          households, residents, elevation_m, mobile, geom
                          FROM places WHERE place_id=?""",
                (key,),
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown G2 place {key}")
            p = dict(row)
            lon, lat = geometry(p.pop("geom"))["coordinates"]
            record = climate[key]
            if (lon, lat) != (float(record["longitude"]), float(record["latitude"])):
                raise ValueError(f"Climate place mismatch at {key}")
            places.append(
                dict(
                    **p,
                    lon=lon,
                    lat=lat,
                    dry_mm=float(record["dry_mm"]),
                    water=utilities[key]["water"],
                )
            )
        services = sites(db, spec["services"])
        if any(s["place_id"] not in spec["places"] for s in services):
            raise ValueError("Service is outside this exercise")
        layer = local_map(db, places)
        if spec["id"] == "ash":
            # At island scale keep only the ferry's immediate approaches and coast roads.
            layer["features"] = [
                f
                for f in layer["features"]
                if f["properties"]["kind"] == "commune"
                or f["properties"]["name"]
                in ("Carrowen coast road", "Ferry landing access", "Pyr village lane")
            ]
            for f in layer["features"]:
                if f["properties"]["kind"] == "road":
                    f["properties"].update(
                        db.execute(
                            "SELECT length_m, rainy_vehicle FROM net_edges WHERE id=?",
                            (f["properties"]["id"],),
                        ).fetchone()
                    )
        background = []

        def append(kind, rows):
            for r in rows:
                fields = dict(r)
                shape = geometry(fields.pop("geom"))
                background.append(
                    dict(
                        type="Feature",
                        properties=dict(kind=kind, **fields),
                        geometry=shape,
                    )
                )

        append(
            "land",
            db.execute(
                "SELECT name AS id,name,geom FROM islands WHERE name!='Nor' ORDER BY name"
            ),
        )
        background.extend(layer["features"])
        if spec["id"] == "ash":
            append(
                "ferry",
                db.execute("""SELECT id,name,ferry_id,length_m,geom FROM net_edges
                        WHERE ferry_id='FR-02' ORDER BY id"""),
            )
        if spec["id"] == "drought":
            append(
                "river",
                db.execute("""SELECT reach_id AS id,river_name AS name,geom FROM water_reaches
                      WHERE river_name='Marindi River' ORDER BY reach_id"""),
            )
            append(
                "lake",
                db.execute(
                    "SELECT lake_id AS id,name,geom FROM lakes WHERE lake_id='LK-INDARA'"
                ),
            )
        layer["features"] = background
        return dict(
            edition=reference_release.EDITION,
            manifest_sha256=MANIFEST_SHA256,
            places=places,
            services=services,
            map=layer,
        )
