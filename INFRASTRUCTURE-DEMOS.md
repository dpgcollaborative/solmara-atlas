# Eight decisions for a Solmara workshop

Pick one question. Give two people the roles in bold. Read the opening line, ask for a decision, then reveal the figures. Give the pair five minutes to revise their answer. Close by asking who can verify the missing fact and what the resident should be told meanwhile.

Use the CSV paths from the I1 folder. The story details below are enough to play offline. Solmara is fictional. The nine household budgets are January 2026 examples in stelo (XSL). Reset between scenarios. A negative closing balance measures an unmet amount. The wider service simulations use separate populations and assumptions.

## 1. Who can repair a boat engine?

**Harbour manager and employment officer.** “We need a mechanic. Can I put Torv on the repair list?”

Reveal `economy/activities.csv`. Eastmere (`ST-0012`) has boat engine repair marked `candidate`. Marindi (`ST-0516`) has workshop repair marked `example`. Follow `L-002` in `accounts/ledger.csv`. Torv Corgan earns 8,200 as a mechanic. His employer and work site are blank. The family's other 2,800 comes from stall sales after costs (`L-001`).

Ask the officer to reconcile the 11,000 in household income. Only 8,200 comes from repairs. Neither row confirms a marine repair provider. Before making a referral, verify the specialism, workplace and willingness to take outside jobs.

## 2. Can payroll and ID fit before a shift?

**Eastmere shift supervisor and bank clerk.** “Suppose the shift starts at 07:00 on Tuesday. Do we release anyone from work for these two visits?”

In `sites.csv` compare Solmara National Bank (`BK-003`) with the ID centre (`ID-005`). The payroll counter opens at 06:30. The first possible ID visit starts at 07:00. That leaves 30 minutes for banking before the shift and none for ID. Both counters are open from 07:00 until 14:00.

Choose a later appointment or separate visits. Check staff rotas, booking availability, walking time and the bank's accepted evidence. Whether a replacement card is needed for payroll is an open question.

## 3. Whose work disappeared when shifts were cut?

**Worker representative and social protection officer.** “Three shifts lost each. Whom should we call first?”

Show `L-007` and `L-011` in `accounts/ledger.csv`. Hide the final balances in `accounts/stress.csv` until the pair has ranked the losses.

| Scenario | Earnings lost | Funds left after January expenses |
| --- | ---: | ---: |
| Marindi Santos · `kitchen_lost` | 3 × 350 = 1,050 | 12,050 |
| Favina Peravel · `packing_lost` | 3 × 300 = 900 | 1,850 |

Ranking by lost pay reverses the order obtained by starting with the smallest remaining balance. Neither ranking decides eligibility. Check access to savings and actual hours. Santos's proposed lunch counter (`B-003` in `accounts/businesses.csv`) cannot explain her January café wages.

[Samoa's labour force survey](https://www.sbs.gov.ws/documents/social/LFS/2022_SLFCLS_Final.pdf#page=6) used provident fund contributions as an indicator of informal employment. Ask what evidence Solmara would need before classifying either casual job.

## 4. Should Turga announce the welfare visit?

**Village convenor and welfare team lead.** “Can we post a date for Child Support Grant applications at the meeting hall?”

Find `SW-003` in `sites.csv`. In `public/links.csv` choose `layout=geography`. The proposed base is Lydessa (`I1-P-0301-SW-01`). Add a four-hour session to two trips. The dry estimate is 240 + 2 × 35 = **310 minutes**. Rain raises it to about **923 minutes**, well beyond the assumed 480-minute day.

Choose a dry-season date or investigate an overnight visit. Confirm the base, road opening, transport and arrangements for confidential intake before posting. [Vanuatu's account of outreach in Torba](https://moia.gov.vu/images/newsletters/May%202025%20Newsletter.pdf#page=1) describes bringing civil and ID services to islands. Borrow the question of which tasks the team can finish locally. Turga's welfare remit is different.

## 5. Which premises did the inspector visit?

**Companies Office clerk and health licensing officer.** “The company already exists. Can we list this address as a pharmacy?”

Show `B-004` in `accounts/businesses.csv`. Venn Health Supplies starts at `PR-004`, 22 North Road, Lydessa. Reveal the later story. The inspection in `E-045` covers `PR-005`, 5 Hill Street. Independent approval in `E-047` covers 2027. Check the premises, effective dates and pharmacist registration before publishing a listing.

Now ask which pay a delay would remove. In `accounts/ledger.csv` Mirela's director salary is 16,000 (`L-015`). Ivo earns 15,000 elsewhere (`L-016`). The separate `pharmacy_gap` exercise in `accounts/stress.csv` removes that other salary, taking closing funds from 49,000 to 34,000. A licensing delay alone establishes no such loss.

[Section 18 of the Mauritius Pharmacy Act](https://health.govmu.org/health/wp-content/uploads/2023/03/PHARMACY-ACT-1983-1.pdf#page=9) distinguishes licensing, the pharmacist in charge and premises inspection. Solmara's story supplies its own review process.

## 6. The money left Navaro. Did it reach Pyr?

**Family member and pension clerk.** “Halvi is short of cash. Should we trace the family transfer or the pension?”

In `accounts/households.csv` match the 1,800 sent by `HH-0000006` with the receipt at `HH-0000003`. This is one transfer. Halvi's separate 1,600 pension (`L-006`) is collected at Carrowen Harbour (`BK-006`).

Reveal one row of `accounts/stress.csv` at a time. With the pension collected, `transfer_delayed` leaves a gap of 1,020. In `ferry_cancelled` both payments are missing and the household saves 360 in fares. The gap grows by 1,600 − 360 = **1,240**. Check the handover, sailing and counter records before recommending another payment.

## 7. Which provider can help Mira on Saturday?

**Community bank adviser and wallet provider.** “The market has closed. Can Mira still get 400 at 17:30?”

Read the May story aloud. Marindi Community Bank credits Mira's pension of 1,600 on Friday at `BK-001` (`E-019`). She withdraws 400 on Saturday (`E-020`). The time is a workshop assumption. Ask each provider to justify its offer using `sites.csv`.

The hall (`MK-001`) closes at 17:00. Its outside ATM (`AT-002`) has a separate entrance and operates until 22:00. The proposed agent at 6 Crane Close (`I1-MM-0202-004`) stays open until 18:00, but its operator is unknown. Check card access, outdoor entry, cash and any bank-to-wallet arrangement. Of the credit, 1,200 remains in the account after the withdrawal, assuming no other transactions. The 400 in hand adds no income.

## 8. More cash or a second morning in Ketterin?

**Payment planner and general store operator.** “We still had cash when we closed the payment queue. Should we fund a second morning?”

In `payday/agents.csv` select `MM-001`. Keep 48 withdrawals of 600 each, or 28,800, available across the whole exercise. The simulation allows four minutes per transaction from 08:00 to 11:00. Its sample excludes the nine story households.

| Dry season | Paid | Missed the time limit | Turned away for lack of cash | Payouts left in till |
| --- | ---: | ---: | ---: | ---: |
| One morning · `dry-planned` | 42 | 144 | 0 | 6 |
| Two mornings · `dry-split` | 48 | 53 | 85 | 0 |

Both rows account for 186 requests. The second morning allows six extra payouts and leaves 138 unresolved. Try the same filters in `sensitivity/agents.csv`. Allowing local walks changes the choice of counter, bringing 122 requests to this store. The gain becomes eight, from 40 to 48. Check actual arrival times, staff cost and cash replenishment before choosing.

The [Reserve Bank of Fiji's mobile money example](https://www.rbf.gov.fj/at-the-launching-of-e-money-fiji-project/) separates a transfer from cash collection at an agent. Ask the pair to name who will follow up on credited but uncollected payments.
