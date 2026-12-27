"""Check a local Solmara edition with standard Python and SQLite, offline."""

from contextlib import closing
import csv
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

DATE = "2026-01-01"


def match(expected, actual, label):
    """Report a specific place even when national totals still match."""
    for key in sorted(expected.keys() | actual.keys()):
        if key not in actual or key not in expected or actual[key] != expected[key]:
            raise ValueError(f"{label} mismatch at {key}")


def active(db, day):
    """Validity intervals are half-open. An old and new address may both exist."""
    query = """
        SELECT d.place_id, o.household_id, o.residents
        FROM occupancy o LEFT JOIN address_units u ON o.unit_id = u.id
        LEFT JOIN doors d ON u.door_id = d.id
        WHERE (o.valid_from IS NULL OR o.valid_from <= ?)
        AND (o.valid_to IS NULL OR o.valid_to > ?)
    """
    result = {}
    seen = set()
    for place, household, residents in db.execute(query, (day, day)):
        if place is None or household is None or residents < 1:
            raise ValueError("Unlinked active household")
        if household in seen:
            raise ValueError("Household has multiple active addresses")
        seen.add(household)
        homes, people = result.get(place, (0, 0))
        result[place] = homes + 1, people + residents
    return result


def population(rows):
    result = {}
    for key, homes, residents in rows:
        a, b = result.get(key, (0, 0))
        result[key] = a + int(homes), b + int(residents)
    return result


def counts(rows):
    return population((r["place_id"], r["households"], r["residents"]) for r in rows)


def quantities(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return counts(csv.DictReader(stream))


def require(test, label):
    if not test:
        raise ValueError(label)


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def reconcile(folder):
    """Compare actual relations across files, independently of release digests."""

    def connection(name):
        return closing(
            sqlite3.connect((folder / name).resolve().as_uri() + "?mode=ro", uri=True)
        )

    g2 = read(folder / "catalog.json")["release"] == "2026.8-G2"
    if g2:
        climate = read(folder / "climate/catalog.json")
        sites = read(folder / "terraces/terraces.json")
        with (
            connection("addresses/addresses.gpkg") as a,
            connection("addresses/housing.gpkg") as h,
        ):
            require(
                a.execute(
                    "SELECT version,parent,sha256,effective_on FROM edition"
                ).fetchall()
                == [("2026.8-A4", "2026.8-G2", digest(folder / "solmara.gpkg"), DATE)],
                "Wrong A4 parent",
            )
            require(
                h.execute(
                    "SELECT version,parent,sha256 FROM housing_edition"
                ).fetchall()
                == [
                    (
                        "2026.8-H3",
                        "2026.8-A4",
                        digest(folder / "addresses/addresses.gpkg"),
                    )
                ],
                "Wrong H3 parent",
            )
        require(
            climate["parent"] == sites["context"] == "2026.8-G2"
            and climate["occupancy"] == "2026.8-A4"
            and climate["edition"] == "2026.8-C3"
            and climate["site_revision"] == sites["revision"] == "2026.8-S1"
            and climate["population_at"] == DATE,
            "Different climate or terrain editions",
        )
        release = dict(
            edition=climate["parent"],
            addresses=climate["occupancy"],
            housing="2026.8-H3",
            climate=climate["edition"],
            site_revision=sites["revision"],
        )
    else:
        release = read(folder / "release.json")
    with connection("solmara.gpkg") as national:
        layers = {
            layer: f"{authority}:{code}"
            for layer, authority, code in national.execute("""
                SELECT g.table_name, s.organization, s.organization_coordsys_id
                FROM gpkg_geometry_columns g JOIN gpkg_spatial_ref_sys s USING (srs_id)
                ORDER BY g.table_name
            """)
        }
        rows = list(
            national.execute(
                "SELECT place_id, households, residents, province_code, district_code, commune_code, name FROM places"
            )
        )
        residents = population(r[:3] for r in rows)
        require(len(residents) == len(rows) == 415, "Unexpected settlement register")
        locations = {r[0]: r[3:] for r in rows}
        divisions = []
        for level in range(4):
            expected = {}
            for r in rows:
                code = "XS" if level == 0 else r[2 + level]
                parent = None if level == 0 else "XS" if level == 1 else r[1 + level]
                previous = expected.setdefault(code, (parent, 0))
                require(previous[0] == parent, f"Multiple parents for {code}")
                expected[code] = (parent, previous[1] + r[2])
            actual = {
                key: (parent or None, n)
                for key, parent, n in national.execute(
                    f"SELECT admin_code,parent_code,residents FROM adm{level}"
                )
            }
            match(expected, actual, f"adm{level}")
            divisions.append(len(actual))

        for label, sql in [
            (
                "residential weights",
                "SELECT place_id,households,residents FROM residential_points",
            ),
            (
                "weighted dry walks",
                "SELECT place_id,households,residents FROM walk_access WHERE season='dry'",
            ),
            (
                "weighted rainy walks",
                "SELECT place_id,households,residents FROM walk_access WHERE season='rainy'",
            ),
        ]:
            match(residents, population(national.execute(sql)), label)
        for label, sql in [
            ("routing stops", "SELECT id FROM net_stops WHERE kind='place'"),
            ("radio", "SELECT place_id FROM radio_sampling"),
            ("utilities", "SELECT id FROM current_places"),
            ("hospital catchments", "SELECT id FROM hospital_access"),
        ]:
            keys = [key for (key,) in national.execute(sql)]
            require(
                len(keys) == len(residents) and set(keys) == set(residents),
                f"Different places in {label}",
            )
        services = {key for (key,) in national.execute("SELECT id FROM services")}
        require(
            services
            == {
                key
                for (key,) in national.execute(
                    "SELECT id FROM net_stops WHERE kind='facility'"
                )
            },
            "Facility routing stop mismatch",
        )

    with connection("addresses/addresses.gpkg") as db:
        match(
            locations,
            {
                r[0]: r[1:]
                for r in db.execute(
                    "SELECT id,province_code,district_code,commune_code,name FROM localities"
                )
            },
            "Address register administration",
        )
        match(residents, active(db, DATE), "active households")
        match(
            residents,
            population(db.execute("SELECT place_id,households,residents FROM doors")),
            "entrances",
        )
        walks = db.execute("SELECT count(*) FROM walks").fetchone()[0]
        require(
            walks == db.execute("SELECT count(*) FROM doors").fetchone()[0],
            "Walk count differs from door count",
        )
        db.execute(
            "ATTACH ? AS housing",
            ((folder / "addresses/housing.gpkg").resolve().as_uri() + "?mode=ro",),
        )
        structures = db.execute("SELECT count(*) FROM structures").fetchone()[0]
        same = db.execute("""SELECT count(*) FROM structures s JOIN housing.homes h
            ON s.id=h.id AND s.place_id=h.place_id AND s.geom=h.geom AND s.floors=h.floors""").fetchone()[
            0
        ]
        require(
            structures
            == same
            == db.execute("SELECT count(*) FROM housing.homes").fetchone()[0],
            "Address and housing buildings differ",
        )
    for path in (
        "addresses/settlements.csv",
        "walks/places.csv",
        "climate/places.csv",
        "climate/coast/home_cells.csv",
    ):
        match(residents, quantities(folder / path), path)
    with connection("climate/climate.gpkg") as db:
        match(
            locations,
            {
                r[0]: r[1:]
                for r in db.execute(
                    "SELECT place_id,province_code,district_code,commune_code,name FROM places"
                )
            },
            "Climate administration",
        )
        revised = {
            r[0]: r[1:]
            for r in db.execute(
                "SELECT building_id,door_id,walk_id,residents,pad_m,rear_m,internal_risers,steps FROM terrain_review WHERE platforms=2"
            )
        }
    with connection("terraces/terraces.gpkg") as db:
        actual = {
            r[0]: r[1:]
            for r in db.execute("""
            SELECT t.building_id,t.door_id,t.walk_id,t.residents,t.pad_m,round(c.rear_m,4),c.risers,t.steps
            FROM terraces t JOIN connections c USING(building_id)
        """)
        }
        match(revised, actual, "Climate to S1")
        require(
            len(revised) == 13
            and db.execute("SELECT max(max_wall_m) FROM terraces").fetchone()[0] < 3,
            "Unresolved site review",
        )

    return dict(
        as_of=DATE,
        fictional=True,
        administration=divisions,
        places=len(residents),
        households=sum(x[0] for x in residents.values()),
        residents=sum(x[1] for x in residents.values()),
        structures=structures,
        services=len(services),
        walks=walks,
        houses_revised=len(revised),
        home_population_revised=sum(x[2] for x in revised.values()),
        versions={
            k: release[k] for k in ("edition", "addresses", "housing", "climate")
        },
        site_revision=release["site_revision"],
        geography="solmara.gpkg",
        national_layer_crs=layers,
        walk_wkt_crs=layers["walk_paths"],
        site_crs="EPSG:32744",
        address_register="addresses/addresses.gpkg",
        housing="addresses/housing.gpkg",
        terrain="basemaps/elevation_100m.tif",
        local_grading="terraces/terraces.gpkg",
        household_walks="walks/effective.csv.gz",
        weighted_walks="walk.csv",
        climate="climate/climate.gpkg",
        overview="index.html" if g2 else "Country.html",
        field_maps="Field.html" if g2 else "index.html",
        keys=dict(
            administration="admin_code",
            settlement="place_id",
            service="id",
            route="net_edges.id",
            building="structures.id",
            access="walks.id",
        ),
        counting="Count valid households once on the reference date. Do not add the settlement, weighted and door estimates.",
        routing=(
            "Use g2_transport.Router and the home_access overrides for moved story households. "
            "Use A4 for all other doorstep journeys. Lane steps outside S1 are unclassified. "
            if g2
            else "Use net_nodes, net_edges, net_crossings and net_stops. "
        )
        + "Internal stair flights end inside a home and do not enter door-to-service times.",
    )


def verify(folder):
    """Check all distributed files, then rederive the national crosswalk."""
    folder = folder.resolve()
    names = set()
    for line in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        path = (folder / name).resolve()
        require(
            path.is_relative_to(folder)
            and path not in names
            and path.is_file()
            and digest(path) == expected,
            f"Product differs from manifest at {name}",
        )
        names.add(path)
    expected = {p for p in folder.rglob("*") if p.is_file() and p.name != ".DS_Store"}
    expected.discard(folder / "SHA256SUMS")
    required = {
        "country.json",
        "index.html",
        *(
            {"reference.json", "Field.html", "g2_transport.py", "Growth.html"}
            if (folder / "reference.json").exists()
            else {"release.json", "Country.html"}
        ),
        "Field.qgz",
        "walk.csv",
        "walks/effective.csv.gz",
        "terraces/terraces.gpkg",
        "climate/climate.gpkg",
        "solmara.gpkg",
        "addresses/addresses.gpkg",
        "addresses/housing.gpkg",
    }
    require(
        names == expected and all(folder / n in names for n in required),
        "Manifest does not cover the country package",
    )
    report = reconcile(folder)
    require(
        read(folder / "country.json") == report, "Country inventory is inconsistent"
    )
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", nargs="?", type=Path, default=Path(__file__).resolve().parent
    )
    result = verify(parser.parse_args().folder)
    print(
        f"{result['versions']['edition']} · {result['site_revision']} · {result['places']} settlements · {result['households']:,} households · {result['residents']:,} residents"
    )
