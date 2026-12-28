# What happens to a family when a sale falls through?

A quarter of the Corgans’ January stall sales is **2,850 stelo**. If Elvessa has already paid for the produce and stall, the family falls **1,150 short** after using its opening savings. If advance notice lets her cut operating costs by a quarter as well, the family finishes with **1,000**. The two results differ by the 2,150 in costs she could avoid.

These are independent exercises on the nine January 2026 budgets (`HOUSEHOLD-ECONOMY.md` in the Atlas source). The families illustrate particular situations. They cannot estimate household income, employment or poverty across Solmara.

## Follow the money

[Households](accounts/households.csv) · [Income ledger](accounts/ledger.csv) · [Businesses](accounts/businesses.csv) · [Alternative budgets](accounts/stress.csv)

The ledger source (`data/country/livelihoods.csv` in the Atlas source) has 16 entries. Take operating costs off enterprise sales, then add salaries, casual pay, benefits and support received. Deduct living expenses, loan instalments and support sent to get the month’s `net_cash`. Add that change to the opening cash, bank and wallet balances (`data/country/resources.csv` in the Atlas source) to reproduce all nine closing balances (`data/country/budgets.csv` in the Atlas source). A withdrawal moves existing funds. It creates no additional income. Amounts use whole XSL.

Join by `household_id` after adding the ledger entries for each home. The home’s `door_id` comes from P1 (`data/population/events/people.csv` in the Atlas source) and its `address_id` and `origin_id` link to G2 (`REFERENCE.md` in the Atlas source). A separate `site_door_id` identifies a known stall, collection point, payment counter or workplace. For example, Halvi lives on Pyr and collects her pension on the mainland. Her journey has two different doors.

- The two Salvanes own one farm. Its sales appear once with a blank earner. Aurin’s paid work for a neighbour stays separate. Nyra is the child covered by the grant and Orra collects it.
- Delmira sends Halvi 1,800. The same transfer appears as sent and received on the two sides. Jorv passes it on without a fee. Neither the transfer nor Halvi’s pension counts as his fishing income.
- Food grown or caught for the family carries a replacement value in `own_food`. It adds no spendable funds. When the Rasks lose the catch, both fishing exercises remove the 800 of fish and add an equal purchase to food spending.
- A four-business [crosswalk](accounts/businesses.csv) keeps the starting premises and roles separate from later events (`data/population/events/timeline.csv` in the Atlas source) and rules (`data/country/rules.csv` in the Atlas source). Marindi Santos earns café wages. Her lunch counter is still proposed. Mirela’s salary as director comes from her company. Its turnover is unknown. Ivo’s January employer is elsewhere. The later pharmacy licence covers 2027.
- Favina’s packing shifts have no named work site. Assigning her to the Varen packing house would invent a commute. The [market exercises](INFRASTRUCTURE-MARKETS.md) test delivery windows independently. A late arrival never triggers an automatic loss in these accounts.

## Replay one change at a time

Read negative closing funds as the amount still needed to cover all commitments. No overdraft or borrowing is assumed. Each row starts from the original January opening balance and holds unrelated flows fixed.

| Household | January close | Change | Alternative close |
| --- | ---: | --- | ---: |
| Corgan | 1,700 | Lose 25% of stall sales, with no cost relief or with proportional relief | −1,150 or 1,000 |
| Salvane | 590 | Delay a quarter of farm receipts or delay the child grant alone | −1,010 or −10 |
| Halvi and Eska Tellen | 780 | The transfer misses the trip or no ferry runs and both fare payments are saved | −1,020 or −2,260 |
| Rask | 11,570 | Lose all fish after paying trip costs or stay ashore and avoid them. Keep the engine instalment in both cases | 3,670 or 7,770 |
| Peravel | 2,750 | Lose three packing days at 300 each | 1,850 |
| Marindi Santos | 13,100 | Lose three kitchen shifts at 350 each | 12,050 |
| Venn | 49,000 | Remove Ivo’s January pay. A later month starting from January’s closing balance would differ | 34,000 |

The assumed sales fractions and missed shifts test sensitivity. They carry no probability. In `stress.csv`, `delta` equals costs saved plus household expenses saved, minus missing receipts and replacement food. `in_transit` is the portion of missing receipts already sent by Delmira. It stays unavailable to both households. The baseline and each alternative include the full set of income and spending categories.

## Why these distinctions matter

[ILOSTAT’s forms of work](https://ilostat.ilo.org/methods/concepts-and-definitions/forms-of-work/) use the intended main destination of production to distinguish own-use activity from work for pay or profit. Knowing how much fish a household ate cannot establish that intention, working hours or anyone’s employment status. We keep the food value separate and make no labour-force classification.

[Samoa’s 2023 Household Income and Expenditure Survey](https://www.sbs.gov.ws/documents/economics/hies2023/Samoa_2023_HIES_Report_Final.pdf) separates cash, home production, gifts and production expenses. [Fiji’s household survey definitions, p. 100](https://www.statsfiji.gov.fj/download/124/hies-2008-09/734/2008-09_household_income_and_expenditure_survey.pdf#page=100) distinguish income from savings withdrawals. Those accounting distinctions inform the ledger. Every amount comes from the fictional stories or the stated changes.

## Rebuild

Give the builder (`scripts/infrastructure_accounts.py` in the Atlas source) an existing working directory outside the input packages. It creates `accounts/` and records the source checksums in `summary.json`.

```sh
mise exec -- uv run --no-project python -B scripts/infrastructure_accounts.py data/reference data/population "$WORK"
mise exec -- uv run --no-project python -B tests/infrastructure_accounts.py
```
