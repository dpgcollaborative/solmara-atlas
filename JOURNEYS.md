# Three households, three public service decisions

[Open the workshop](journeys/index.html) in a browser. Copy just that HTML file to another computer to run it offline. The fictional cases are in English. No account or server is needed.

Give one participant the household role and another the next office. Ask the office what it needs to know. Ask the household what it would do after hearing the message. Change one condition and compare the result.

## A 15-minute demonstration

| Start from the Atlas record | Try first | Change one condition | What to check |
| --- | --- | --- | --- |
| [Nela in Marindi](journeys/index.html#nela) · hospital, registrar, welfare, Finance, bank | Choose **Record missing**, correct it and send the award. Trace the original payment when confirmation goes missing. | [Review upholds a refusal](journeys/index.html#nela/refuse/uphold) | [One XSL 600 credit](journeys/index.html#nela/missing/confirm/authorize/trace/credited) needs an award and authorisation. Care continues either way. |
| [Halvi on Pyr](journeys/index.html#halvi) · ID outreach, pension desk, ferry, bank | Close FR-02, rebook and collect the pension. | [The counter cannot verify the recipient](journeys/index.html#halvi/early/hold/unresolved) | [One XSL 1,600 payout](journeys/index.html#halvi/cancelled/rebook/collected) needs a feasible trip and a recipient check. The card decision remains open. |
| [Orra in Osnor](journeys/index.html#orra) · cooperative, field team, district relief desk | Dispute the plot entry, verify who farms it and reserve seed. | [The pickup window expires](journeys/index.html#orra/dispute/revisit/issued/expired) | [One pack collected](journeys/index.html#orra/dispute/revisit/issued/redeemed) needs an unused voucher. Reservation alone leaves collection at zero. |

Expand **Recorded events** and a date to see the underlying records. The amber panel marks the start of each exercise. The presenter can see all the roles. Read only **Message to the household** to the resident.

**Back one step** changes the last choice. **Start over** resets this exercise. A bookmark replays the choices from the beginning, including after a reload. The page sends nothing. A new run has no memory of earlier trials.

**Save record** downloads the current simulated path, source event IDs, offices, evidence needed, messages and confirmed amounts as JSON. It omits home coordinates, clinical records and unchosen branches. **Print summary** produces a facilitator copy. The reference identifies the fictional obligation across alternative runs. Never add the outcomes together. A zero means no delivery has been confirmed on this path. An exercise can end with an outstanding case.

## Where the evidence stops

The lightweight web map download includes the whole workshop above. The links below refer to the full Atlas source tree, including separate studies such as journey costs and emergencies.

### Nela Corgan

The [country timeline](data/country/timeline.csv) and [health timeline](data/health/timeline.csv) describe one birth on 12 March 2026 at HF-002. E-012 records the notification and E-159 the hospital record. P-001 identifies Elvessa, the mother. The [January household](data/population/events/people.csv) has four members. Nela arrives later.

Orlan registers the birth on 17 March. Elvessa applies on 24 March. Nela’s clinic visit on 23 April belongs to health. The application remains pending. The [grant rules](COUNTRY.md) require a registered birth, age under five and a household below the social registry threshold. The exercise supplies a registry result and assumes a verified payee account at BK-001 for one May instalment. Neither January income nor a vaccination record determines the result.

### Halvi Tellen

The visiting identity service is ID-004. On 9 February Halvi checks the next date at Pyr Nursing Station (HF-012). The team takes an offline request on 16 February and submits it at ID-003 the next day. PS-008 provides civil registration outreach. These services have different responsibilities. The [address example](POPULATION-EVENTS.md) uses directions from a water stand where house numbering does not apply.

Keep the three clocks separate.

- **January budget.** Halvi already collects a pension. The [cost exercise](data/journey-costs/index.html#halvi) includes XSL 360 in return fares, family accommodation and a transfer from Delmira. Closing funds are XSL 780. A [second collection trip](data/journey-costs/index.html#retry) leaves XSL 420. [A whole month without sailings](data/journey-costs/index.html#closed) leaves a shortfall of XSL 2,260.
- **February application.** A submitted card request proves neither approval nor refusal. No pension decision follows from submission.
- **March simulation.** Assume a dry Tuesday and a 30-minute visit to BK-006 from D-0739-16230. The [R1 timetable](REGIONAL-ACCESS.md) gives 12:39 at the bank and 17:57 home from a 05:30 start. A 10:00 start reaches the bank at 19:39 after service, with no same-day return. A closed FR-02 removes the crossing for this trip. Boarding and payment remain uncertain.

### Orra Salvane

The cooperative receives Orra’s beans on 7 April. Elvessa sells to Marindi Santos, who asks about a business account on 14 April. The [consignment](data/country/rules.csv) links a delivery to a farm. The buyer’s enquiry belongs to P-012. Neither record establishes crop loss.

The workshop invents a later drought declaration, a field review, a single pack per affected holding and temporary collection at AG-001. Orra has no assigned group in the [national drought exercise](emergency/index.html#drought/access). Her household’s [January comparisons](data/infrastructure/accounts/stress.csv) separately delay one quarter of farm receipts or Nyra’s grant. The seed exercise changes neither.

## Which edition answers the question?

| Question | Start here |
| --- | --- |
| How many children have registered births? | Use the [published coverage table](data/country/registration-coverage.csv) and [P2 population guide](POPULATION-RECONCILED.md). For Navaro commune use 19,329 registered among 19,884 under-fives. The older P1 count of 19,143 would produce an impossible rate. |
| Where is the responsible office? | Use the [health and civil directory guide](SITES-RECONCILED.md). A settlement stop does not establish that someone reached a service entrance. |
| Which named home and budget does the workshop use? | The [P1 named residents](data/population/events/people.csv) and [I1 accounts](data/infrastructure/accounts/households.csv) share G2 home identifiers. They supply January examples. National coverage comes from a separate calculation. |
| How much does a trip cost? | Use [journey costs](JOURNEY-COSTS.md) for K1 budget assumptions. G2 travel estimates omit appointment windows. R1 and K1 apply timetable assumptions. |

The workshop demonstrates handoffs using fictional records. It cannot authenticate someone, connect agencies, write a registry, reserve real stock or move money. A branch records an assumed check. A live implementation would still have to perform it.

## Change the audience

| Audience | Continue with | Where to pause |
| --- | --- | --- |
| Civil registration and health | Compare Nela’s notification with [birth registration coverage](CIVIL-RECONCILED.md) and the [eight health stories](HEALTH.md). | A notification, a registered birth and a clinic visit each answer a different question. |
| Education planners | Use [school demand](POPULATION-RECONCILED.md) and compare the age groups with the assumed places. | A planning estimate cannot assign an individual pupil to a school. |
| Municipal and business services | Follow the beans to [Marindi’s lunch counter](COUNTRY.md#follow-a-case). Try the request for an extra evening slot. | The refusal leaves the daytime permit in force. The stallholder and the lunch counter have separate permissions. |
| Employment and finance | Try the [mechanic referral and payroll exercises](INFRASTRUCTURE-DEMOS.md). | A recorded occupation leaves availability, specialism and employer unconfirmed. |
| Emergency teams | In [the Pyr ash exercise](emergency/index.html#ash/costs), compare a refund with upfront support. Read the [budget assumptions](EMERGENCY-COSTS.md). | The four illustrative budgets belong to anonymous travellers. None assigns Halvi or Orra to a relief programme. |
| Map and transport teams | Compare [registered sites](QUALITY-RECONCILED.md) with the [journey endpoints](SERVICE-JOURNEYS-RECONCILED.md). | A site symbol, a settlement stop and a verified entrance can be in three different places. |

## Rebuild and check

From the Atlas source root, use Python 3.10 or later and Node 24. The browser test needs Playwright and Chromium. The source checks read the selected P1, I1 and R1 inputs and verify the health timeline against the [published file list](data/source/services/published.json).

```sh
mise exec -- uv run --no-project python -B scripts/journeys_build.py
mise exec -- uv run --no-project python -B scripts/journeys_build.py --check
mise exec -- uv run --no-project python -B -m unittest discover -s tests -p 'journeys*.py'
mise exec -- node tests/journeys.mjs
```

For an independent comparison, supply an original published source ZIP with its enclosing directory. The parity check covers 46 tables. It allows the [documented site moves](data/source/services/placements.csv) and compares trip inputs and keys where the routes were recalculated. The optional P2 check uses the population tables in the installed service package.

```sh
mise exec -- uv run --no-project python -B scripts/journeys_parity.py /path/to/atlas.zip --reconciled data/reconciled
mise exec -- uv run --no-project python -B scripts/journeys_build.py --check --published /path/to/atlas.zip
```
