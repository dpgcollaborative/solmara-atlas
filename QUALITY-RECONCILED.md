# Reading the service symbols

In Rivesa, the civil registration office (`CR-012`) and nursing station (`HF-238`) appear just 7.2 m apart. They are separate services. Both journeys end at the Rivesa settlement stop. Neither service has a verified entrance.

The [point audit](data/reconciled/directory/point_quality.csv) checks all 283 permanent health and civil registration symbols against the [illustrated story map](stories.html#map). Join to the [directory](data/reconciled/directory/sites.csv) by `site_id`. The [summary](data/reconciled/directory/point_quality.json) gives the counts and distance limits.

**29 points merit a closer look.** Sixteen are within 6 m of a road or trail line, seven are in a park, four are in a garden and the two Rivesa symbols are within 41 m of each other. The checks also cover streets within 5 m, rivers within 16 m, lakes within 12 m and points outside their settlement's built-up outline. The proximity check includes the original service and household symbols, counting shared IDs once.

Use `status=review` to find these points. Read `issues` and `nearby_ids` as lists separated by `|`. A `clear` result means the symbol passed these drawing checks. The audit makes no claim about G2 building occupancy, route feasibility or the availability of care.

## Three different distances

- `shift_m` measures the change from the published point. All [19 adjustments](data/source/services/placements.csv) put a symbol back inside its settlement and passed the checks. This audit leaves every point in place.
- `offset_m` measures the distance from the current symbol to its G2 route stop. For Navaro Mother and Child Hospital (`HF-214`), the symbol moved 1,453 m. Its stop remains 3,369 m away.
- `door_offset_m` measures the distance to the linked A4 door. A blank means the door is unknown.

All three are straight-line measurements in WGS84 / UTM zone 44S. For journey assumptions see [service access](SITES-RECONCILED.md).
