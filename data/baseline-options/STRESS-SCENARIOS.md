# When demand arrives together

Use the `stress` folder of the baseline options package to compare three separate exercises. Each holds its source population or departure stops fixed. The payment sample, clinic travellers and seasonal flags have different denominators. No person-level link is assumed between them.

## Which payment constraint binds?

In the I1 rainy example, 15,661 households have already received a compatible wallet credit worth 600 XSL. Of those, 3,094 cannot get to a qualifying agent inside an hour. At the nearest qualifying till, 8,368 collect, 4,180 run out of time and 19 find no cash. The 635 tills still hold 6,872 payments.

**At most 456 more households can collect by adding staff time alone** while keeping the same agent, cash and existing bookings. At each till take the smaller of the remaining stock and the queue, then sum across tills. The other 3,724 queue entries lack cash at that particular location once successful bookings are protected. Unlimited stock with the original hours and four-minute slots would add just 19 collections. These are separate bounds. The extra stock calculation disregards the cash budget and makes no claim that a delivery is feasible.

The two-morning I1 trial with the same local cash allocation pays 8,824. Its remaining queue of 1,079 has no spare units at those tills. It requires another staffed morning and changes the appointment days. Matching the bound in total does not imply the same recipients.

### Try reserving a second stop

Keep every first booking. Once the last initial arrival is possible at 09:59, process denials in original arrival order. If the household opts in and both agents participate, reserve the nearest feasible slot at another wallet agent in the same settlement. Start after the message delay, extra walk and existing reservations. Finish by 11:00. No agent transfers money to another till.

| Morning strategy, draw 2026 | Equal stock | Regional forecast | Local forecast |
|---|---:|---:|---:|
| Original attempt only | 6,607 | 6,422 | 8,368 |
| Extra walk up to five minutes | 7,343 | 6,908 | 8,664 |
| Extra walk up to ten minutes | 8,287 | 7,645 | 9,182 |
| Ten minutes with 30 minutes of coordination | 7,559 | 7,322 | 8,963 |
| Ten minutes with 50% household opt-in | 7,777 | 7,383 | 9,001 |
| Ten minutes, 15 minutes of coordination, 50% opt-in and 50% agent participation | 6,972 | 6,705 | 8,559 |

With full cooperation and no delay, the ten-minute option adds 775 to 828 local-plan collections across the nine draws. In the last row it adds only 191 in the example draw, less than the second morning. Check agents’ authority to reserve a withdrawal, information sharing, staff availability and customers’ willingness to travel again before preferring either option.

The replay uses I1's P1 household frame, excluding scripted families. It keeps the initial travel screen, dry stock plans, draw order and four-minute appointments. `flat`, `planned` and `local` correspond to the three columns. The traveller can take the faster of the regional G2 journey and a same-settlement M2 route. A second walk uses M2 phases 0 and 1, public lanes and only the private approaches at its endpoints. Trips use 2 km/h and round the added time up to whole minutes. This tests distance, leaving steps, uncertain widths, individual mobility, extra cost and the trip home unresolved.

Percentages are hypothetical probabilities. The draw uses Python's random generator with the I1 seed plus 10,000, one integer from 0 to 99 per sample entry, then one per agent in ID order. A value below the percentage qualifies. The same choices apply across matched alternatives. A reservation assumes the agent can honour the wallet and the household arrives as agreed.

* `tills.csv` shows the cash and staff bounds by local-plan agent and morning schedule. `payments.csv` gives 54 original runs and their five alternatives. `paid`, `queue` and `empty` are initial outcomes. `extra` is the number of reservations and `final_paid` includes them. Add `final_remaining` to check the 15,240-unit budget.
* For a second attempt, read `not_offered`, `refused`, `sender_out`, `no_destination`, `offline`, `receiver_out`, `no_stock`, `no_slot` and `extra` as mutually exclusive outcomes. The first three cover policy, household and sending agent. The rest report the furthest stage reached by any candidate. A walk beyond the cap counts as no qualifying destination.
* `referrals.csv` groups the local-plan ten-minute reservations by agent pair for draw 2026. `last_finish` is minutes after midnight. Check each destination's received bookings against its remaining cash in `tills.csv`.

### A shared signal loss

The `signal` comparison removes 61 agents before route selection under I1's stronger-outdoor-signal rule. With local stock it pays 7,197 initially or 8,089 including the ten-minute reservations.

Now assume an unexpected failure **after travel decisions**, lasting the entire morning. Each settlement uses its sampled G2 radio site as a single shared dependency. All agents in affected settlements lose transaction service together. Existing orders elsewhere stand. A same-town referral cannot escape this failure. This assumption permits a direct count of lost bookings without recalculating other queues.

In ordinary rain, losing the group associated with M-ST-0649 puts 1,982 initial payments at risk, compared with 44 at the busiest individual till in that group. Including referrals, 2,325 of 9,182 collections would be lost. Combining the stronger-signal screen and this outage leaves 5,889 of 8,089. These counts describe the agents’ locations, even when customers come from elsewhere.

`outages.csv` tests one of 24 groups at a time under each of two sampling resolutions and both routing screens. `blocked_attempts` includes customers who would have failed anyway. Only lost payments count against the successful total. `signal_places.csv` gives the ordinary rainy local case. Across the two resolutions, 45 settlements change sampled sites. The broader G2 uncertainty flag covers 94 places with 174,504 residents and 732 initial payments at local agents. Uncertainty alone never disables a shop. Actual indoor service, base-station attachment, network redundancy, handset coverage, power and outage probabilities remain unknown.

## Count all clinic attempts

K1 holds one chosen clinic fixed per departure stop. With 600 XSL available and no support, the following two failure types are disjoint.

| Weather | All stops | Incomplete trip | Completed with initial cash gap | Either failure |
|---|---:|---:|---:|---:|
| Dry | 415 | 27 | 8 | 35 |
| Rain | 415 | 64 | 4 | 68 |

Five of the eight dry cash-gap trips become incomplete in rain. Three still have a cash gap and one other completed trip develops one. The smaller number of gaps therefore conceals worse overall access. A full fare waiver removes the initial gaps at this cash balance, leaving the incomplete trips. A later refund cannot fund the initial payment.

`clinic.csv` compares cash balances from 300 to 900 in steps of 150 with no support, a fare waiver, refund, host room or paid leave. `clinic_pairs.csv` tracks changes at matching stops. A complete journey passes this narrow screen if its peak upfront need fits the balance. Incomplete journeys retain unknown cost. The exercise gives equal weight to all stops. It excludes the home-to-stop leg and establishes neither household affordability nor a population rate.

## How large could a seasonal reserve need to be?

Flag the nine driest May to October totals at each place in C3's 1981 to 2024 histories. Break ties in favour of earlier years. Keep the 2026 settlement population fixed. The 415 places contribute exactly 3,735 flagged place-years and 11,863,800 resident-years under every timing assumption. These are hypothetical support triggers, separate from the emergency exercise.

| Shared timing | Peak residents, median across trials | Median years over half the population |
|---|---:|---:|
| C3 as supplied, single history | 1,318,200 | 9 |
| Keep six districts aligned and shift the rest | 987,572 | 7 |
| Shift each province together | 995,653 | 5 |
| Shift each district separately | 731,400 | 1 |

All places trigger together in 1986, 1992, 2009, 2010 and 2013 in the supplied histories. None trigger in 30 years. Dividing each place's seasonal total by its own mean and subtracting one gives a median pairwise correlation of 0.968. The leading singular component explains 96.10% of the squared variation. Distinct local rainfall means can coexist with strong agreement about which years are dry.

For each alternative, rotate whole 44-year histories by integer offsets with wraparound. This preserves the local sequence on a circle and keeps places in each group together. Independent shifts weaken shared timing across groups. The partially aligned case fixes six randomly selected districts at zero shift in every draw. Remaining districts can also draw zero. The district and partial comparisons share the same underlying offsets.

`dry_years.csv` and `dry_flags.csv` give original totals and flagged place-years. `rotations.csv` supplies 1,000 draws per alternative. Apply its offsets in the `group_order` in `summary.json` by adding the offset to the zero-based year index modulo 44. NumPy's default generator uses seed 2026 for offsets and 2027 for selecting aligned districts. The district-only peak spans roughly 599,269 to 908,513 residents between its fifth and 95th percentiles. These percentiles describe constructed stress cases. No timing alternative has been independently validated as an island climate or a forecast. A reserve sized to the district-only median would leave 586,800 people beyond that capacity at the supplied peak.

## Reproduce

Use the Atlas GIS Python environment. Supply a working folder without an existing `stress` subdirectory.

```sh
python -B scripts/baseline_stress.py data OUTPUT_FOLDER
python -B tests/baseline_stress.py
```

The builder verifies the G2, P1, I1, K1 and M2 parent manifests and consumed files, including C3 within G2. It leaves them unchanged and records the seals alongside the comparisons in `summary.json`.
