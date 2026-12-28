"""Replay a fixed, fictional district exercise. All counts are household counts except slots and XSL."""

from collections import Counter

EASTMERE = "ST-0012"
OLVESSA = "ST-0909"
MEREL = "LC-040101-02"
VALINDI = "LC-040101-03"
GALORA = "LC-040105-02"
FIORETA = "LC-040105-03"
FIELD = {GALORA, FIORETA}
EVENT_LIMIT = 15_000
GRANT = 6_000
APPEALS = {"corrected", "upheld"}


def validate(spec):
    committed = spec["already_committed"]
    if type(committed) is not int or not 0 <= committed <= EVENT_LIMIT:
        raise ValueError("Check prior event commitments")
    if set(spec["communes"]) != {EASTMERE, OLVESSA, MEREL, VALINDI, *FIELD}:
        raise ValueError("Check the six stops")
    if not set(spec["declared"]) <= set(spec["communes"].values()):
        raise ValueError("Unknown declared commune")
    seen = set()
    for b in spec["batches"]:
        n, roofs = b["count"], b["roof_need"]
        if (
            type(n) is not int
            or type(roofs) is not int
            or not (n > 0 and 0 <= roofs <= n)
        ):
            raise ValueError("Check household and roof counts")
        if b["id"] in seen or not b["id"]:
            raise ValueError("Duplicate or blank batch ID")
        seen.add(b["id"])
        if any(b[key] not in spec["communes"] for key in ("home", "at")):
            raise ValueError("Unknown location")
        if b["review"] not in {"approved", "pending", "absent", *APPEALS}:
            raise ValueError("Unknown review outcome")
        if b["wallet"] not in {"none", "ready", "offline"}:
            raise ValueError("Unknown wallet status")


def decision(batch, filed, heard, declared):
    review = batch["review"]
    if not filed:
        return "late"
    if review == "absent":
        return "no_registry"
    if review == "pending" or (review in APPEALS and not heard):
        return "outstanding"
    if review == "upheld":
        return "declined"
    return "approved" if declared else "outside_declaration"


def play(spec, code):
    validate(spec)
    if len(code) != 5 or set(code) - {"0", "1"}:
        raise ValueError("Choose one option per round")
    stage, radio, village, wallet, stock = [bit == "1" for bit in code]
    depot = OLVESSA if stage else EASTMERE
    packs, kits = 60, 0 if stock else 40
    cash = min(EVENT_LIMIT - spec["already_committed"], 160 if wallet else 70)
    early = {EASTMERE, MEREL}
    later = early | {VALINDI}
    if stock:
        later.update({OLVESSA, GALORA})

    # Keep zero-valued columns in every export, even for an exhausted envelope.
    totals = Counter(
        dict.fromkeys(
            "households packs packs_unregistered packs_hosted heard appeals corrected upheld "
            "open_appeals approved outstanding no_registry declined sent hosted_paid confirmed "
            "usable_week usable neither roof_need roof_kits".split(),
            0,
        )
    )
    ledger = []
    for batch in spec["batches"]:
        n, home, at = batch["count"], batch["home"], batch["at"]
        hosted = home != at
        rural_queue = at in FIELD
        filed = radio or not rural_queue
        appeal = batch["review"] in APPEALS
        heard = filed and appeal and village == rural_queue
        declared = spec["communes"][home] in spec["declared"]
        outcome = decision(batch, filed, heard, declared)

        # The same fictional queue order applies to every replay. Never infer
        # channel access or entitlements from a stop's route or signal screen.
        food = min(n, packs) if at == depot else 0
        packs -= food
        roofs = min(batch["roof_need"], kits) if rural_queue else 0
        kits -= roofs
        reachable = batch["wallet"] != "none" if wallet else at == EASTMERE
        sent = min(n, cash) if outcome == "approved" and reachable else 0
        cash -= sent
        confirmed = sent if not wallet or batch["wallet"] == "ready" else 0
        week = confirmed if at in early else 0
        # Independent follow-up confirms every transfer by day 21. Stocked
        # shops are assumed to accept the selected channel at both dates.
        usable = sent if at in later else 0
        # Same queue order for both channels within a group.
        neither = n - max(food, usable)
        ledger.append(
            dict(
                id=batch["id"],
                filed_day=3 if filed else 10,
                decision=outcome,
                appeal_heard=heard,
                packs=food,
                sent=sent,
                confirmed=confirmed,
                usable_week=week,
                usable=usable,
                neither=neither,
                roof_kits=roofs,
            )
        )
        totals["households"] += n
        totals["packs"] += food
        totals["packs_unregistered"] += food if batch["review"] == "absent" else 0
        totals["packs_hosted"] += food if hosted else 0
        totals["heard"] += n if filed else 0
        totals["appeals"] += n if appeal else 0
        if heard:
            totals[batch["review"]] += n
        if outcome == "late" and batch["review"] == "absent":
            # By closeout the registry gap is known, even for a late file.
            totals["no_registry"] += n
        elif outcome in ("late", "outside_declaration"):
            totals["outstanding"] += n
        else:
            totals[outcome] += n
        totals["sent"] += sent
        totals["hosted_paid"] += sent if hosted else 0
        totals["confirmed"] += confirmed
        totals["usable_week"] += week
        totals["usable"] += usable
        totals["neither"] += neither
        totals["roof_need"] += batch["roof_need"]
        totals["roof_kits"] += roofs
    totals["clinic_slots"] = 12 if radio else 36
    totals["open_appeals"] = totals["appeals"] - totals["corrected"] - totals["upheld"]
    totals["waiting"] = totals["approved"] - totals["sent"]
    totals["xsl"] = totals["sent"] * GRANT
    return dict(run=code, totals=dict(totals), ledger=ledger)
