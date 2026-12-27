# Which service can a resident use?

Start with the [combined directory](data/reconciled/directory/combined.csv) for Solmara's 2,393 service sites. Use [offerings](data/reconciled/directory/offerings.csv) to count services by district. Pyr Island School (`SC-005`) has one entrance and two offerings, primary and lower secondary. This explains why the directory contains 2,394 offerings. A site record does not establish opening hours, staffing on a particular day or a feasible trip.

The directory brings together the fictional country's permanent registers, the P2 school plan and the [I1 infrastructure scenario](INFRASTRUCTURE.md) on G2. It preserves all 70 story sites. The banks, cash agents, ATMs and markets retain their I1 locations, hours and host relationships. The build changes no homes, household members, roads, doors or travel simulations.

## Find a facility or a counter

For a permanent health facility or civil counter, join `site_id` to the [register](data/reconciled/directory/sites.csv). It gives 14 hospitals, 102 health centres, 145 nursing stations and 22 civil registration counters. Use that table for beds, nurses, midwives, assigned residents and registrar IDs. In the combined directory, the health columns `link` and `mobile` carry the referral destination and facility connection. A connection can be fixed or radio. The separate `outdoor` field describes I1 outdoor conditions where available.

- **26 established entrances** retain A4 door coordinates and I1 appointment and opening assumptions. Their G2 stop and entrance may differ. The register gives both points and their separation.
- **257 additional register entries** replace hypothetical I1 locations. Select `source=register` and `position=point` for these entries. Longitude and latitude locate the illustrative site. The G2 journey ends at the settlement stop. The remaining approach, opening hours and appointment supply are unknown.
- The [I1 comparison](data/reconciled/directory/i1_crosswalk.csv) pairs each previous service with a register entry within its district. Of the 257 replacements, 179 share the previous settlement and 78 use a different one. Even a shared settlement supplies no evidence of a common building or schedule. Visiting teams remain separate from permanent counters.

For example, Marindi Community Health Centre (`HC-001`) retains its entrance and refers to `HF-002`. Falyr Health Centre (`HF-014`) has a register point and a settlement stop. Its former planning slot supplied a hypothetical schedule. Leave the time of a completed visit open.

## Compare school plans

The [P2 school plan](data/reconciled/population/schools/places.csv) assigns 620 primary and 242 secondary offerings. Nine named schools account for ten offerings. The [placement comparison](data/reconciled/directory/school_changes.csv) covers the other 852 placements and their predecessors. Filter by action before counting.

| Action | Count | Interpretation |
| --- | ---: | --- |
| Retained | 804 | Same settlement, level, teaching band and ordinal. The I1 ID, original planning note and assumed hours remain. |
| Retired | 48 | The previous slot no longer appears in the P2 plan. |
| Added | 48 | A new P2 ID at the settlement centre, without a door or timetable. |

The changes affect 31 primary and 17 secondary allocations in each direction. They describe an alternative plan. They provide no evidence of individual schools moving or closing.

## Check the counts

In [offerings](data/reconciled/directory/offerings.csv), `district_control=1` selects 2,334 offerings. Group by `district_code` and `service` to reproduce all eleven categories in the [twelve districts](data/country/districts.csv). The remaining 60 include 44 markets and 16 other services outside those totals. Across the full directory, 321 sites have no assumed hours. Blank hours mean unknown.

The [build summary](data/reconciled/directory/inventory.json) records site and offering counts and the I1 input checksum. Call `reconcile_inventory.build(data, folder)` with the Atlas data directory and a fresh reconciliation stage after building the permanent register, I1 comparison and P2 schools. The builder writes four files under `folder/directory/` and refuses to replace existing files. Run `mise exec -- uv run --no-project python -B tests/reconcile_inventory.py` from the source root to test the installed inputs.
