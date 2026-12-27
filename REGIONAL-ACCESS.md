# Solmara · Can I get home today?

[Plan a journey](data/regional-access/index.html) · [Explore the country evidence](REGIONAL-ACCESS-SOURCES.md) · [First ride by settlement](data/regional-access/access.csv) · [Timetables](data/regional-access/calls.csv)

**2026.8-R1** is an offline public transport exercise for the fictional G2 geography. Choose any of the 415 settlement stops or start at one of the 252,263 M2 doors. Travel to another settlement stop or one of J1's 14 named service entrances. Open `index.html` with the extracted files together. No server, account or network connection is needed.

## Start with the last boat

- [Pyr to Vestrel Health Centre](data/regional-access/index.html#place=ST-0739&door=D-0739-16145&site=HF-013). Leave on Tuesday at 05:30. The walk to the jetty includes 518 m of local paths and 5.4 km beyond the village stop. Tap the ferry to inspect its check-in time. Change at Carrowen for bus B06. The model reaches the clinic at 15:32. The clinic closes at 16:00, leaving less than the selected 30 minutes. The last ferry home closed check-in at 13:45. Add a 60-minute ferry delay and the traveller misses the bus and reaches the clinic at 16:32.
- [Same start, a pension collection at Carrowen](data/regional-access/index.html#place=ST-0739&door=D-0739-16145&site=BK-006). Inspect **Back at origin**. After the hypothetical visit there is a 14:15 boat and a further walk from the jetty. The estimated arrival home is 18:00. The trip does not establish that cash was collected.
- [Nor to Marindi Market Hall](data/regional-access/index.html#place=ST-0187&door=D-0187-06363&site=MK-001). At Salvet the mapped interchange is just 2.89 m. A short transfer can still require time and assistance. Select the 07:45 bus and mark the departure full. Arrival moves from 08:49 to 09:49.
- [Nor with a manual wheelchair](data/regional-access/index.html#place=ST-0187&door=D-0187-06363&site=HF-009&profile=chair&crew=booked&departure=05:00). Try steps on the mainland landing, then try level gangways with no boarding team. Each can prevent boarding even if a boat runs. An early arrival outside a clinic session can still be a failed visit.
- [Orvan to Vestrel](data/regional-access/index.html#place=ST-0904&door=D-0904-100702&site=HF-013). After the local approach the regional walk to the trailhead is about 16.9 km. Reduce the regional walking limit from eight hours to four. Adding departures at a roadhead will not shorten the path to it.
- [South Cape to Lydessa](data/regional-access/index.html#place=ST-0703&door=D-0703-108471&site=HF-006). Compare dry and rainy conditions. When 17 sections of the west coast road lose vehicle access, B09 stops running. Foot movement may still be possible.

Use **Try a journey** for these and two additional cases. Choose a leg to zoom, or **Whole route** to fit the trip. The address bar stores the selected assumptions. **Save JSON** exports both directions with the geometry, input options, edge IDs and timetable decisions. Individual failures have no fabricated line or duration.

## Where is the first ride?

Start at each G2 settlement anchor at 05:30 on a Tuesday with the walking profile and allow eight hours on foot. Among stops with a catchable departure before midnight, choose the shortest walk in time, breaking ties by earliest departure. These tests do not depend on the destination or include a household's walk to the anchor.

| Time on foot to a pickup | Dry | Rain | Storm |
|---|---:|---:|---:|
| Up to 30 minutes | 147 | 99 | 99 |
| More than 30 minutes | 244 | 245 | 234 |
| No qualifying pickup | 24 | 71 | 82 |
| All settlements | 415 | 415 | 415 |

The unit is one settlement. A nearby departure might go in the wrong direction. These counts cannot establish the number of residents able to complete a service visit. A long walk can be impractical even where the model has a continuous line.

## What was modelled

The geography is unchanged. G2 provides 1,201 public links, including both ferry crossings. M2 supplies local routing by direction, grade, stairs, assistance, proposal and weather. J1 supplies the service roles, door identities and illustrative I1 hours. The market and its ATM have different doors. The SC-006 destination is the separate hall entrance. The emergency exercise controls activation. No shelter or medical transport is dispatched here.

**The R1 routes, schedules and operating conditions are fictional assumptions.** Ten bus lines follow dry-season vehicle routes between towns. Pickups use existing network nodes at settlement anchors, shared line changes, the Orvan trailhead and selected intermediate junctions or spacing points. A name ending in “turn” locates a pickup relative to a nearby settlement. It gives no evidence of a shelter, pavement or safe crossing.

| Line | Termini | Monday to Saturday pattern |
|---|---|---|
| B01 | Salvet Quay, Marindi | 60 min |
| B02 | Marindi, Ketterin | 90 min |
| B03 | Marindi, Ridgegate | 60 min |
| B04 | Ridgegate, Eastmere | 60 min |
| B05 | Eastmere, Vestrel | 45 min |
| B06 | Vestrel, Carrowen Harbour | 60 min |
| B07 | Vestrel, Navaro | 45 min |
| B08 | Ridgegate, Lydessa | 180 min |
| B09 | Lydessa, South Cape | 180 min, dry only |
| B10 | Eastmere, Navaro | 60 min |
| FR-01 | Nor jetty, Salvet pier | Every two hours from 06:35 and 05:30 respectively |
| FR-02 | Pyr jetty, Carrowen pier | From Pyr at 10:45 and 17:45, from Carrowen at 06:45 and 14:15 |

Sunday retains alternate bus runs starting with the first. Ferry schedules are daily. Storm suspends both crossings. Rain and storm use wet G2 costs. Each bus uses 1.12 times the G2 vehicle travel time plus one minute at each intermediate call. Staying on board incurs no second check-in. Ferry sailing time subtracts G2's original average wait. Delay extends each crossing, leaving published departures fixed. This is a passenger timetable without vessel rotation or fleet scheduling.

| Transfer | Before departure | After arrival |
|---|---:|---:|
| Bus | 4 min | 2 min |
| Bus with wheelchair or stretcher | 10 min | 5 min |
| Ferry | 30 min | 8 min |
| Ferry with wheelchair or stretcher | 40 min | 14 min |

A passenger reaching the cutoff exactly can board in this exercise. The margin to cutoff plus the boarding allowance equals time to departure. No second average wait is added. The 30-minute ferry assumption draws on Samoa's passenger example in the country notes. The remaining values are sensitivity inputs.

The wheelchair and stretcher exercises require a low-entry bus, a boarding team and no known steps at the selected ferry landings. Bus equipment alternates by departure, starting with low entry. Unknown help allows a conditional journey. Confirmed help cannot overcome an unavailable vehicle space. A full departure is excluded at every pickup for that direction and run. A landing setting applies at the named side of each crossing. No tide forecast, actual ramp grade, lift rating, securement, wheelchair space inventory, helper roster, vehicle occupancy or medical suitability is known. Other profiles have no additional boarding restriction in this version.

The search minimizes arrival time under these assumptions. It considers walking to alternative stops and every downstream alighting point. A regional walk uses G2 walking time scaled by the profile's speed relative to the standard walker, without a speed increase. Each ride resets the regional walking allowance. Simply passing a stop does not. The allowance excludes the two local M2 legs. Direct local trips use M2 alone. All inter-settlement routes remain **access unverified** even with booked help. Additional time, fares, affordability, queues, rest, advance booking and available places require separate evidence.

## Use in simulations

The optional runner uses modern Node.js with no packages. From the extracted folder try

```sh
node query.cjs '{"place":"ST-0739","door":"D-0739-16145","site":"HF-013","departure":"05:30","day":2,"delay":60}'
node query.cjs '{"place":"ST-0904","to":"ST-0271","profile":"rest","weather":"rain","walkLimit":240}'
node query.cjs '{"place":"ST-0187","site":"MK-001","full":["B01-A-465"]}'
```

An object or array of objects can also be supplied on standard input. In Node use `require("./query.cjs").make().run(options)` and reuse the instance for a batch. Invalid IDs and unknown option names fail visibly.

| Input | Meaning |
|---|---|
| `place`, optional `door` | G2 place, optionally an M2 door in it. Omit the door to start at the settlement anchor. |
| `site` or `to` | Exactly one named service ID or destination place ID. A place is a stop, never an inferred address. |
| `day`, `departure`, `visit` | Monday = 1. Default Tuesday 05:30 and 30 minutes on site. |
| `profile`, `proposal` | walk, rest, chair, crutches, pushchair, outreach, produce or stretcher. Default walk. Set proposal to true for proposed local M2 layouts. |
| `mode`, `weather`, `walkLimit` | public or walk, dry, rain or storm, and minutes per regional walking leg. Defaults are public, dry and 480. |
| `crew`, `landing`, `delay` | unknown, booked or unavailable. Landing is unknown, level, island or mainland. The latter two indicate steps. Delay adds 0 to 120 minutes to each sailing. |
| `closed`, `full` | Arrays of public G2 NE edge IDs or R1 line IDs to close, and directional trip IDs to exclude as full respectively. Closing a shared edge also removes its M2 pieces and suspends every affected line. Closing a line leaves the road open. |

Times use seconds from local midnight. `seconds` is elapsed time. `arrival` is the clock reading. Each vehicle leg includes the cutoff, spare margin, departure, time to departure, ride and release allowance. The return in `home` starts immediately after the visit, even if the service is closed. `window` tests arrival only, while `visitFits` tests whether an in-session visit finishes by closing. Last ferry cutoffs are bounds at the pier. The passenger still has to reach it. Both directions finish before midnight. No next-day stay or wait for opening is inferred.

`disconnected` means no physical connection for this mode and closures. `blocked` indicates a modelled barrier. `no_service` means no itinerary met the chosen limits before midnight. These states have null times. `unknown` can have indicative times. Local M2 paths may also report `accessible` or `assistance`. Never use these outputs as a safety assessment, dispatch instruction or proof of service delivery.

## Files

- [Line geometry](data/regional-access/lines.geojson) and [181 boarding locations](data/regional-access/boarding.geojson) use longitude and latitude. Load both in GIS. [Stops in line order](data/regional-access/stops.csv) and journey coordinates use EPSG:32744 metres.
- [Calls](data/regional-access/calls.csv) gives the standard walking profile's cutoffs, weather, day pattern and directional trip IDs. The letter A runs from the first listed terminus. B runs from the other. The suffix is the start minute at that terminus. CSV times round to seconds. The solver retains fractions.
- [First ride table](data/regional-access/access.csv) holds 1,245 settlement and weather rows. A blank boarding node means no qualifying pickup.
- [File checksums](data/regional-access/SHA256SUMS) cover the offline study. The parent manifests are recorded in `timetable.js`. From the Atlas checkout, run `scripts/regional_access_build.py NEW_FOLDER` using GIS Python with pyproj and Node.js on the path. The builder requires the original G2, M2 and J1 editions.
