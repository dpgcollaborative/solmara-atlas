# Outdoor mobile signal in Solmara

**Where is a new LTE carrier worth investigating?** In this fictional [national edition 2026.6](NATIONAL.md) experiment, adding LTE at Turga's existing voice mast moves nine place centres above the lower signal threshold under both sampling choices. This is the largest gain among the five candidates. The study predicts one direction of radio transmission at outdoor points. It cannot establish whether a person can make a call, upload a form or get service at home.

Start with [the paired estimates](data/studies/radio/sampling.csv). Join `place_id` to `places.place_id` in the [GeoPackage](data/national/national.gpkg). Use `assessment` to carry uncertainty into a new scenario. The authored `mobile` classes, including 211 unknowns, remain separate.

| Place centres | Stronger | Marginal | Below | Uncertain |
| --- | ---: | ---: | ---: | ---: |
| All 415 | 65 | 38 | 218 | 94 |
| 211 with unknown reception | 17 | 9 | 148 | 37 |
| 12 with service but no direct sightline | 2 | 4 | 1 | 5 |
| 9 with a sightline but no service | 0 | 0 | 8 | 1 |

These are overlapping groups. A place represents its gazetteer coordinate, irrespective of how many people live nearby. Marindi scores stronger at both spacings. Pyr Village and all five remote highland centres score below at both. Distinct from the [16 km visibility check](NATIONAL.md#utilities-and-mobile-service), diffraction can deliver some signal behind an obstruction. A visible mast can also lack LTE.

## What changes the result?

[Place results](data/studies/radio/places.csv) give the strongest eligible downlink per `place_id,scenario`. Filter to a single scenario. The 100 m run matches the terrain spacing. The table counts raw estimates before the paired assessment.

| Scenario | What changes from baseline | Stronger | Marginal | Below | No eligible path |
| --- | --- | ---: | ---: | ---: | ---: |
| `baseline` | 24 data sites, 942.5 MHz, 30 m antennas | 118 | 78 | 219 | 0 |
| `radius_16km` | Apply the earlier radius to the 24 sites | 108 | 68 | 183 | 56 |
| `high_band` | 1,842.5 MHz, same power budget | 83 | 48 | 284 | 0 |
| `bare` | Remove woodland and settlement clutter | 230 | 59 | 126 | 0 |
| `low_power` | Reduce transmitted power by 6 dB | 88 | 51 | 276 | 0 |
| `raised` | Raise all 24 antennas by 10 m | 126 | 80 | 209 | 0 |
| `all_sites` | Add LTE to all five voice-only sites | 136 | 84 | 195 | 0 |

The unrestricted calculation tests propagation across the archipelago. Of the 196 baseline centres reaching at least marginal, 29 select a path over 16 km. With a 16 km limit, nine of those still qualify via another site. Where no site qualifies for calculation, `unmodelled` leaves signal fields blank. Longer paths deserve an uplink and cell configuration check.

### One retrofit at a time

Use [retrofit.csv](data/studies/radio/retrofit.csv) to compare separate placements. Each row keeps the better of the existing LTE network and one converted mast. A crossing starts **below −115 dBm** and reaches at least −115 dBm. Filter `both=1` for the same place crossing under both spacings. A blank flag means a nearby path fell outside the method. Some sites reach the same places, so gains cannot be added.

| Voice mast | Site ID | Comparable centres | Crossings at 100 m | Crossings at 50 m | Both |
| --- | --- | ---: | ---: | ---: | ---: |
| Turga | M-ST-0721 | 413 | 12 | 10 | 9 |
| Sorva | M-ST-0640 | 413 | 8 | 4 | 2 |
| Sarga | M-ST-0102 | 412 | 5 | 3 | 2 |
| Nor Village | M-ST-0187 | 413 | 1 | 4 | 1 |
| Meriso | M-ST-0582 | 413 | 1 | 4 | 1 |

The nine Turga candidates include Toryr, Falna, Belora and Kelyr with authored no service. The [station register](data/studies/radio/stations.csv) lists a grid connection with backup power and fibre backhaul at Turga. Check available power, backhaul, sector directions and local obstructions before inferring operational feasibility. The exercise assumes an additional carrier leaves the existing network unchanged.

### Why sampling matters

Repeating the baseline at intervals of at most 50 m on the **same** grids gives 66 stronger, 72 marginal and 277 below. The category changes for 92 places. Two more have a nearby LTE site outside the method's distance range. The paired assessment flags all 94 as uncertain. Agreement only covers this spacing test. In the 100 m calculation, 32 centres lie within 1 dB of a threshold, including 15 already flagged as uncertain.

Among the 21 sightline disagreements, Falva, Kerna, Falga, Rava, Fioro and Tamor change bins. Telek and Mirem have authored voice only. LTE estimates cannot resolve either voice claim. The other five data-service shadows reach at least marginal at both spacings. Eight visible gaps stay below.

At **Tamor**, the 11.98 km path from Carrowen Harbour scores −110.82 dBm. The last interior sample, 99.8 m from the phone, has no added clutter. At 49.9 m the finer profile instead samples 10 m of settlement clutter. That path falls to −128.42 dBm. Removing just this last interior obstruction as a diagnostic restores −110.90 dBm. Cala Harbour wins the finer calculation at −126.06 dBm. This is a reason to check near-receiver land cover. Neither grid resolves an individual wall or tree.

## How to read the model

1. **Sites and paths.** All 29 masts and 415 centres come from the national register. Five voice-only masts enter LTE estimates only in upgrades. Of 12,035 pairs, 12,032 fall within [ITU-R P.1812-8](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.1812-8-202509-I!!PDF-E.pdf). Its 250 m lower bound excludes the nearest links at Lurna (240 m), Holor (167 m) and Sarga (184 m, voice only). [Path data](data/studies/radio/paths.csv) retain those rows with blank losses. Remaining links at the same place are still computed. The 100 m columns record zone counts and distances from each terminal to the first sea crossing along the path. Blank coast distances mean no sea crossing.
2. **Terrain.** Uniform great-circle samples on Py1812's 6,371 km sphere use bilinear [bare ground heights](TERRAIN.md), nearest water class and nearest 400 m land cover. Sea is zero. Lakes keep their level and count as land for radio climate because they are too small for sea classification. Every land cell is within 31 nominal km of sea. Up to 100 m elevation it is coastal, otherwise inland. Zone changes are halfway between successive samples. Py1812 interpolates the ITU refractivity grids at the path midpoint using the fictional coordinates.
3. **Clutter.** P.1812-8 §3.2.1, equation (1d) and Table 2 assign representative heights at interior samples only. Settlement uses suburban 10 m and woodland 15 m. Open vegetation, farms, rock, water and extra land outside the coarser shore use zero. A narrow stream does not clear a cell. Both endpoints always use bare ground. Actual intervals exceed 46 m, above the recommendation's approximate 30 m minimum.
4. **Radio assumptions.** The nominal 900 MHz register uses the [Mauritius ICTA LTE band midpoints](https://www.icta.mu/documents/2026/03/Guidelines_Registration-to-setup_modify-base-station_Mar2023.pdf#page=13) for the two frequency runs. [ITU-R M.2292, Table 2](https://www.itu.int/dms_pub/itu-r/opb/rep/R-REP-M.2292-2014-PDF-E.pdf#page=9) supplies representative sub-GHz values. A 46 dBm carrier, 15 dBi peak gain and 3 dB feeder loss give 58 dBm sector EIRP. Assume equal power across [50 resource blocks in 10 MHz](https://www.etsi.org/deliver/etsi_ts/136100_136199/136101/18.08.00_60/ts_136101v180800p.pdf#page=66) of [12 subcarriers each](https://www.etsi.org/deliver/etsi_ts/136200_136299/136211/15.14.00_60/ts_136211v151400p.pdf#page=102), with no reference boost. Subtract 10 log₁₀(600), apply −3 dBi handset gain and 4 dB body loss. Estimated reference signal received power in dBm is **23.2185 minus basic transmission loss in dB**. Use vertical polarization, 1.5 m receiver height, 50% time and 50% locations. All directions receive peak sector gain, an optimistic simplification.
5. **Thresholds.** The outdoor LTE levels in [Ofcom's 2023 methodology, Figure 3](https://www.ofcom.org.uk/siteassets/resources/documents/research-and-data/multi-sector/infrastructure-research/connected-nations-2023/connected-nations-2023-annex?v=382002#page=12) motivate stronger at −105 dBm or higher and marginal down to −115 dBm inclusive. The UK service probabilities do not transfer. [Arcep's Réunion campaign](https://www.arcep.fr/actualites/actualites-et-communiques/detail/n/qualite-de-service-mobile-la-reunion-2025-161025.html) measures actual usage separately. Solmara has no field observations. This model omits interference, congestion, uplink, indoor penetration, antenna patterns, network failures and carrier eligibility.

## Reproduce the study

Use a private working directory outside the Atlas for dependencies. Extract [Ivica Stevanovic's Py1812 8.0 source](https://github.com/eeveetza/Py1812/tree/6c9061dd022e93c84169059a016643926ce89964), retaining its tests. Download [the ITU digital maps](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.1812-8-202509-I!!ZIP-E.zip) and the [Study Group 3 validation archive](https://www.itu.int/en/ITU-R/study-groups/rsg3/rwp3m/Software%20Products/P_1812_8.zip) separately. Keep those products local under the ITU terms. The commands below follow the [upstream map preparation](https://github.com/eeveetza/Py1812/blob/6c9061dd022e93c84169059a016643926ce89964/README.md#integrating-itu-digital-products) directly from the ZIP.

Set `PY1812_ROOT` to the extracted source tree, `ITU_MAPS` to the maps ZIP, `ITU_REFERENCE` to the validation ZIP and `RADIO_ENV` to a new environment path. Run from the Atlas root with Python 3.14.

```sh
uv venv --python 3.14 "$RADIO_ENV"
uv pip install --python "$RADIO_ENV/bin/python" numpy==2.5.2 scipy==1.18.1 pillow==12.3.0
export PYTHONPATH="$PY1812_ROOT/src"
"$RADIO_ENV/bin/python" -B - "$ITU_MAPS" "$PY1812_ROOT/src/Py1812/P1812.npz" <<'PY'
import sys
from zipfile import ZipFile
import numpy as np

with ZipFile(sys.argv[1]) as archive:
    grids = {k: np.loadtxt(archive.open(k + ".TXT")) for k in ("DN50", "N050")}
with open(sys.argv[2], "xb") as target:
    np.savez(target, **grids)
PY
"$RADIO_ENV/bin/python" -B scripts/radio_paths.py NEW_DIRECTORY --reference "$ITU_REFERENCE"
"$RADIO_ENV/bin/python" -B tests/radio_paths.py
```

The [calculation](scripts/radio_paths.py) refuses existing output directories. It checks the Python implementation and ITU map fingerprints, then all 63 upstream field-strength examples across 19 profiles. With `--reference` it also compares all 63 losses to the ITU archive. Maximum errors were below 5 × 10⁻⁹ dB and 5 × 10⁻⁸ dB respectively. The [audit](data/studies/radio/audit.json) records inputs, assumptions and checks. The [tests](tests/radio_paths.py) rebuild the CSVs, verify the winning paths and recompute the upgrade counts. These checks establish numerical consistency of the implementation. Local accuracy remains unknown.
