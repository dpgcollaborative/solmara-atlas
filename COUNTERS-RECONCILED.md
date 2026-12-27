# Which civil counters need a call before the trip?

In the rainy scenario, settlements accounting for **1,055 annual births** have a route of an hour or less only to counters with unknown hours. Confirm the opening arrangements at these offices before planning appointments. The directory lists a registrar at each of the 22 permanent counters. Eleven have illustrative schedules, and eleven have no recorded hours. None of the schedules establishes who is on duty.

## What changes if the walk from the stop takes longer?

Choose one row in [totals.csv](data/reconciled/counters/totals.csv). Each row divides the **same 23,728 estimated annual births** by conditions at the family's settlement centre, using the 2026.8-P2 allocation on G2. The exercise does not assign a birth to a hospital or count requests for service.

| Mixed travel scenario | At least one counter with illustrative hours within 60 min | Only unknown hours within 60 min | More than 60 min | No route |
| --- | ---: | ---: | ---: | ---: |
| Dry | 18,946 | 1,210 | 3,572 | 0 |
| Rainy | 16,248 | 1,055 | 6,425 | 0 |
| Rainy, 15 extra minutes at unmapped destinations | 16,248 | 568 | 6,912 | 0 |
| Rainy, both ferries suspended | 16,248 | 1,055 | 6,017 | 408 |

With the extra walk, **487** births move from the second column of results to the third. With the ferries suspended, the **408** births on Pyr and Nor move from a long trip to no route. Visiting intake remains a separate [outreach exercise](CIVIL-RECONCILED.md).

In [places.csv](data/reconciled/counters/places.csv), select one `scenario` and one `case` before grouping by district. Use `births` as the weight. The `official` case compares G2 travel times between stops serving permanent offices. The `plus15` case adds 15 minutes at each destination represented by a settlement stop before choosing a counter. `no_ferry` uses rainy times with both ferry edges removed. Regional travel includes the G2 waits. Home approaches, actual departures and appointment availability remain unknown.

The closest office and the closest one with a schedule can differ. In Varen (`ST-0014`), the nearest office, `CR-008`, shares the settlement stop. Zero minutes leaves the local leg unresolved. Its opening hours are unknown. In rain, `PS-002` in Marindi is about 15.5 minutes from that stop and has illustrative hours. The row therefore counts in `illustrative_within60`. Consult `illustrative_within60_id` for that option. A blank travel time means no matching route.

## Who might receive a notification from Marindi District Hospital?

In [notifications.csv](data/reconciled/counters/notifications.csv), select `origin_id=HF-002`, `scenario=rainy_mixed` and `case=official`. The [staff directory](data/reconciled/directory/staff.csv) identifies hospital clerk `STF-62` and registrar `STF-24` at the closest counter, `PS-002`. The mixed route between their stops takes about 3.3 minutes. The fastest alternative in another settlement is Varen, about 15.6 minutes away. Confirm its hours before relying on it.

The 14 hospitals and ten health centres listing birth notification in the [service register](data/reconciled/directory/sites.csv) have `basis=service`. A separate row for `HC-001` records midwife `STF-69`'s home-birth notification role. The route starts at her workplace. A blank `notifier_id` means the roster does not identify a corresponding notification clerk. These routes describe possible contacts. They establish no reporting agreement, jurisdiction, electronic connection or required family trip. A backup in another settlement can still depend on the same road or ferry.

## What remains historical?

The [I1 public service study](INFRASTRUCTURE-PUBLIC.md) compares two hypothetical layouts. Its site eligibility rules screen possible locations for infrastructure. They do not determine a person's eligibility. P1 birth and adult weights informed the civil and ID placements. The I1 notification table uses hypothetical hospitals and offices. The old appointment allocation assumes each birth generates one request and reserves six slots per staffed day at every civil office. Transferring those slots to the eleven newly identified counters would invent capacity. The current comparison leaves that question open. For resident-weighted journeys starting at home, use the [area queries](RECONCILED-QUERY.md).

## Reproduce the comparison

After building the P2 registration tables and combined directory in a fresh reconciliation stage, run the following commands from the Atlas source root. The builder creates only `counters/` and refuses to replace it.

```sh
mise exec -- uv run --no-project python -B scripts/reconcile_counters.py data "$STAGE"
SOLMARA_RECONCILED="$STAGE" mise exec -- uv run --no-project python -B tests/reconcile_counters.py
```
