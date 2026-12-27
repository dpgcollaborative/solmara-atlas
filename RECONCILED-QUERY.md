# Query Solmara offline

Run `query.py` inside the reconciled folder with Python 3. It uses the standard library and reads the tables beside it. Each command prints one JSON object. Keep the edition, geography and date when using a result in a simulation.

## Compare two assumptions about reaching a civil office

```sh
python3 query.py area XS-040204 --service civilOffices --season rainy
```

This selects Navaro **commune**. The answer includes 19,329 children with a registered birth (`registration.under5_registered`) among 19,884 children under five (`population.age0_4`). Navaro **district** has the code `XS-0402`. Both estimates describe 1 January 2026 in 2026.8-P2 on 2026.8-G2. Annual births followed to age one use a different denominator. School demand represents modelled pupils, while offerings count teaching levels available at sites.

The two rows in `access` count residents by home location. `official` uses the nearest permanent service by modelled mixed travel time. Where the destination is represented by its settlement stop, `plus15` adds 15 minutes before comparing destinations. A different destination can win. Neither run predicts completed visits or checks appointments.

Compare `within60` in the two rows. The 15, 30, 60 and 120 minute counts are cumulative. Adding the thresholds, seasons or scenarios together would count the same residents repeatedly. An unreachable resident is still part of the denominator.

## Select a population or site

```sh
python3 query.py area XS
python3 query.py area ST-0739 --service hospitals --season dry --case plus15
python3 query.py site HF-002
python3 query.py site HF-014
python3 query.py site MK-001
```

Use exact area or settlement codes. Without filters, `area` returns all 16 combinations of `civilOffices`, `healthCentres`, `hospitals` and `nursingStations` with `dry` or `rainy` and `official` or `plus15`. Counts sum over only the settlements belonging to the selected area. The query never averages settlement medians.

The `site` lookup checks the permanent register, supplementary locations and then the combined directory. Read `directory` and `site.source` together. A planning location or assumed schedule is a scenario. An assigned population is a planning catchment. Use `entrance` to interpret travel to that site.

| Value | What is known |
| --- | --- |
| `mapped` | A door ID is present. A regional stop may be offset from that door. |
| `unmapped` | The settlement is known. No entrance has been mapped. |
| `unlocated` | No settlement is assigned, as with the embassy desk. |

A blank field becomes JSON `null`. A recorded zero stays zero. An unknown ID, incompatible edition or incomplete set of access rows for the requested comparison exits with status 2 and sends an error to standard error. The query does not verify package checksums.

From the Atlas source root, run `mise exec -- uv run --no-project python -B scripts/reconcile_query.py --root data/reconciled area XS`. The `--root` option goes before the subcommand.
