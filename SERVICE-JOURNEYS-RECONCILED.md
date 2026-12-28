# Service journeys with the health register

[Open the offline map](data/reconciled/journeys/index.html) · [Destination list](data/reconciled/journeys/destinations.csv) · [Register points](data/reconciled/journeys/health_register.geojson) · [Route endpoints](data/reconciled/journeys/destinations.geojson)

The **2026.8-J2** companion uses Solmara’s 102 registered health centres. Seven have known entrances in G2 and A4. The other 95 replace the former I1 health proposals. Their names, settlements and points come from the reconciled register. They have no verified door, final walking route or hours. The map uses the M2 settlement stop for these journeys. Keep the whole folder together and open `index.html` offline.

## Try three journeys

1. [Copper Gate Health Centre](data/reconciled/journeys/index.html#ST-0516/D-0516-10584/HF-080/walk/dry/mixed/1/0/2/09:00) shows a **Register stops** result. Inspect the trip to see the timed section. The straight-line gap to the register point gives context only. The total time and arrival remain unknown, including on a return trip.
2. [Pyr Village to Marindi Community Health Centre](data/reconciled/journeys/index.html#ST-0739/D-0739-16145/HC-001/walk/dry/mixed/1/0/2/09:00) uses a **G2 named** entrance. At 09:00 on Tuesday the family would arrive around 17:47 under the mixed travel assumptions. The assumed I1 clinic session would already have ended. Change to storm to see the ferry connection disappear.
3. [Marindi Market Hall](data/reconciled/journeys/index.html#ST-0516/D-0516-10584/MK-001/chair/dry/mixed/1/0/2/09:00) has a south entrance. Try the ATM example to compare the different access route to its east entrance.

A saved destination ID from a retired I1 health proposal no longer resolves. Select the registered site by ID and settlement. The inventory contains 1,297 roles, including the original 14 named entrances, 95 health register stops, 1,136 I1 withdrawal proposals, 43 I1 market proposals and nine H3 exercise sites. A single building can host multiple roles. A shelter symbol or exercise path does not establish capacity, activation or safety.

## Two different questions

Choose **Compare population access** with a health centre selected.

- The [nearest-centre comparison](data/reconciled/journeys/health_access.csv) covers all 102 centres on G2. It uses ordinary mixed transport, including the walk from each inhabited entrance. In rain, 1,038,804 residents are within an hour of a service or settlement stop. If reaching a centre from a settlement proxy takes another 15 minutes, the estimate falls to 927,998 after selecting the quickest destination again. This sensitivity test applies independently of the M2 profile and layout.
- The [named comparisons](data/reconciled/journeys/national.csv) test a single known entrance at a time under eight hypothetical travel profiles. They cover seven health centres, five cash withdrawal points, Marindi Market Hall and the Carrowen school hall. All 1,344 J1 comparisons remain valid because all 251,817 occupied P2 doors match the M2 place, building, household and resident weights exactly. The 252,263 selectable doors include uninhabited locations. [Local results](data/reconciled/journeys/local.csv) and [origin breakdowns](data/reconciled/journeys/places.csv.gz) preserve the same comparisons. Do not sum destinations or treat one profile as a prevalence estimate.

**Today** and **Proposal** switch local M2 layouts. A direct trip uses local links. Longer journeys connect two settlement stops over G2. Walking only excludes ferries. Storm uses rainy land costs and suspends both ferries. Any regional leg leaves accessibility uncertain. A blocked trace illustrates a barrier. An unresolved final leg has no complete duration. Known journeys use illustrative hours only, with no allowance for queues, rest or service availability.

The timetable exercise R1 uses only the 14 named J1 destinations. Their IDs, doors and local access are unchanged. R1 remains separate and does not supply a timetable here. All journeys and people are fictional.

## Rebuild in the Atlas checkout

Run `python -B scripts/reconcile_journeys.py data "$stage"` in the geospatial environment after building the directory and P2 population. This creates a new `journeys/` under the stage. The builder verifies J1 and checks the M2 door weights against P2 before carrying forward the named results. The companion can be opened without Python. [Summary](data/reconciled/journeys/summary.json) identifies the inputs and counts.
