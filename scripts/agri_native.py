"""Package native BReg sources with synthetic local schema and HTTP journeys."""

from pathlib import Path
import shutil
import yaml

BASE = "id.registrystack.org/formats/"
OFFICES = {"XS-0202": "marindi", "XS-0301": "lydessa"}
KEYS = {
    "parcel": "fieldId",
    "producer": "producerId",
    "interest": "claimId",
    "statement": "statementId",
}


class Standalone(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def write(path: Path, kind, schema, **fields):
    with path.open("x", encoding="utf-8") as fp:
        yaml.dump(
            {"apiVersion": BASE + schema, "kind": kind, **fields},
            fp,
            Dumper=Standalone,
            sort_keys=False,
            width=110,
            allow_unicode=True,
        )


def actor(name, district):
    office = OFFICES[district]
    return {
        "subject": "synthetic-" + office,
        "client": name + "-office",
        "roles": [name + "-registrar"],
        "claims": {"breg": {"district": district}},
        "purposes": {"breg": name + "-registration"},
    }


def check(name, kind, ident, district, request, status, **expected):
    return dict(
        id=ident,
        actor=OFFICES[district],
        recordType=kind,
        accessProfile=name + "-registrar",
        claims=dict(
            principal=actor(name, district)["subject"],
            scopes=[f"agriculture:{name}:register"],
            purpose=name + "-registration",
            directClaims=dict(district=district),
        ),
        request=request,
        expect=dict(
            outcome="success" if status < 300 else "refusal", status=status, **expected
        ),
    )


def step(ident, method, uri, office, status, fields=None, **kw):
    expect = {"status": status}
    if fields:
        expect["json"] = {"/data/domainData/" + k: v for k, v in fields.items()}
    return {
        "id": ident,
        "product": "breg",
        "as": office,
        "method": method,
        "path": uri,
        "expect": expect,
        **kw,
    }


def journeys(name, batches):
    """Resolve local references only by capturing the record created in this run."""
    schema, http = [], {}
    groups = {
        p["fieldId"].lower(): i // 3 for i, p in enumerate(batches.get("parcel", []))
    }
    for kind, batch in batches.items():
        uri = "/v1/records/" + kind + "s"
        for i, row in enumerate(batch):
            key = row[KEYS[kind]].lower()
            district = row["district"]
            office = OFFICES[district]
            data = {
                k: "{{" + v["recordCapture"] + "}}" if isinstance(v, dict) else v
                for k, v in row.items()
            }
            fields = {k: v for k, v in row.items() if not isinstance(v, dict)}
            put = "create-" + key
            read = "read-" + key
            get = dict(type="get", recordCapture=key)
            create = dict(type="create", data=row)
            schema.append(
                {
                    **check(name, kind, put, district, create, 201, fields=fields),
                    "capture": key,
                }
            )
            schema.append(check(name, kind, read, district, get, 200, fields=fields))
            parent = row["parcelId"]["recordCapture"] if kind == "interest" else key
            steps = http.setdefault(groups.get(parent, 0), [])
            steps.append(
                step(
                    put,
                    "POST",
                    uri,
                    office,
                    201,
                    headers={"Idempotency-Key": put},
                    body={"data": data},
                    capture={key: dict(type="pointer", pointer="/data/recordId")},
                )
            )
            steps.append(step(read, "GET", uri + "/{{" + key + "}}", office, 200, data))
            if i == 0:
                other = next(d for d in OFFICES if d != district)
                schema.append(
                    check(
                        name,
                        kind,
                        "outside-" + key,
                        other,
                        get,
                        404,
                        problemCode="resource.not-found",
                    )
                )
                duplicate = dict(data)
                if kind != "parcel":
                    duplicate[KEYS[kind]] = "ALT-" + row[KEYS[kind]]
                schema.append(
                    check(
                        name,
                        kind,
                        "duplicate-" + key,
                        district,
                        dict(
                            type="create",
                            data={**row, KEYS[kind]: duplicate[KEYS[kind]]},
                        ),
                        409,
                        problemCode="mutation.conflict",
                    )
                )
                steps.append(
                    step(
                        "outside-" + key,
                        "GET",
                        uri + "/{{" + key + "}}",
                        OFFICES[other],
                        404,
                    )
                )
                steps.append(
                    step(
                        "duplicate-" + key,
                        "POST",
                        uri,
                        office,
                        409,
                        headers={"Idempotency-Key": "duplicate-" + key},
                        body={"data": duplicate},
                    )
                )
    return schema, http


def build(authoring, native, out):
    out.mkdir()
    for name, batches in native.items():
        project = out / name
        (project / "tests").mkdir(parents=True)
        shutil.copyfile(
            authoring / "registries" / name / "registry.yaml", project / "registry.yaml"
        )
        role = name + "-registrar"
        write(
            project / "service.yaml",
            "RStackService",
            "rstack/service/v1alpha1",
            roles={
                role: dict(
                    actorKind="human",
                    claims=["district"],
                    accessProfiles={"breg": [role]},
                )
            },
        )
        write(
            project / "dev.yaml",
            "RStackDev",
            "rstack/dev/v1alpha1",
            issuer="https://identity.solmara.example",
            products={"breg": {"projects": {"breg": {"path": "."}}}},
            audiences={"breg": "urn:solmara:agriculture:" + name},
            people={o: actor(name, d) for d, o in OFFICES.items()},
            journeyFile="dev-journeys.yaml",
        )
        schema, http = journeys(name, batches)
        write(
            project / "tests/journeys.yaml",
            "BRegJourneys",
            "breg/journeys/v1",
            journeys=[dict(id=name + "-register", steps=schema)],
        )
        write(
            project / "dev-journeys.yaml",
            "RStackJourneys",
            "rstack/journeys/v1alpha1",
            journeys=[
                dict(id=f"{name}-register-{i + 1}", steps=steps)
                for i, steps in http.items()
            ],
        )
