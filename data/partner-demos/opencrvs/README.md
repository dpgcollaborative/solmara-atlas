# Solmara births in OpenCRVS

Use the two location seeds to explore where a birth can be declared. Use the
separate exercises to check who may act and what a second attempt changes.
Everything here is fictional. Nothing has been submitted to a registry.

## Set up an isolated country configuration

The files follow the OpenCRVS countryconfig 2.0.0 locations handler. In a
disposable development copy, place [administrative-areas.csv](administrative-areas.csv),
[locations.csv](locations.csv) and [statistics.csv](statistics.csv) under
`src/data-seeding/locations/source/`. The locations handler reads the first
two. The reference server separately reads statistics at startup for
analytics. Configure the following before initial seeding.

1. Set the country to Solmara (`XSM`) in the client, login and domestic
   address defaults. Check country lists and local address validation. In
   `src/api/application/application-config.ts`, use `Etc/GMT-5` (UTC+05:00)
   and the three levels Province, District and Commune in `ADMIN_STRUCTURE`.
   Update the matching labels. A settlement is not a fourth level.
2. Keep the sample country's statistics, staff and users out of this build.
   Supply separate compatible inputs if your setup requires them. Use only
   sandbox accounts and keep outbound messages and external integrations off.
   These files contain no accounts, role grants or vital records.
3. Check permissions by event location before using any forms. A hospital
   clerk can rehearse notification at HF-002. For Pyr, check the equivalent
   of `REGISTRATION_AGENT` for intake and `LOCAL_REGISTRAR` for review.
   A reporting line gives neither permission nor geographic coverage.
   PS-004 is in XS-030303, while Pyr is in XS-030310. Confirm the test
   mandate covers Pyr for the intended actions. Stop if it does not.
   A community role with only `record.notify` cannot declare.
4. Inspect the location response. The 66 commune rows expand to 4 provinces,
   12 districts and 66 communes. Provinces belong to `Location/0`. The
   country column uses XSM for Atlas XS. All other codes and site IDs
   stay unchanged. Resolve seed IDs to the installed system’s own identifiers
   when selecting records. Expect 261 health facilities and 22 civil offices.
   A health listing alone says nothing about delivery or notification services.

[Crosswalk](crosswalk.csv) links the 1 January 2026 P2 directory to the
seeds. Match on `site_id`. The 26 entrance links have door IDs. The other
257 use settlement centres as travel proxies. Use the facility’s site ID for
selection even when the stop ID happens to match. Three visiting counters have
blank seed IDs. Their workers report to registrars at permanent offices.
Headquarters, provincial administration and the embassy desk are outside
this public counter exercise.

## Match the installed IDs

Core 2.2.0 assigns fresh UUIDs when it prepares the initial seed. It keeps
each source code in `externalId`. Do this check after seeding and repeat it
for each new sandbox. A second seed can assign different UUIDs.

1. From the same sandbox and date, take the current administrative areas
   and locations with their resolved external IDs. Select just the fields
   below. Exclude names, people, credentials and version histories. Use
   the complete set of 82 areas and 283 sites from this exercise.
2. Save one UTF-8 JSON object as `projection.json`. Its two arrays must
   have exactly the following fields on each row.

   | Array | Fields |
   | --- | --- |
   | `administrativeAreas` | `id`, `externalId`, `parentId` |
   | `locations` | `id`, `externalId`, `administrativeAreaId`, `locationType` |

   Use the sandbox UUID for `id` and parent references. Use JSON `null` for
   province parents. The root `Location/0` has no row. Retain the source
   codes such as `XS-020205` and `HF-002` in `externalId`. Keep the location
   types `HEALTH_FACILITY` and `CRVS_OFFICE`.
3. Keep [check-locations.py](check-locations.py) beside the two original
   location seeds. From this folder, run the offline check with Python 3.10
   or later.

   ```sh
   python3 check-locations.py < projection.json
   ```

The check compares each parent, type and external ID. It prints a JSON
mapping for HF-002, PS-002, PS-004 and Pyr commune XS-030310 only after
the full tree matches. If it fails, check the export and the chosen
sandbox. Stop on missing, duplicate or misplaced records. Never match
by name or create a permanent office for PS-008. This checks identity
and hierarchy only. Check availability and staff permissions separately.

## Read the 2026 statistics

For each seeded area, the P2 annual table supplies the male, female and
total population at the opening and the estimated annual live births per
1,000 residents. The CSV keeps just 2026 and the published two decimal
places. The reference analytics database stores the rate to one decimal
place. The country total has no seed ID. Sum one level at a time to recover
1,318,200 residents.

Use the area code in `adminPcode` (stored as `reference_id`) to match
`externalId`. Check the reporting query before interpreting any chart.
Some sample dashboards join names, which can count a district and its
commune together. Marindi is both. Registrations recorded at an office
during a year cannot establish the fraction of a resident birth cohort
registered by age one. This package supplies no registration counts to
analytics.

## Follow one birth in Marindi

[Rehearsals](rehearsals.json) are prompts for discussion. Never import
this file as events. The local references have no legal meaning.

* **12 March 2026.** Nela Corgan is born at Marindi District Hospital
  (HF-002). E-159 describes the hospital record and E-012 the birth and
  outgoing notification. Count one birth, BIRTH-01, in case NELA-01.
  P-001 belongs to her mother Elvessa. Leave the child’s person ID blank.
  Match `child.placeOfBirth` to `HEALTH_FACILITY` and select HF-002 for
  `child.birthLocation`.
* **16 March.** The hospital sent a notification. There is no evidence
  of receipt. The story shows no registration yet.
* **17 March.** E-013 records the registration at PS-002 after review
  of the declaration. STF-24 is the office registrar. The source supplies
  no registration number. The story alone records this outcome.

The reference form requires `child.gender`. Nela’s sex is unspecified.
Stop at missing mandatory fields in either exercise. Leave unknown dates,
identifiers and evidence blank. Do not submit a partial record.

## Try a second declaration on Pyr

PYR-01 is a separate invented home birth. No booking, sailing, visit date
or service availability is assumed. Read each step aloud and compare the
counts before and after the simulated retries.

1. At visiting counter PS-008, STF-55 saves an offline draft. Choose
   `PRIVATE_HOME` and the Pyr Village commune XS-030310 in
   `child.birthLocation.privateHome`. Neither the counter nor the
   registrar's office is the birthplace.
2. Suppose the declaration reaches the service after reconnection but
   the reply is lost. Reconcile operation PYR-01-A against the same
   declaration. Count one declaration and zero registrations. Stop and
   investigate any unresolved result before starting another record.
3. Check that the intake worker lacks `record.register`. With
   `record.edit` only where authorised, correct a given name from Liora to
   Leora on the pending declaration. Keep the reason, actor and earlier
   spelling. Retry operation PYR-01-B and expect version two to remain.
   This edits a declaration before registration. A registered record would
   require a separate correction process.
4. Route the exercise to STF-26, the assigned registrar at Carrowen
   (PS-004). Verify jurisdiction, both versions and the outstanding
   evidence. End with one pending declaration and no registration.

Operation labels, version counts and lost replies are rehearsal assumptions.
They describe checks to make in an integration, without asserting automatic
replay handling or an actual offline sync.
