# Solmara · Service journeys

[Open the offline map](data/service-journeys/index.html) · [Browse destinations](data/service-journeys/destinations.csv) · [Load points in GIS](data/service-journeys/destinations.geojson) · [Compare national results](data/service-journeys/national.csv)

**2026.8-J1** connects 252,263 registered doors across 415 fictional settlements to health centres, cash withdrawal points, markets and shelters. It uses the G2 geography and M2 paths. Keep the extracted folder together and open `index.html` in a recent browser. No server or network connection is required.

## Five journeys to try

Choose **Explore a journey** or open a link below. Select each leg below the map, then **Inspect trip** to see steps, barriers, waits and link IDs. Use **Reverse trip** to test the opposite direction. The address bar remembers the trip.

| Journey | What to try |
|---|---|
| [4 Orchard Lane to Marindi Market Hall](data/service-journeys/index.html#ST-0516/D-0516-10584/MK-001/chair/dry/mixed/1/0/2/09:00) | Compare **Today** and **Proposal**. The wheelchair trip changes from blocked to 705 m in about 12½ minutes with help. The separate playable walk starts at a meeting point. |
| [Cash at the market](data/service-journeys/index.html#ST-0516/D-0516-10584/AT-002/chair/dry/mixed/1/0/2/09:00) | The ATM uses the east entrance. Improvements to the south market entrance need not help someone trying to withdraw cash. Try departing after the stalls close. |
| [Pyr Village to Marindi Community Health Centre](data/service-journeys/index.html#ST-0739/D-0739-16145/HC-001/walk/dry/mixed/1/0/2/09:00) | Leaving at 09:00 on Tuesday gives an indicative arrival around 17:47, after the assumed clinic session. Change to storm or walking only. The ferry connection disappears. |
| [Carrowen Harbour shelter](data/service-journeys/index.html#ST-0271/D-0271-08149/SC-006/walk/rain/mixed/1/0/2/09:00) | The route leads to the school's separate hall entrance. A usable path does not tell us whether the hall has been activated. |
| [Orvan temporary site](data/service-journeys/index.html#ST-0904/D-0904-100702/SITE-ST-0904/walk/rain/mixed/1/0/2/09:00) | Inspect the final leg. The exercise path adds about 23 m beyond the junction. Its travel time and accessibility are unknown. |

## Which destinations count?

The **G2 named** inventory contains 14 destinations matched to specific A4 entrances by service, settlement and purpose. These are fictional authored records. The national tables use only these records.

| Role | Destination IDs | Interpretation |
|---|---|---|
| Health centre | HC-001, HC-002, HF-005, HF-006, HF-007, HF-009, HF-013 | Outpatient centres. Hospitals and nursing stations are separate kinds of service. |
| Cash withdrawal | AT-001, AT-002, MM-001, MM-002, BK-006 | Two ATMs, two agents and one branch explicitly offering withdrawals. A bank location alone cannot establish payout service. Check payment method, cash, account requirements, connectivity and staffing separately. |
| Market | MK-001 | South door D-0516-10948. The co-located ATM uses D-0516-10948X. |
| Shelter | SC-006 | Hall door D-0271-07654X during an alert. School hours and school capacity do not transfer. Emergency exercise decisions about activation and duration stay in their own scenarios. |

**Scenarios** adds 1,283 choices. The combined 1,297 records represent offers and roles. Several can share a building or a door.

- The I1 infrastructure exercise places 633 agent, 396 ATM and 107 branch withdrawal offers at existing host doors. These are hypotheses. It also provides 95 health centre and 43 market locations at settlement level. For these, the stop is a proxy and the final journey is incomplete.
- Nine H3 temporary sites have exercise paths. Each joins a shared M2 lane or path at its nearer endpoint, follows that link to the join and continues along the mapped aisle. The connection excludes private spurs, stairs and bridge links. The junction is distinct from a registered door. The GeoJSON places the point at the end of the aisle. Initial and recovery pad counts describe different stages. No household assignments, capacity, opening dates or safety assessments follow from them.

## Reading a result

**Today** uses M2's baseline. **Proposal** applies the M2 local exercise at both ends where relevant. It does not install the services in the scenario inventory. Local routing prefers the least restrictive available access category, then the shortest travel time in that category. Grades, steps, surfaces, assistance and weather can change the result by direction.

Within a settlement the model routes directly. Between settlements it uses a local leg to the G2 stop, the public regional network, then a local leg from the destination stop. Stops are interchange points. Going via them can involve backtracking. The regional leg uses G2 walking or mixed costs, including modelled ferry waits. The eight mobility profiles affect local legs only. Storm uses rainy regional land costs and suspends both ferries.

| Code | Reading |
|---|---|
| `accessible` | No help required under the chosen local assumptions. This cannot certify access. |
| `assistance` | At least one link requires help. Availability of help is unverified. |
| `unknown` | Some evidence is missing. All connected regional legs have unverified accessibility, including transfers and boarding. A duration, where available, is indicative. |
| `blocked` | A local barrier prevents a complete trip. Any displayed trace illustrates the barrier. |
| `disconnected` | No regional connection for this mode, weather or closure. This takes precedence over local barriers. |

Arrival checks use illustrative I1 hours at the destination, Monday = 1, with closing time excluded. The Carrowen branch may open early on ferry days. Early arrival there remains uncertain. Long trips assume continuous travel through the night. There is no timetable, queue, appointment, service duration, overnight rest or automatic wait for opening. A return trip uses the departure time you set. Never use this fictional study to direct an evacuation or decide eligibility.

## Compare population access

Choose **Compare population access** for a named service. Each row tests one hypothetical travel profile for every resident. Counts use the M2 door weights once, preserving 313,233 households and 1,318,200 residents. They do not measure disability prevalence, service demand, trips or people served. Do not add destinations, scenarios or the separate weighted national origins together.

- [Local results](data/service-journeys/local.csv) contain 672 outbound combinations of 14 doors, eight profiles, three weather conditions and two layouts. Stop results describe the last local leg for callers from elsewhere.
- [National results](data/service-journeys/national.csv) add the two regional modes for 1,344 comparisons. [Origin breakdown](data/service-journeys/places.csv.gz) contains 557,760 rows. Group by site, profile, weather, mode and proposal to reproduce the national totals.
- The 30 and 60 minute columns include local journeys with assistance. The shorter group is included in the longer one. Neither adds residents to the five status columns. There is no national claim about reaching the nearest service within an hour.

For example, the dry wheelchair exercise for MK-001 starts with all 62,800 Marindi residents facing a barrier. Under the proposal, 25,845 have a modelled route without help, 27,322 need assistance, 1,587 remain uncertain and 8,046 remain blocked. Of the first two groups, 29,120 reach the door within 30 minutes.

## Reproduce a route

The map needs no installation. The optional Python runner uses Python 3.11 or later with NumPy, SciPy and pyproj. From the extracted folder, run

```sh
python3 -B simulation/service_journey.py . ST-0516 D-0516-10584 MK-001 --profile chair --proposal --geojson
python3 -B simulation/service_journey.py . ST-0739 D-0739-16145 HC-001 --weather rain --mode mixed --day 2 --departure 09:00
```

Use `--return-trip` to reverse direction. Repeat `--close` for specific regional edge or ferry IDs such as `FR-01`. Profiles are `walk`, `rest`, `chair`, `crutches`, `pushchair`, `outreach`, `produce` and `stretcher`. Weather is `dry`, `rain` or `storm`. Modes are `walk` and `mixed`.

JSON leg coordinates use EPSG:32744 metres. `seconds` is null for an incomplete or impossible trip. `mapped_seconds` can still describe the timed portion of an incomplete approach. GeoJSON uses longitude and latitude and omits the geometry when no complete duration exists. Read status alongside time. A zero duration at the destination is valid.

The [manifest](data/service-journeys/SHA256SUMS) covers the offline files. The study metadata in `journeys.js` records the G2 and M2 manifest digests and the exact [I1 inventory snapshot](data/service-journeys/inventory.csv). The Atlas checkout can regenerate the study with its GIS Python environment using `scripts/service_journey_build.py NEW_FOLDER --inventory data/service-journeys/inventory.csv`. Supply a new folder to preserve the existing comparison.
