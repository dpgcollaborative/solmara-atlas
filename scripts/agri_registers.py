"""Link explicitly invented registrations to mapped fields, with source checks."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
import json

from agri_coverage import P2, digest as field_digest
from population_households import read_csv
from reconcile_population import check_source

CUTOFF = "2026-01-01"
SEASONS = {
    "dry-2025": ("2025-05-01", "2025-10-31"),
    "rains-2025": ("2025-11-01", "2026-04-30"),
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def index(path, column):
    out = {}
    for row in read_csv(path):
        key = row[column]
        require(
            key and key not in out and None not in row and None not in row.values(),
            f"duplicate or malformed {column} in {path.name}",
        )
        out[key] = row
    return out


def sources(data, authoring, land):
    require(
        field_digest(land / "fields.csv")
        == "172f86a0eda51c3483a7fa3321aadf9b614417079364b676b1832a1c7cba7b1c",
        "Unrecognised G2 field inventory",
    )
    root = data / "reconciled"
    pointer = json.loads((data / "services.json").read_text())
    require(
        (pointer["current"], pointer["manifest_sha256"], pointer["as_of"])
        == ("2026.8-P2", P2, CUTOFF),
        "P2 snapshot changed",
    )
    tables = ["people", "businesses", "business-roles", "premises", "timeline"]
    check_source(
        root,
        P2,
        ["population/places.csv", *[f"registers/country/{t}.csv" for t in tables]],
    )
    docs = {t: index(root / "registers/country" / f"{t}.csv", "id") for t in tables}
    farm = docs["businesses"]["B-002"]
    require(
        farm["form"] == "partnership"
        and farm["premisesId"] == "PR-002"
        and docs["premises"]["PR-002"]["settlementId"] == "ST-0325",
        "farm premises",
    )
    require(
        {
            r["personId"]
            for r in docs["business-roles"].values()
            if r["businessId"] == "B-002" and r["role"] == "owner"
        }
        == {"P-005", "P-006"},
        "business owners",
    )
    events = [docs["timeline"][i] for i in ("E-015", "E-048", "E-016")]
    require(
        [(r["date"], r["personId"], r["siteId"]) for r in events]
        == [
            ("2026-04-07", "P-005", "AG-001"),
            ("2026-04-08", "P-005", "AG-001"),
            ("2026-04-10", "P-012", "MK-001"),
        ],
        "consignment timeline",
    )
    require(
        all(
            r["phase"] == "scenario" and r["personId"] in docs["people"] for r in events
        ),
        "consignment source",
    )
    return {
        "beans": events,
        "land": index(land / "fields.csv", "field_id"),
        "places": index(root / "population/places.csv", "place_id"),
        **{
            tbl: index(authoring / "inputs" / (tbl + ".csv"), key)
            for tbl, key in [
                ("producers", "producer"),
                ("claims", "claim"),
                ("plots", "field"),
                ("statements", "statement"),
            ]
        },
    }


def dates(row, first):
    for k in (first, "recorded", "through"):
        if k in row:
            require(date.fromisoformat(row[k]).isoformat() == row[k], "invalid dates")
    require(
        row[first] <= row["recorded"] <= CUTOFF
        and row[first] <= row.get("through", CUTOFF),
        f"source dates {row}",
    )


def land_register(src):
    plots, people = src["plots"], src["producers"]
    producers, parcels, interests = [], [], []
    party_ids = set()
    for pid, p in people.items():
        dates(p, "since")
        key = (p["party_authority"], p["party_key"])
        require(
            key not in party_ids
            and (
                (
                    key == ("p2-business", "B-002")
                    and p["form"] == "partnership"
                    and p["district"] == src["places"]["ST-0325"]["district_code"]
                )
                or (
                    key[0] == "exercise"
                    and key[1].startswith("PARTY-")
                    and p["form"] == "individual"
                )
            ),
            "producer identity",
        )
        party_ids.add(key)
        producers.append(
            dict(
                producerId=pid,
                partyAuthority=key[0],
                partyKey=key[1],
                form=p["form"],
                district=p["district"],
                validFrom=p["since"],
                sourceRecorded=p["recorded"],
            )
        )
    dimensions = {}
    for field, p in plots.items():
        dates(p, "observed")
        g = src["land"][field]
        require(
            g["candidate"] == "1"
            and not g["flags"]
            and g["parcel_id"] == field
            and g["district_code"] == "XS-0202",
            f"unresolved outline {field}",
        )
        area = int(Decimal(g["area_ha"]) * 10000)
        require(area > 0 and p["kind"] in {"paddy", "non-paddy"}, "plot kind or extent")
        dimensions[field] = area
        parcels.append(
            dict(
                fieldId=field,
                geometryEdition="2026.8-G2",
                landClass=p["kind"],
                areaM2=area,
                commune=g["commune_code"],
                district=g["district_code"],
                observedOn=p["observed"],
                sourceRecorded=p["recorded"],
            )
        )
    for key, c in src["claims"].items():
        dates(c, "since")
        field, prod = c["field"], c["producer"]
        require(
            prod in people and people[prod]["party_authority"] == "exercise",
            "unknown or unlinked producer",
        )
        require(
            field in plots
            and people[prod]["district"] == src["land"][field]["district_code"],
            "unknown field or cross-district role",
        )
        require(
            people[prod]["since"] <= c["since"]
            and max(people[prod]["recorded"], plots[field]["recorded"])
            <= c["recorded"],
            "premature role dates",
        )
        require(
            c["status"] in {"disputed", "withdrawn", "recorded"}
            and c["relationship"] in {"tenant", "occupier", "customary"},
            "unknown agrarian role",
        )
        interests.append(
            dict(
                claimId=key,
                parcelId={"recordCapture": field.lower()},
                holdingId=c["holding"],
                producerAuthority="solmara-producers",
                producerId=prod,
                relationship=c["relationship"],
                standing=c["status"],
                validFrom=c["since"],
                validThrough=c["through"],
                sourceRecorded=c["recorded"],
                district=people[prod]["district"],
            )
        )
    return producers, parcels, interests, dimensions


def quantity(row, name):
    v = row[name]
    if v == "":
        return None
    require(
        v.isascii() and v.isdigit() and int(v) <= 9007199254740991, f"invalid {name}"
    )
    return int(v)


def measure(s, kind):
    prep, sown, gross, net, sample = [
        quantity(s, k)
        for k in ("prepared_m2", "sown_m2", "harvested_m2", "net_m2", "sample_kg_ha")
    ]
    require(prep is not None and sown is not None, "missing area")
    state = s["state"]
    if state == "fallow":
        require(
            prep == sown == 0 and not s["crop"] and gross is net is sample is None,
            "inconsistent fallow",
        )
    else:
        require(prep >= sown, "sown above prepared")
        require(s["crop"] in ("maize", "beans", "rice") and sown > 0, "missing crop")
        require(
            s["crop"] != "rice" or kind == "paddy", "pilot rice requires paddy land"
        )
        if state == "growing":
            require(gross is net is sample is None, "future harvest")
        else:
            require(
                gross is not None
                and (
                    (state == "partial" and 0 < gross < sown)
                    or (state == "harvested" and gross == sown)
                ),
                "invalid gross harvest",
            )
            require(net is None or 0 < net <= gross, "invalid net harvest")
            require(
                sample is None or (net is not None and s["crop"] == "rice"),
                "paddy yield needs net harvest",
            )
    return dict(
        preparedM2=prep, sownM2=sown, harvestedM2=gross, netM2=net, sampleKgHa=sample
    )


def corrections(statements):
    replaced = {}
    groups = defaultdict(list)
    for k, s in statements.items():
        dates(s, "observed")
        key = (s["field"], s["season"])
        groups[key].append(k)
        if old := s["replaces"]:
            prev = statements.get(old)
            require(
                old not in replaced
                and prev
                and (prev["field"], prev["season"]) == key
                and prev["holding"] == s["holding"]
                and prev["recorded"] < s["recorded"]
                and prev["observed"] <= s["observed"],
                "ambiguous or cross-field correction",
            )
            replaced[old] = k
    for ids in groups.values():
        require(
            len(set(ids) - replaced.keys()) == 1,
            "duplicate season requires explicit correction",
        )
    return replaced


def prepare(src, as_of=CUTOFF):
    """Filter by knowledge date, then use the observation date for operating interests."""
    require(
        date.fromisoformat(as_of).isoformat() == as_of and as_of <= CUTOFF,
        "outside snapshot",
    )
    if as_of < CUTOFF:
        src = {
            **src,
            "beans": [],
            **{
                tab: {k: r for k, r in src[tab].items() if r["recorded"] <= as_of}
                for tab in ("producers", "plots", "claims", "statements")
            },
        }
    producers, parcels, interests, areas = land_register(src)
    review, ledger, current = [], [], []
    replaced = corrections(src["statements"])
    for sid, s in src["statements"].items():
        field = s["field"]
        require(field in areas, "unknown field")
        start, end = SEASONS[s["season"]]
        require(
            start <= s["observed"] <= end
            and src["plots"][field]["recorded"] <= s["recorded"],
            "outside season dates",
        )
        require(s["water"] in {"scheme", "rainfed", "shortage"}, "unknown water report")
        m = measure(s, src["plots"][field]["kind"])
        active = [
            c
            for c in src["claims"].values()
            if c["field"] == field
            and c["status"] != "withdrawn"
            and c["since"] <= s["observed"] <= c["through"]
        ]
        operators = sorted(
            c["producer"] for c in active if c["holding"] == s["holding"]
        )
        require(len(set(operators)) == len(operators), "duplicate operating interest")
        reason = ""
        if sid in replaced:
            reason = "superseded"
        elif not operators:
            reason = "missing-role"
        elif any(
            c["holding"] != s["holding"] or c["status"] != "recorded" for c in active
        ):
            reason = "overlapping-claims"
        elif m["preparedM2"] > areas[field]:
            reason = "extent-over-parcel"
        if reason:
            review.append(
                dict(
                    statement=sid,
                    field=field,
                    season=s["season"],
                    reason=reason,
                    claims="|".join(c["claim"] for c in active),
                    prepared_m2=m["preparedM2"],
                    parcel_m2=areas[field],
                    successor=replaced.get(sid, ""),
                )
            )
            continue
        row = dict(
            statementId=sid,
            landAuthority="solmara-land",
            fieldId=field,
            holdingId=s["holding"],
            season=s["season"],
            stage=s["state"],
            district=src["land"][field]["district_code"],
            waterReport=s["water"],
            observedOn=s["observed"],
            sourceRecorded=s["recorded"],
            crop=s["crop"],
            replaces=s["replaces"],
            **m,
        )
        current.append({k: v for k, v in row.items() if v is not None and v != ""})
        gross, net, sample = m["harvestedM2"], m["netM2"], m["sampleKgHa"]
        ledger.append(
            {
                **s,
                "sown_m2": m["sownM2"],
                "operators": "|".join(operators),
                "claims": "|".join(c["claim"] for c in active),
                "area_m2": areas[field],
                "unharvested_m2": "" if gross is None else m["sownM2"] - gross,
                "estimate_kg": "" if sample is None else Decimal(net) * sample / 10000,
            }
        )
    return dict(
        native={
            "producers": {"producer": producers},
            "land": {"parcel": parcels, "interest": interests},
            "cultivation": {"statement": current},
        },
        ledger=ledger,
        review=review,
        beans=src["beans"],
        interests=list(src["claims"].values()),
    )
