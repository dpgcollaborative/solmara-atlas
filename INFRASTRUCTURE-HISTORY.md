# How did Solmara’s services change?

[Open the offline history](data/infrastructure-history/index.html) · [Browse the evidence](data/infrastructure-history/changes.csv) · [Check the edition](data/infrastructure-history/history.json)

On 1 January 2024 the Marindi civil office had **nine appointment slots** in the register. A late return raised that figure to **15**. A correction brought it to **12**. All three numbers describe the same day. Which one should appear in a report prepared on 10 January?

Open [the Marindi return](data/infrastructure-history/index.html#marindi?on=2024-01-01&known=2024-01-10&site=PS-002) in a browser. Keep the day fixed and compare the reporting dates. **Save this view** exports every matching record, including cards behind **Show all**. **How long did each status last?** shows periods through the selected day. The evidence history keeps earlier versions. **Download complete datasets** includes later reports and corrections. The whole page works offline, including CSV downloads.

Solmara is fictional. Its infrastructure examples support teaching and software demonstrations. The exercises use G2 geography and P2 services on 1 January 2026. They leave the source directories, personal records and other studies unchanged. Dates include the entire day in Solmara (UTC+05:00). The last review is 30 April 2026.

## Five views of the evidence

### [Carrowen and Pyr](data/infrastructure-history/index.html#pyr)

Ask the island nurse what arrived on 9 February 2026. Rough seas delayed the identity team and held vaccine cargo at Carrowen Harbour. The identity team took an offline application on 16 February and submitted it on the mainland the next day. Neither event confirms delivery of the shipment. The vaccination team visited on 21 April. Routine restocking remains unknown.

The civil counter at `PS-008` has its own calendar. The exercise takes a February visit with six slots from the uninterrupted P2 quarterly plan for ferry `FR-02`. The specific date, 23 February, and receipt the next day are illustrative. No turnout or registration decision is implied. A [separate scheduling exercise](data/infrastructure-history/index.html#counter) explores a cancelled visit.

The upstream civil counter at `PS-004` added a backup circuit in the exercise on 28 October 2022. The office recorded it on 2 November. A backup can keep the lights on at a desk. It cannot show whether someone received a registration.

For a monthly equipment check, choose 31 May 2025. The examination light at `HF-012` passed a test on 30 May, recorded on 2 June. It failed on 3 June and passed a repair check on 5 June. The next inspection falls due on 1 July. Without another observation, the light’s condition becomes unknown. This says nothing about whether the station was open.

### [Marindi](data/infrastructure-history/index.html#marindi)

Compare hospital beds with appointment capacity. The illustrative ward history grows from 87 to 99 to 115 beds. During a desk refit starting 4 August 2025, the hospital can schedule 16 appointments per staffed day instead of 24. The beds stay in place. [The third desk reopens on 18 August](data/infrastructure-history/index.html#marindi?on=2025-08-18&known=2025-08-19&site=HF-002) and the return arrives the following day. Staffing, attendance and actual visits need separate evidence.

For the civil example, the change took effect on 18 December 2023. The return recorded on 9 January included an hour used for filing. The 16 January correction removes those three slots. The 10 January report should retain **15**. A later reconstruction gives **12**. The December month-end file keeps the original **9** beside the revised **12**.

On [28 August 2025](data/infrastructure-history/index.html#marindi?on=2025-08-28) the market closes its south entrance for paving. The outside ATM approach remains clear, but the bank link test fails. The network test the next day moves no money. Choose 31 August and then 2 September as the reporting cutoff to see when the council learned the barrier had come down.

The school example assigns 30 seats per equipped classroom per shift. Pyr’s school offers primary and lower secondary classes at one site. Transferring one room between levels changes capacity for each group while keeping total seats constant. Neither school’s seating plan supplies a roll or an attendance figure.

### [The 2025 cyclone](data/infrastructure-history/index.html#cyclone)

The Atlas describes the opening of the hall at `SC-006` on 11 February, weekly health reporting from 14 February and the February return due on 10 March. The primary school’s main door and the shelter entrance are separate. Use the shelter address and door `D-0271-07654X` for the hall. School closure, shelter occupancy and duration are unknown.

The follow-up covers six illustrative facilities in Carrowen district. Five had a missing weekly report on 14 February. Revisit that day using records available by 16 February. Three of the five were open without a working reporting channel, one was closed and one remains unknown. Tamor’s corrected duty log changes the interpretation of a missing report. Its grid supply and reporting channel recover on different days.

At [Carrowen terminal on 28 February](data/infrastructure-history/index.html#cyclone?on=2025-02-28), the exercise distinguishes restoration of power from reopening the freight desk. Power returned on 13 February. The scales passed inspection on 28 February, reported 3 March. The records cover two calendar days without power and a 17-day intake pause. A passenger enquiry cannot confirm a sailing.

By 31 March, three monthly returns had arrived on time, two arrived late and one remained outstanding. The study ends then. It cannot establish district totals, rainfall, actual damage, aid eligibility or conditions in a different emergency exercise. In the viewer, choose a March day to see receipts through that day. Selecting 14 February and a later reporting cutoff revises only what happened by 14 February.

### [The national health network](data/infrastructure-history/index.html#network)

Move the year slider from 1965 to 2025. The map shows when facilities **still present in the January 2026 directory** opened. All 261 permanent health facilities have an opening year. The register has 14 hospitals, 102 health centres and 145 nursing stations. Visiting teams are separate.

Names, district boundaries, facility types and locations shown are current. Fifteen health sites have linked entrances. Other health points are illustrative, with travel ending at the settlement stop. Eight linked buildings are younger than the facilities they host. For example, Marindi District Hospital opened in 1967 and the present building dates to 1988. Earlier premises and closure dates remain unknown.

### [Buildings and entrances](data/infrastructure-history/index.html#buildings)

The 70 named sites use 69 current buildings and 71 entrances. Marindi Market Hall and its ATM share a building but have different operators and doors. Carrowen Harbour Primary has two doors and a single site identifier. The building map uses the current main entrance as a marker. Join the specific door in `premises.csv` for the shelter or ATM. The construction date alone cannot establish when the current operator moved in.

## Rehearse a handoff

**For a joint demonstration**, give the reporting team the [first weekly check](data/infrastructure-history/index.html#cyclone?on=2025-02-14&known=2025-02-14) and the district team the [review at Tamor](data/infrastructure-history/index.html#cyclone?on=2025-02-14&known=2025-02-16&site=HF-173). Ask which side should revise the facility status and whether a count of zero visits is justified. The duty log changes the status to open. The missing report still supplies no visit count. This is a useful DHIS2 exercise even if no other application is running. Civil registrars and benefits teams can check which service to contact in the opening directory. There is no evidence about a named person's registration or entitlement.

**For a Registry Stack demonstration**, open the [Pyr scheduling exercise](data/infrastructure-history/index.html#counter). In this alternative the civil department cancels the 23 February visit. The cancellation borrows the disrupted February assumption from P2. The six-slot limit comes from its uninterrupted visit. Five existing bookings, consent to move them and the proposed 2 March date are fictional. They make no claim about the availability of the ferry or staff.

1. Give Casework the proposal. [Refuse it](data/infrastructure-history/index.html#counter?branch=refused&step=4) and check that the original cancellation is visible. Staff have five bookings to follow up. There is no replacement to offer.
2. Switch to **Approve and resume**. At step 3 the reviewer approves. At [step 4](data/infrastructure-history/index.html#counter?branch=resumed&step=4) the entry in BReg lists a replacement. Scheduling still has zero places to offer. Ask the clerk where to resume after the interruption.
3. Release six places once. Move the earlier bookings first. At step 11 a single place remains open to new requests. Two requests arrive. Replaying a delayed receipt keeps the first booking. The second request only enters staff follow-up after assignment at step 16.

This is an offline script of expected results. It makes no calls to live products, changes no public records and sends no notices. **Save steps so far** exports one path up to that step. Keep `counter_exercise.csv` outside the main history, the annual queue and the alternative outreach studies. No branch establishes a journey, attendance, a completed registration or a payment.

## Reuse the data

The complete package is in `data/infrastructure-history/`. Its CSVs use UTF-8 and local calendar dates. Start with `changes.csv`, filtered by case, and join `site_id` to `sites.csv`. The broader Atlas uses the same keys in `data/reconciled/directory/combined.csv`. Site labels are current reference information. The extract contains no person-level register.

| File | What one row describes |
|---|---|
| `changes.csv` | One dated event, status, plan or correction. The 100 records include 10 Atlas events, 10 P2 snapshot facts and 80 assumptions. |
| `sources.csv` | One original timeline key and its path inside the P2 package. Use the file and event ID together. |
| `sites.csv` | One of 21 case sites. Coordinates refer to the site’s current primary entrance where linked. The school hall’s separate door is in the event and premises tables. A register point has no verified door. |
| `case_offerings.csv` | One P2 service at one case site on 1 January 2026. There are 22 offerings and seven operators. Nine health sites have a referral and one visiting civil counter links to its office. These are current relationships. |
| `premises.csv` | One current door of a named site in the G2 address register. There are 71 entrances for 70 sites, including the shelter door. Construction and opening years are distinct. |
| `buildings.csv` | One current building shared by one or more named sites. The map uses the main door. `predates` means the linked health facility opened before construction. |
| `opening_state.csv` | One case status active and known on 1 January 2026. Fifteen rows cover the selected measures only. |
| `intervals.csv` | One continuous period supported by a recorded status as of the final review. The date in `until` is exclusive. `calendar_days` includes weekends and does not measure workdays. |
| `months.csv` | A month-end status from December 2023 to April 2026, paired with a reconstruction by the final review. Blank values mean unknown. |
| `marindi_capacity.csv` | Beds or front desk slots each 1 January from 2015 through 2026, reconstructed by the opening date. |
| `school_capacity.csv` | Classroom and seat allocation at one of two schools on the same twelve dates. |
| `pyr_visits.csv` | A plan linked to a reported attempt. `service` is the P2 offering code. `activity` describes what the team planned. Only the civil example has a slot allowance. |
| `cyclone_returns.csv` | Evidence about 14 February for one clinic, revisited at three reporting cutoffs. The monthly return column follows receipts up to each cutoff. |
| `facilities.csv` | A permanent health site with opening year and January 2026 location. |
| `opening_years.csv` | One year’s openings within the surviving inventory and cumulative totals by current type. |
| `counter_exercise.csv` | A step in one of two mutually exclusive alternatives. Select a single `trace` and order by `sequence`. The 20 rows stay separate from the 100 dated changes. |

For a site’s operator, join `site_id` to `sites.csv`. To match the five rows in `pyr_visits.csv` to `case_offerings.csv`, use both `site_id` and `service`. For example, `PS-008` offers `outreach` and the activity is `civil_intake`. Both rows at `SC-005` repeat the site’s description. Count the classrooms once. A health referral may lead outside this small extract. Resolve `referral_site_id` against `facilities.csv` or the full P2 directory. The civil link from `PS-008` to `PS-004` does not apply to the identity team at `ID-004`.

### Which date matters?

- `effective` is when a change took effect. `recorded` is when the office could use it in the exercise. Recording dates are assumptions wherever source logs are absent.
- `kind=event` means an occurrence on a single date. A plan records the notice on that date and puts the intended visit date in `value`. A separate return supplies the outcome.
- `kind=state` persists by site and aspect until another state takes effect or the planned `until` date begins. Expiry leaves an unknown value. It never restores an older state.
- A correction names the prior `key` in `replaces`. Filter on both dates before removing superseded rows. For each status use the most recent remaining effective date. Keep the original return for audit.
- `phase` separates earlier history, the opening snapshot and optional later scenarios. `basis` distinguishes Atlas timeline events (`source`), directly read opening values (`snapshot`) and new fictional data (`assumption`). P2 preserves some illustrative I1 schedules. Even a snapshot of a schedule cannot prove that a desk was staffed.
- `months.csv` starts each site and measure with the first available month-end value in either view. It keeps internal gaps and the first unknown month after expiry. It omits series with no month-end evidence. A mid-month interruption can disappear from this view. Inspect the changes or the reconstructed intervals for operational analysis.

### Check the package or reproduce a decision

With Python 3.10 or later, from the unpacked package directory, run the following. No network or additional packages are needed.

```sh
python3 -B query.py --verify
python3 -B query.py --site PS-002 --on 2024-01-01 --known 2024-01-10
python3 -B query.py --case cyclone --on 2025-02-14 --known 2025-02-16
python3 -B query.py --case pyr --on 2026-02-17 --ledger
python3 -B query.py --site HF-002 --on 2025-08-18 --known 2025-08-19 --intervals
```

Omit `--known` for the same day. The default result includes active states and same-day events. With `--ledger`, the result includes prior changes except superseded versions. With `--intervals`, each status ends at the next effective change, a known expiry or the end of the selected day. Holding 18 August fixed and advancing the report date one day revises the desk refit interval from 15 to 14 calendar days. A CSV header alone means that no records matched. The check compares packaged files with the supplied checksums and row counts. It cannot authenticate a publisher.

### Map the cases in QGIS

The map companion is optional. Open `gis/History.qgz` with `gis/History.gpkg` beside it. The five themes show national opening years, the original and revised weekly evidence, monthly returns and local case sites. Choose a bookmark to inspect the separate market and ATM doors, Pyr or Carrowen Harbour. The cyclone school marker uses the shelter entrance. The six other clinic locations in that exercise are points in the register, without known doors.

Use the related changes table for earlier versions of a record. The national layer classifies current sites by opening year. Each of the four print layouts records its own question and assumptions. The two maps of the first weekly check describe the same date with different reporting cutoffs.

### Rebuild in an Atlas checkout

The builder reads the selected G2 and P2 releases, validates their input manifests, joins the registered sites and dated anchors, and applies explicit, deterministic assumptions. There is no random seed or generated national transaction history. The builder checks capacity against the opening directory and reconciles every current facility by opening year. It requires a fresh output directory and refuses to replace an existing build.

```sh
python3 -B scripts/infrastructure_history.py build history-copy
python3 -B scripts/infrastructure_history.py check history-copy
python3 -B -m unittest discover -s tests -p 'infrastructure_history_test_*.py'
python3 -B tests/infrastructure_history_dates.py | node tests/infrastructure_history_dates.mjs
node tests/infrastructure_history.mjs history-copy/index.html
```

The last checks use Node.js and the Atlas Playwright setup. Set `SOLMARA_PLAYWRIGHT` to a local Playwright module if needed. Set `SOLMARA_BROWSER_CHANNEL=chrome` to use installed Chrome. To add the GIS companion, use QGIS Python with the matching GDAL, PROJ and PyQGIS resources. Run the following in the Atlas checkout after the core build. The QGIS tests reopen the pair in another folder and render all four layouts and the local case maps.

```sh
QT_QPA_PLATFORM=offscreen "$QGIS_PYTHON" -B scripts/infrastructure_history_gis.py history-copy
QT_QPA_PLATFORM=offscreen "$QGIS_PYTHON" -B tests/infrastructure_history_gis.py history-copy
python3 -B scripts/infrastructure_history.py seal-maps history-copy
python3 -B scripts/infrastructure_history.py check history-copy
```

The optional `GIS-SHA256SUMS` covers the project, GeoPackage and core manifest together. QGIS assigns fresh internal identifiers on rebuild. Compare GeoPackage contents and render results across builds. The project file can differ. See the included Apache licence and the Azgaar notice for the underlying map.
