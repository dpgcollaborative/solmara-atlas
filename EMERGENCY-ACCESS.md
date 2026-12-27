# When a service is still out of reach

[Open the offline exercise](emergency/index.html#cyclone/access) · [Compare 64 journeys](data/emergency/access.csv) · [Inspect queries and legs](data/emergency/access.json) · [Facilitator guide](EMERGENCY.md)

**Check the [revised cyclone walks](data/baseline-options/index.html#walk) before using R1 times.** The exercise retains all 64 original comparisons. Q1 tests both directions against local links across all 415 places. Of 24 original timed trips, 20 retain an itinerary. Two walking trips now take a different approach. Four wheelchair trips have no route through Merel. The page and exports flag those six original comparisons. See the [timing table](data/baseline-options/routes/journeys.csv).

Switch to **[Affordability](emergency/index.html#cyclone/costs)** to price a full visit and a return under four example budgets. The [cost guide](EMERGENCY-COSTS.md) explains when the K1 model allows an overnight stay and why an incomplete journey has no total price.

Choose **Service access** in any exercise. The four cards compare a starting condition, a disruption and two independent responses. Select a card to inspect the stop connection, the full trip, opening hours and the return test. Change the travel profile, then change the departure or walking limit. The page keeps your five decisions while you switch views in the same incident.

Ask the group to predict which change will help before revealing the next comparison. The trip starts from an illustrative residential door. No household or traveller in the incident is assigned to it. All times and interventions are fictional.

## Four short demonstrations

### [Cyclone · The clinic closes at 16:00](emergency/index.html#cyclone/access)

Select **Walking** and leave Fioreta at 12:45. The reference storm gives an arrival at 15:40. That leaves less than half an hour. The stronger storm removes the connection. Improving paths at the two ends still leaves the crossings closed. Clearing one crossing after a hypothetical inspection gives an original R1 arrival of 16:26. R1 ignores a walking barrier on Island Road. The revised approach reaches the door at 16:25, after closing. Move departure to **11:00**. The revised walk arrives at 14:40. The earlier R1 comparison gives 14:41.

Use **Review both runs** to compare the generator at the clinic with the radio room. Powering the clinic preserves 36 appointment slots against 12. The radio brings 285 files in by day three against 221. Ask who could actually use an appointment, and which people still need contact.

The exercise applies the [C3 combined inspection rule](CLIMATE.md) at reference rainfall and at 14% more rain. It closes all public links incident on crossings flagged `all` under both drainage assumptions. Seven crossings affect 14 links in the reference case. Eleven affect 22 under the stronger storm. The detour releases only `TC-TN-47066619_-49184198` and its two links. Both ferries remain suspended in storm weather. These flags establish neither damage nor clearance. The trip ends at **Eastmere Health Centre HF-005**. The story's separate hospital measure starts at a public stop.

### [Drought · Who can attend a market briefing?](emergency/index.html#drought/access)

Try the **15:00** walking example from Galel. With scheduled transport the arrival is 16:49, just before closing at 17:00. With no affordable ride the arrival is 17:11. Now choose **Wheelchair** and **07:00**. Restoring transport alone leaves the entrance blocked. Local work at both ends, including the market kerb, permits a modelled arrival at 09:44 without the ride. The journey still needs help and regional access remains unverified.

The resident table applies one hypothetical wheelchair profile to all 866 Galel residents. Under the local proposals 771 shift from blocked to unverified. The remaining 95 still face a barrier. This says nothing about how many residents use wheelchairs.

The market briefing is a new hypothetical use of **MK-001**, south door `D-0516-10948`. The ATM uses another entrance. In the [drought exercise](EMERGENCY-DROUGHT.md), seed pickup moves between Odrena and Galel. Changing the route mode tests the reported ride constraint. It neither prices fares nor assumes the drought destroyed a road. Compare 10100 with 10110. Timely collection rises from 22 to 24 households, while timely collection by tenants rises from zero to 14. Ask who is displaced by the move.

### [Ash · A crossing without a return](emergency/index.html#ash/access)

Keep dry conditions. Suspending **FR-02** removes the only crossing in both directions. Local works cannot replace a sailing. Select **Resume sailings**. With a 05:30 departure, the walking example reaches the Carrowen Harbour bank at 12:39 and can get home at 18:00 after a hypothetical 30-minute stop. At **10:00** the next sailing brings the traveller to the branch at 19:39, after closing, with no same-day return. Try **Wheelchair**. Even a resumed service leaves the approach from the example home blocked.

This tests a return to the ordinary timetable. The [ash exercise](EMERGENCY-ASH.md) instead clears a cargo run and limited passenger trips. Compare 01000 and 01100. Both carry 58 people on day six. Transfer equipment leaves five assisted pairs waiting instead of 13, at a cost of one relief day. Neither a seat nor a bank arrival establishes cash availability, eligibility or a withdrawal.

### [Landslide · A trail, a hall and an opening decision](emergency/index.html#slope/access)

The displaced families in [the exercise](EMERGENCY-SLOPE.md) have already left Orvan. Test a separate later arrival. Close the trail link `NE-1ff0c6efe6cacdcb` in both directions. This is an invented disruption. Reopening it restores a connection between stops. The eight-hour continuous walking limit still yields no itinerary. Under the **10-hour** sensitivity the walking example reaches the hall at 15:13, with no same-day return. The extended limit exposes the burden of the journey. It is not a recommendation.

At the harbour, compare the independent storm sensitivity below the map. From `D-0271-08149` the wheelchair trip goes from blocked to just under 26 minutes with drainage. These are harbour residents under storm conditions, separate from the Orvan trip in rain. **SC-006** uses hall door `D-0271-07654X`. Only night-one choice B opens it for three households for four nights. Choice A instead opens Vesca's hall for seven nights. No precise Vesca hall door is available.

## Read the comparisons

| Question | Source and unit | What remains unknown |
| --- | --- | --- |
| Can someone leave a door and reach the right entrance? | [M2](MOBILITY-NATIONAL.md) tests local links, profile and direction. Local works apply the existing proposals at both ends. | Whether anyone can provide help or whether the route is safe. |
| Do the stops connect? | [J1](SERVICE-JOURNEYS.md) gives a stop map using fixed mixed or walking costs and the specified closures. Dashed lines show inactive paths. | Scheduled departures and the two door legs. Never add these minutes to R1. |
| Can someone arrive and return that day? | [R1](REGIONAL-ACCESS.md) applies its transport timetable, mobility rules and local legs on an illustrative Tuesday. | Seats, real boarding conditions, queues, service delivered and the ability to sustain the journey. |
| How many people encounter a barrier under this profile? | J1 resident weights use one place, profile and weather under mixed transport, without the additional exercise closures. | Prevalence, demand, individual trips and population effects of the new closures. |
| What did the team decide? | The two five-digit codes differ at one decision. After the debrief the comparison uses your own run. Before play, it uses a worked example. | The route comparison never rewrites the incident ledger, approvals or receipts. |

**No connection** means the physical network has no through link for these settings. **Local barrier** means a door leg fails. **No itinerary** means the model found no trip within its time and transfer rules. A timed cross-settlement route retains **Access unverified**. Arrival within hours is separate from having enough time to finish a 30-minute stop. The return test starts 30 minutes after arrival even when the service is shut. It models transport only.

## Reuse the data

- Join the [catalogue](data/emergency/catalog.json) exercise key to `cases` in [access.json](data/emergency/access.json). The `parents` object pins the source manifests. `decision` is a zero-based index into the incident rounds. Use `run` as five characters, replacing just that digit with 0 or 1 for the worked pair.
- The [flat table](data/emergency/access.csv) has one row per `exercise, stage, profile, variant`. The four stages are `before`, `shock`, `works` and `response`. Compare each intervention against `shock`. They are alternatives. `base` and `alt` vary departure, or the continuous regional walking limit in Orvan. A pipe separates closure IDs.
- `seconds` and `return_seconds` are durations. `arrival_s` and `return_arrival_s` count seconds from local midnight. Empty durations mean no trip. A missing return test follows a failed outward trip. `window` tests arrival. `stop_window` replaces `in_session` with `fits` or `short` for the assumed stop. Times on screen round down to whole minutes.
- `stages.*.regional.edges` lists ordered J1 edge IDs. Join to `map.edges` for projected polylines rounded to metres, EPSG:32744. These are stored in source orientation. R1 trips supply an ordered leg list with waiting included once. The harbour's four separate local tests live under `slope.host` and are outside the 64-row table.
- **Save access comparison** downloads the current settings, both exercise runs, all the selected incident's travel variants and their source identifiers. The original **Save comparison** remains the ledger export.

## Reproduce a journey

These bookmarks open the companion studies when the full Atlas is present. They show the same origins and entrances with their own model settings.

| Question | Where to inspect it |
| --- | --- |
| Can the traveller leave the example home on Pyr? | [Inspect the wheelchair approach in M2](data/mobility-national/index.html#ST-0739/D-0739-16145/0/chair/dry/0/0). Look for private steps before the public path. |
| What changes at the market entrance? | [Compare the Galel trip in J1](data/service-journeys/index.html#LC-020207-02/D-020207-02-100439/MK-001/chair/dry/mixed/1/0/2/07:00). Inspect the last leg under both layouts. |
| Which door is the hall? | [Inspect the harbour journey in J1](data/service-journeys/index.html#ST-0271/D-0271-08149/SC-006/chair/storm/mixed/1/0/2/06:00). Toggle the drainage proposal. |
| Where does the regional walking constraint bind? | [Trace the extended Orvan search in R1](data/regional-access/index.html#place=ST-0904&door=D-0904-100702&site=SC-006&profile=walk&weather=rain&departure=06%3A00&day=2&walkLimit=600). Compare the first regional leg with eight hours. |

From the atlas root, try the same door and change one query option. The [regional explorer](data/regional-access/index.html#place=ST-0739&door=D-0739-16145&site=BK-006&profile=walk&departure=10%3A00&day=2) supports individual line closures. Use the runner for road closures or multiple IDs.

```sh
mise exec -- node data/regional-access/query.cjs '{"place":"ST-0739","door":"D-0739-16145","site":"BK-006","profile":"walk","day":2,"departure":"10:00","closed":["FR-02"]}'
```

To replay any row, take its stage's `query` from the JSON, add `profile` and apply the case's `alt` fields for the alternate variant. To verify all 64 queries, the four harbour checks and the portable copy, run

```sh
mise exec -- uv run --no-project python -B scripts/emergency_access.py --check
mise exec -- uv run --no-project python -B scripts/emergency_build.py --check
```

Omit `--check` in that order to refresh from the pinned editions. The first step needs the full data packages and Node. The second uses the saved snapshot and G2. A copied HTML file works offline by itself.

With all three companion studies installed, set `SOLMARA_ACCESS_LINKS=1` for the [browser check](EMERGENCY.md#rebuild-and-verify) to exercise these bookmarks too. See the [regional transport sources](REGIONAL-ACCESS-SOURCES.md) for the research behind the timetable assumptions.
