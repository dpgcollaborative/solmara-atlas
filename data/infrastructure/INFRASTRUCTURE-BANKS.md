# Where can residents withdraw money?

**Thirty settlements in the balanced plan depend on a single local cash-out host.** They have 55,014 residents. Check these counters first before a large payment run. Two ways to withdraw under one roof can still fail together.

This is a fictional allocation for 1 January 2026. A local offer means a settlement contains at least one candidate for that transaction. Counts include everyone who lives there, regardless of age or account ownership. They measure neither the journey from home nor a successful transaction.

## Compare four plans

The district inventory (`POPULATION-INVENTORY.md` in the Atlas source) fixes 113 bank branches, 398 ATMs and 636 wallet agents. It includes all six named branches, two named ATMs and three named agents. Each row below holds those examples and all 36 district totals fixed. Only the balanced plan supplies locations to the wider I1 study.

| Plan at 10:00 Tuesday | Places with a cash-out offer | Residents there | Places with just one host | Residents there |
| --- | ---: | ---: | ---: | ---: |
| Hubs | 33 | 728,659 | 14 | 46,719 |
| Balanced | 77 | 835,018 | 30 | 55,014 |
| Spread | 96 | 849,785 | 45 | 61,605 |
| Extension, conditional on working links and replenishment | 291 | 1,293,290 | 230 | 443,705 |

Moving from balanced to spread brings a local withdrawal option to settlements with 14,767 more residents in total. It also leaves 15 more settlements with only one host. The extension requires 217 agent offers outside the usual mobile screen. Taking those links away brings the count back to 96 places. It leaves no local offer across the 47 remote-highland and 12 outer-island settlements. With the extra links, 27,139 of their 32,893 residents live in a settlement with a candidate. Delivery of cash to trail and island shops remains unresolved.

## What happens on payment morning?

For a **wallet already credited**, filter to `service=moneyAgents`, `cash_out=1` and the assumed opening window. At 09:00 Tuesday this gives 635 counters. Assume a compatible wallet at each selected agent, staff present, charged devices, a working mobile link and cash in the till. The named agents in Ketterin (`MM-001`) and Ridgegate (`MM-002`) both serve Navaro Mobile Money. Both places have patchy mobile data in G2. Check Ketterin's available cash before travelling. Vestrel's `MM-003` lists deposits and transfers only. The other 633 operators are unknown. Provider compatibility, fees, balances, limits and queue capacity all need checking.

An agent gives out notes on withdrawal. On deposit the agent needs electronic value, or *float*, to credit the customer. Emptying every agent till at 10:00 Tuesday would leave other withdrawal options in 32 settlements with 734,487 residents. The 100,531 residents who lose a local option in that test may still travel elsewhere. Emptying the electronic float instead would interrupt deposits while leaving withdrawals possible. A customer with only a wallet cannot assume an ATM or bank will pay them.

Keep the pension story (`POPULATION-EVENTS.md` in the Atlas source) separate. Mira gets a bank account credit at `BK-001` and withdraws at `AT-002` on Saturday. The ATM shares the market roof and has its own entrance. Only Carrowen Harbour's `BK-006` explicitly allows an over-the-counter pension without a bank account. A bank credit does not imply a wallet credit or permission to collect a pension at an agent.

## How locations are chosen

- Count one candidate per distinct mixed-use A4 shop door. Exclude named sites and any door serving a story home or linked premises. Leave one shop unused by finance in each place with shops. Only the shop unit is a candidate. The model changes no dwelling, household or address.
- Start from G2 places with patchy or reliable 4G and an outdoor estimate other than below threshold. Local solar is allowed for agents. Require grid supply for new ATMs and banks, plus at least 3,000 residents for a branch. These filters express assumptions about siting. Actual public entry, power, indoor signal, service agreements and backup links remain unknown.
- Allocate branches first. Pair each of the 107 new counters with one new ATM. Assign the other 289 new machines to separate shops, then assign 633 new agents. This needs 1,029 new hosts. Each new bank or machine needs a potential shop walk of up to 150 m to a dry-season vehicle edge. The distance is a planning choice for cash replenishment. All 396 hosts could fit even on edges open to vehicles in rain, if allocated first. Salvet Quay needs all 16 qualifying shops. This test cannot establish a full supply route, vehicle stopping space, premises consent or safe carriage.
- Within each district choose the place with most weighted P1 adults per next offer of the same kind, including the named stock. Break ties by place ID. In the balanced plan banks and ATMs weight urban adults by 1.5, other commune seats by 1.25, and everyone else by 1. Agents use equal adult weights. Hubs weights urban adults by four for every channel. Spread prefers the first offer of a kind in each eligible place before adding another, after pairing branch ATMs. Extension repeats spread while allowing any shop with space for an agent, even where connectivity is absent or unknown.

## What shaped the model

The [Reserve Bank of Fiji's 2020 survey, figure 3.17](https://www.rbf.gov.fj/wp-content/uploads/2021/08/RBF-Fiji-Financial-Services-Demand-Side-Survey-2020-Publication.pdf#page=24) reports rural and urban home-to-branch distances of 16.1 and 3.4 km. We test concentrated and dispersed offers and keep island journeys visible. [BSP Fiji's branch hours](https://www.bsp.com.fj/help/contact-us/) informed the weekday counter window. Solmara uses its own roads and timetables.

The [Bank of Mauritius, June 2025](https://www.bom.mu/sites/default/files/bom_ar_2025_web.pdf#page=61) counts 432 ATMs and 152 branches. This supports modelling many machines away from branches. The pairing rule and Solmara totals (`COUNTRY.md` in the Atlas source) are fictional. The [Central Bank of Samoa's 2024–25 report](https://cbs.gov.ws/media/FSD-Annual-Report-%20FY2024_2025.pdf#page=5) distinguishes places offering both cash directions and reports 28 urban versus nine rural mobile money access points per 10,000 adults. We therefore count two-way offers separately and use adults as a demand proxy. The [Reserve Bank of Vanuatu's mobile money guidance, §4.4](https://www.rbv.gov.vu/images/Financial_Inclusion/2025/Vanuatu%20MMSP%20Operating%20Guidlines.pdf#page=14) separates cash from electronic float and describes emergency replenishment. We test each shortage independently without importing balances or prices.

## Read and reproduce the tables

Under `banks/`, join by `site_id` for the balanced plan and by `plan` and `place_id` for comparisons. Never sum across plans.

| File | Interpretation |
| --- | --- |
| `sites.csv` | `source=authored` preserves G2 examples. Other IDs identify scenario offers. A `1` marks a listed or assumed function. A blank is unconfirmed or outside the scenario. We treat ordinary business and merchant deposits as possible cash deposits, and exclude bank credits alone. `host_site_id` links a co-located machine to its branch. Dependencies separated by a vertical bar apply together. |
| `places.csv` | One row for every place and plan. `dry_shop` and `rainy_shop` count nearby candidate doors. `rainy_shortfall` is the minimum number of new bank or ATM hosts without a rainy-season road option if those doors are allocated first. `conditional_agents` need an exception to the usual mobile screen. |
| `comparisons.csv` | Each screen stands alone. `open_sites` counts scheduled offers before failures. `two_way_sites` requires both transactions at the same offer. `cash_out_hosts` combines shared counters and machines. The mobile outage drops all agents but assumes independent bank links. `strong_mobile` retains agents only in reliable-4G places with stronger outdoor estimates. Grid loss removes every grid-area offer without backup and assumes solar areas keep working links. These are stress tests, with no assigned probabilities. |
| `summary.json` | Parent digests, counts, approach threshold and scope. |

Opening assumptions use local days 1 to 7, Monday first, including the opening minute and excluding the closing minute. Counters run 09:00–15:30 weekdays, shops 07:00–18:00 Monday to Saturday, shop ATMs 07:00–19:00 on those days and branch-wall ATMs 06:00–22:00 daily. The two named ATMs, Eastmere's port counter and Vestrel's kiosk have separate windows in the file. Early openings on market and ferry days remain qualitative because exact times are unknown.

From the source root, set `STAGE` to an existing working directory outside the input packages with no `banks/` subdirectory.

```sh
mise exec -- uv run --no-project python -B scripts/infrastructure_banks.py data/reference data/population "$STAGE"
mise exec -- uv run --no-project python -B tests/infrastructure_banks.py
```
