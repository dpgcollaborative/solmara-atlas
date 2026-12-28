# Climate and island service continuity

When would you check the island supply plan? Compare a usual month at Pyr with one at the harbour. Then set the climate chart aside and ask what the two dated service records actually establish.

## Compare four places

The synthetic G2 climate series uses the **1995–2014** reference period. Each month shows typical rainfall in mm and mean temperature in °C at a place centre. The named facilities give DHIS2 a way to display these places. They do not measure the weather. No population is assigned.

| Place | Existing DHIS2 unit |
|---|---|
| Pyr Village | HF-012 · Pyr Nursing Station |
| Carrowen Harbour | HF-004 · Carrowen District Hospital |
| Nor Village | HF-011 · Nor Nursing Station |
| Marindi | HC-001 · Marindi Community Health Centre |

**2024 is a display year only for the monthly data.** It is the last full year before the cyclone. The values describe typical months across the reference period, without claiming to measure 2024. Compare one site and calendar month at a time. At Pyr, February shows 271.404 mm and 27.783 °C. These figures cannot reconstruct the 2025 cyclone, explain a specific service disruption or forecast a crossing. They come from the baseline rows of G2 `climate/monthly.csv`. The reference period comes from `climate/summary.json`.

## Read the two daily records

Each 1 means the event was documented for HF-012 on that date. Blank cells supply no evidence.

- **9 February 2026, E-157**. Vaccine cargo for Pyr stayed at Carrowen Harbour.
- **21 April 2026, E-164**. A vaccination team made a catch-up visit to Pyr.

These entries come from the P2 health timeline and infrastructure history. The April visit does not establish what happened to the February shipment. Neither entry supplies a dose count, inventory balance, routine delivery date or sailing schedule.

## Rehearse offline

- **Nor.** HF-011 offers immunisation and lists offline radio. Suppose a team prepares a return locally and later regains a data connection. How would the district distinguish a missing return from a reported zero? How would it recognise a duplicate upload?
- **Pyr.** The directory lists HF-012 → HF-004 → HF-001. Suppose a referral needs coordination. What would each team confirm before handing over? What evidence would distinguish a request from an arrival? The directory identifies referral destinations only.

These are discussion prompts. Neither creates a clinical record.

## Optional DHIS2 v42 import

On the isolated training instance, install [the main metadata](metadata.json) first. Use the same JSON import procedure as [the aggregate exercise](README.md). Validate [islands-metadata.json](islands-metadata.json) before committing it. Expect four new elements, two data sets and no new organisation units.

Dry-run [islands-climate.json](islands-climate.json) and [islands-service.json](islands-service.json) separately. Resolve any conflicts before committing each file. Read back 96 monthly cells and two daily flags. Match each row of [islands-readback.csv](islands-readback.csv) by data set, unit, period and element. Check the numeric values on repeat import. The CSV also supports the exercise without a server.
