# Solmara aggregate reporting in DHIS2

Did Tamor Nursing Station close, or did its report fail to arrive? Use the same day and compare what the district knew on 14 and 16 February 2025. All examples are fictional. The files were imported and read back in an isolated DHIS2 42.7.1 instance.

## Run the exercise

Start with an empty, isolated DHIS2 v42 training instance, its default category and option combinations, a Gregorian calendar and an authorised operator. Keep credentials outside the package. Use JSON bodies with `Content-Type: application/json`. For an offline walkthrough, filter [readback.csv](readback.csv) by file and site.

1. Validate [metadata.json](metadata.json) with `POST /api/metadata?importMode=VALIDATE&importStrategy=CREATE`. Resolve any errors or collisions before repeating with `importMode=COMMIT`. Expect 346 organisation units, 13 aggregate elements and four data sets. Confirm 363 created objects in the commit response. On our fresh 42.7.1 database, validation passed but the first commit reported a missing `DataSet.periodType`. We verified that no objects had been created and restarted just the training application with the same initialised database. Validation and commit then succeeded. If you see a partial import, stop and inspect before continuing.
2. Assign the training operator to the Solmara root (`XS`, `S728a041d8a`) for the whole exercise in this isolated installation. Check access to the data sets and historical periods. An unassigned operator gets `E7617` on the first dry run.
3. For each file below, first use `POST /api/dataValueSets?dryRun=true&importStrategy=CREATE_AND_UPDATE`. Check the import summary for conflicts and unexpected ignored values. Only then repeat with `dryRun=false` and check the stored values. The files omit completion dates. No step marks a return complete.
4. After each cyclone check, read Tamor back with `GET /api/dataValueSets.json?dataSet=S9bb8111662&period=20250214&orgUnit=S4d2d3b692b`. Match the default combinations and each `orgUnit`, `period`, `dataElement` and `value` against the corresponding rows of [readback.csv](readback.csv). Substitute the identifiers in that table for other checks.

| Import in order | Cells | What to check |
|---|---:|---|
| [health.json](health.json) | 794 | On 1 January 2026 the 261 facilities list 938 beds, 1,606 nurses and 445 midwives. Marindi hospital desk capacity fell to 16 slots per staffed day on 4 August 2025 and returned to 24 on 18 August. |
| [education.json](education.json) | 72 | Two schools, each 1 January from 2015 through 2026. At Pyr, 210 primary and 60 lower secondary seats per shift became 180 and 90 in the 2024 snapshot. |
| [cyclone-first.json](cyclone-first.json) | 13 | Only one of six weekly reports arrived. Tamor (`HF-173`) initially appears closed. |
| [cyclone-corrected.json](cyclone-corrected.json) | 15 | The 16 February review corrects Tamor to open and adds two observations at `HF-171`. Three clinics with missing returns were open without working channels. One was closed and one remains unknown. |
| [cyclone-monthly.json](cyclone-monthly.json) | 18 | February reports due 10 March. At 31 March three were on time, two late and one outstanding. Each site has exactly one positive flag. |

Both daily files describe **14 February**. A 1 means open, channel available or weekly report received, depending on the element. A 0 means closed, unavailable or outstanding. An absent cell means unknown. Tamor changes from `0,0,0` to `1,0,0` in that order. Reapply the corrected file to verify that all 15 cells stay unchanged. Identical values can be ignored. Never replay the first file over the correction. It would reverse Tamor and leave the two late observations in place. Start another rehearsal on a fresh instance.

## Verify the final state

The 912 rows of readback.csv include both versions of 13 observations. Take the last value for each combination of organisation unit, period and element. Expect 899 distinct stored values, including the zeros. In our rehearsal the correction added two cells, changed one and left 12 untouched. A repeat left all 15 untouched. No weekly or monthly report is a patient count.

For an independent check, export the following from the training instance.

```text
GET /api/dataValueSets.json?orgUnit=S728a041d8a&children=true&startDate=2015-01-01&endDate=2026-12-31&dataSet=S70b4f62d9b&dataSet=S0adc0427ef&dataSet=S9bb8111662&dataSet=Sd48c384674
```

Save the JSON locally outside this package. With Python 3.10 or later, run `python3 check-values.py < /path/to/values.json` in the DHIS2 folder. The [offline checker](check-values.py) expects all 899 final values and one consistent pair of combination IDs. Confirm the pair corresponds to your default category and attribute combinations. It rejects duplicate, missing, unexpected and changed cells. Keep exports private as they can include operator information.

If you also installed [climate and island services](islands-guide.md), append `&dataSet=S6d6fd493b1&dataSet=S8180edafa1` to the export URL and add `--islands` to the checker command. Expect 997 final values. The [Tracker exercise](tracker-guide.md) has its own readback procedure.

## Interpret the results

[The crosswalk](crosswalk.csv) maps Atlas codes to deterministic demo UIDs. The P2 hierarchy follows country, province, district and commune, then facility or school. The `position` field distinguishes a settlement stop proxy (`centre`) from an address link (`entrance`). Every `openingDate` is the same technical lower bound, 1 January 2015. Only `opening_year` records the historical year for a health facility. Current geography and names apply throughout.

The P2 directory supplies the national snapshot. The Atlas infrastructure history supplies the Marindi changes, classroom allocations and six-clinic exercise. Use the observation dates shown and compare single periods. Capacity does not establish attendance, clinical outcomes, staffing on duty or stock. A missing return gives no patient count. The aggregate files contain no individual records. Use the separate [Tracker guide](tracker-guide.md) for the clinical exercise.

See the DHIS2 v42 [metadata import](https://docs.dhis2.org/en/develop/using-the-api/dhis-core-version-242/metadata.html), [data value sets](https://docs.dhis2.org/en/develop/using-the-api/dhis-core-version-242/data.html) and [aggregation options](https://docs.dhis2.org/en/use/user-guides/dhis-core-version-242/configuring-the-system/metadata.html).
