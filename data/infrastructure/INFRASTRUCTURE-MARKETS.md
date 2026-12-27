# Can the beans reach the morning auction?

At **01:00 on Wednesday**, try sending a consignment from the Osnor collection point to Marindi Market Hall. In the dry season it could be ready at **05:39**. In the rains the quickest G2 passenger route takes **12 h 41 min** and includes **21.22 km on foot**. The West Coast Road loses vehicle access. There is no through-road option even allowing a hand carry at both doors.

The story (`data/country/timeline.csv` in the Atlas source) records a delivery to the cooperative on 7 April, dispatch the next day and a purchase at the hall on 10 April. April is rainy. Those events leave the transfer arrangements and arrival time open. The morning auction is an **I1 experiment**. The original consignment and permits remain unchanged.

## Markets in a working week

[Open the market list](markets/sites.csv) · [Check siting decisions](markets/siting.csv) · [Compare supply runs](markets/supply.csv)

[Test one closure](INFRASTRUCTURE-FALLBACK.md) to see which households lose their only market within an hour. [Compare household budgets](INFRASTRUCTURE-ACCOUNTS.md) to explore a lost sale or a delayed payment separately.

G2 names one market, `MK-001`. Its south entrance serves Corgan Produce at Stall 12. The ATM `AT-002` has a separate entrance. The cooperative handles produce at `AG-001` in Osnor and `AG-002` in Odrena. Marindi Fresh operates the packing house `AG-003` in Varen. Each retains its own role.

I1 adds **43 possible trading sites** and gives all 44 sites illustrative hours and pitches. Together they host **121 retail sessions** each week. The district supply plan has no market quota. An empty operator or address on a candidate leaves the host and premises undecided. A mapped street or shop approach gives a place to test a journey. It establishes neither room for stalls nor a right to trade.

| Tier | Sites | Public hours in Solmara | Pitches in one session |
| --- | ---: | --- | --- |
| Wholesale and retail | 3 | Mon–Sat 06:30–17:00 | Marindi 48, Eastmere 160, Navaro 320 |
| Town market | 12 | Mon–Sat 07:00–17:00 | 48 below 25,000 residents, otherwise 96 |
| Weekly fair | 17 | One morning 07:30–12:30 | 20 below 5,000 residents, otherwise 36 |
| Local exchange | 10 | Sat 09:00–13:00 | 6 below 2,000 residents, otherwise 12 |
| Island exchange | 2 | Wed and Sat 08:00–13:00 | 16 |

Read `days` as individual ISO weekdays, Monday 1 through Sunday 7. Times are local, UTC+05:00. Closing time is exclusive. The three wholesale markets take deliveries from 04:45 for a 06:00 auction on Monday, Wednesday, Friday and Saturday. Marindi’s 26 × 36 m hall (`HOMES.md` in the Atlas source) suggests a smaller session than in the other two cities. Pitches represent planning space. Vendors may move between fairs, so summing pitches does not count people, jobs or sales.

We screened the primary centre of each of the 66 communes. The 13 urban places and the largest centre of every district form the regular network. This adds Ketterin and Brenholm Quay, both villages. Centres with at least 60,000 residents get the wholesale role. Other centres qualify for a periodic session at 5,000 residents or 30 minutes from the closest regular centre by G2 dry mixed travel. A vehicle leg touching the centre selects a fair. Otherwise the proposal is a small exchange, including the five highland centres and both island villages. Traders on the same regular-market route get staggered fair days in place-ID order, starting on Saturday. Osnor keeps Wednesday. The 349 other settlements were outside this host screen. Trade there remains unknown.

## What changes a delivery?

The ten test runs use the G2 graph (`TRANSPORT.md` in the Atlas source), actual facility stops where identified and settlement centres for possible new hosts. Each starts ready to leave. Allow 20 minutes for receiving after arrival or opening, whichever is later. Finish before the cutoff. These times exclude collecting from farms, additional queues, return travel and visits inside the market.

| Compare | Result to investigate |
| --- | --- |
| Osnor collection point to its Wednesday fair | The centre is 305 m away by the model. A local buyer could avoid the overnight trip. The fair has no contracted buyers. |
| Odrena to Marindi direct or via Varen | A 05:15 departure reaches auction readiness at 05:52 dry and 06:03 rainy. Leaving five minutes earlier could be enough. Tuesday packing and a 05:15 departure from Varen give 05:56 rainy, conditional on storage and power. The G2 door approach at the packing house includes 409 m on foot. |
| Vellano growers to Eastmere or Navaro | Allow 42 or 88 minutes respectively in dry weather and 56 or 116 in rain. Both example early starts miss the rainy auction. Eastmere misses by less than a minute, well inside the uncertainty of the travel model. |
| Carrowen catch to town | The 186 m route from `PT-0271` is on foot. The passenger wharf stands in for a landing point. Jorv’s household budget (`HOUSEHOLD-ECONOMY.md` in the Atlas source) includes ice and landing costs. No fish berth or ice plant is confirmed. |
| Provisions from `TR-002` to Nor and `TR-001` to Pyr | Starting at 06:45 gives a rainy finish at 08:29 on Nor and 13:12 on Pyr. Pyr closes at 13:00. Its route includes 5.51 km on foot. Suspending the relevant ferry cuts both examples off from their mainland supplier. Local trade could continue. |

`origin` and `destination` are G2 stop IDs. `receiver_id` identifies the intended site. Replay the ordered `edge_ids` using `net_edges`. The mixed travel time includes boarding waits once. `road_minutes` reroutes on vehicle links plus facility approaches only. A blank means no such route. The model tests passenger movement and conditional timing. Freight space, carrying load, truck access, actual sailing times, ice supply and safe storage remain unverified.

The proposed goods use the livelihood zone, a 2 km shoreline screen for fishing and island centres, and the Carrowen story. `power` and `water` describe each settlement. `cold_chain=ice_unverified` flags a fish offer requiring checks. Kelyr, Edor, Corga, Nor and Pyr have local solar in G2. Grid supply elsewhere also leaves refrigeration uncertain. Only the Varen packing house explicitly offers refrigerated storage, and its place profile loses grid service during an outage.

## What the island examples changed

- [Mauritius local authorities](https://la.govmu.org/content.jsp?page=Services) distinguish regular markets and council-selected fair days. [Central Flacq](https://team2024.govmu.org/team2024/?page_id=1626) has specific grower days. The [National Assembly’s account of Wooton, p. 152](https://mauritiusassembly.govmu.org/mauritiusassembly/index.php/download/440/eighth-national-assembly/21253/debate-no-04-of-2024-unrevised-tuesday-17-december-2024.pdf#page=152) separates deliveries, grading and auctions. Solmara keeps these stages distinct and selects its own weekdays.
- [Sigatoka Town Council, Fiji](https://www.parliament.gov.fj/wp-content/uploads/2021/08/104-Sigatoka-Town-Council-Annual-Report-for-the-Year-2017.pdf#page=9) describes a six-day public market and vendor accommodation. [Suva City Council](https://www.parliament.gov.fj/wp-content/uploads/2024/04/Suva-City-Council-Annual-Report-2016.pdf#page=36) describes Saturday demand and island suppliers. This informed the town hours and ferry tests. Vendor counts and overnight facilities did not transfer.
- [UN Women’s Vanuatu field account, pp. 18–19](https://asiapacific.unwomen.org/sites/default/files/Field%20Office%20ESEAsia/Docs/Publications/2014/8/m4c_narrative_aug25.pdf#page=10) describes small village markets, variable stall counts and missing amenities. I1 uses small sessions and leaves on-site facilities open to verification.
- [JICA’s Apia fishing port study, §3-2](https://openjicareport.jica.go.jp/pdf/11785045_01.pdf) discusses obtaining ice from suppliers separately from Samoa’s fish-market works. I1 therefore tracks ice as an unresolved dependency.
- [FAO’s Timor-Leste example](https://www.fao.org/newsroom/story/a-seed-of-contention-turns-seed-of-abundance-in-timor-leste/en) shows farmers seeking other buyers when a municipal market has excess supply. This prompted the local Osnor comparison. It gives no basis to assign a school contract in Solmara.

## Rebuild

Use a fresh working directory outside the input packages. The builder (`scripts/infrastructure_markets.py` in the Atlas source) writes only its `markets/` subdirectory.

```sh
mise exec -- uv run --no-project python -B scripts/infrastructure_markets.py data/reference data/population "$WORK"
mise exec -- uv run --no-project python -B tests/infrastructure_markets.py
```
