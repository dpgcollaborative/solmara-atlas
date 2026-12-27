# Follow one delivery and a child visit in DHIS2 Tracker

This optional exercise uses fictional data. A health worker can check that the hospital records a single delivery, then find the child’s follow-up under a separate enrollment.

## Prepare a training instance

Use an isolated DHIS2 v42 instance with [the aggregate metadata](metadata.json) already installed. No aggregate values are required. The same operator needs Tracker access to both Marindi facilities and permission to import the historical dates. Keep the program closed to users outside its scope.

Validate [tracker-metadata.json](tracker-metadata.json) with `POST /api/metadata?importMode=VALIDATE&importStrategy=CREATE`. Resolve errors before repeating with `importMode=COMMIT`. Check for one participant type, one program, three stages and one text element. Assign no real participants. The program has no required personal details and schedules no events automatically.

## Advance one step at a time

Use JSON with `POST /api/tracker?async=false&atomicMode=ALL&importMode=VALIDATE&importStrategy=CREATE`. Check for errors, then change only `importMode` to `COMMIT` and check again. Keep later files out until their turn.

| Date in 2026 | Send | Check before continuing |
|---|---|---|
| 3 February | [Antenatal visit](tracker-01-antenatal.json) | HC-001 records E-008. Only the mother has an enrollment. |
| 12 March | [Delivery](tracker-02-birth.json) | HF-002 records BIRTH-01 once on the mother’s enrollment. The hospital creates a separate child record and enrollment. |
| 23 April | [Vaccination visit](tracker-03-visit.json) | HC-001 adds E-165 to the child's enrollment. Expect two participants, two enrollments and three events in all. |

Read each event using its UID in [tracker-readback.csv](tracker-readback.csv). For the delivery, use `GET /api/tracker/events/S540ecc6347`. Check the enrollment, stage, organisation unit, calendar date and exercise reference. Check the participant on each enrollment. If a response goes missing, read back these fixed IDs before retrying. The create-only requests reject an existing ID. Stop on any mismatch.

## What the links mean

The country entry E-012 and hospital entry E-159 describe the same delivery. P-001 identifies the mother in both P2 timelines, including the source row for the child’s April visit. NELA-01 is the child's exercise key. Match the March `child_at_birth` UID to April’s `trackedEntity` in the verification table. This link stays in the table. The import creates no relationship record and transmits no names or civil status.

Enrollment dates mark entry into this exercise. Noon is a technical placeholder for dates without times. The active event status does not certify clinical outcomes. The JSON files target the DHIS2 v42 [Tracker API](https://docs.dhis2.org/en/develop/using-the-api/dhis-core-version-242/tracker.html) and [metadata API](https://docs.dhis2.org/en/develop/using-the-api/dhis-core-version-242/metadata.html). In a private 42.7.1 rehearsal the three committed steps created three, three and one objects respectively. All three event readbacks matched, and validating a repeat delivery returned a conflict. Validate against your own training installation before use.
