# Can a nearby cash-out trip stay on the lane?

**Try Marindi door `D-0516-10022`.** The nearest same-settlement wallet agent in this scenario is `I1-MM-0202-006` at 28 Cedar Grove. Its modelled walk is 147 m, about three minutes at the dry comparison speed. Sending both entrances to the regional road first can miss a shorter route on shared lanes.

Use the [local alternatives](local/nearest.csv.gz) alongside the regional routes. Keep the faster eligible trip for each entrance in the same scenario. If there is no matching local row, keep the regional result. Someone in a place without a participating shop may still reach one elsewhere.

| Local alternative | Eligible sites | Settlements | Occupied entrances with a local route | Of which at the same door |
| --- | ---: | ---: | ---: | ---: |
| `cash` · any site marked for cash-out | 1,141 | 77 | 149,305 | 992 |
| `wallet` · cash-out at a mobile money agent | 635 | 77 | 149,305 | 633 |
| `signal_loss` · wallet restricted to the stronger outdoor signal category | 574 | 39 | 127,273 | 572 |

The three rows overlap. These are door counts among **251,817 occupied entrances**. To count residents or households, join to P1 on `door_id` and weight once within a single scenario. Wallet cash-out excludes the agent offering transfers and cash-in only. A signal screen cannot establish indoor coverage or whether a shop can complete a transaction.

## What the distance means

- The M2 walking model (`MOBILITY-NATIONAL.md` in the Atlas source) supplies the existing layout, phases 0 and 1. Each settlement has its own node numbers. Paths may follow a regional link within a local map. No transfer between maps or boarding a ferry is allowed. A shared lane can connect two entrances before either reaches a trunk road.
- A private approach can only start or end a trip. Collapse every segment tagged with a registered door or `ENTRY:` plus its ID into the door-to-gate distance. Trace from the registered node regardless of direction. Raised flights can run from gate to door, while S1 approaches run from door to gate. Leave private segments out of the shared graph. Where a home and a shop share the same entrance, the model records zero outdoor travel. It omits corridors and movement inside the building.
- Start a shortest-path search at every eligible shop gate with the shop's own approach cost. Walk shared links in either direction and add the origin's private length once. Keep the lowest site ID on exact distance ties. The search sums integer units of 0.00001 m to match M2's stored lengths. That precision is for reproducibility only.
- For the regional speed comparison, divide metres by 50 for dry minutes or by 33⅓ for rainy minutes. These constant 3 and 2 km/h speeds do not apply the M2 mobility profiles. Mapped stair lengths include rise. There is no test here of unassisted passage, width, wet-season closures, step heights, bridge decks, opening hours, liquidity, queues or payment eligibility. In particular, the 18 Marindi entrances near bridge approaches retain M2's width uncertainty.

## Rebuild and check

Use a staging folder containing the I1 `sites.csv` and no `local/` subfolder. The builder (`scripts/infrastructure_local.py` in the Atlas source) verifies the G2 and M2 manifest digests, parent identities and checksums of consumed files. It reconciles every occupied M2 entrance to the P1 door, place, building and weights. The [summary](local/summary.json) records the input digests. The checks (`tests/infrastructure_local.py` in the Atlas source) cover private branches, ties, reversed entries, unreachable homes, destination eligibility and the national door totals.

```sh
mise exec -- uv run --no-project python -B scripts/infrastructure_local.py "$STAGE"
mise exec -- uv run --no-project python -B tests/infrastructure_local.py "$STAGE"
```
