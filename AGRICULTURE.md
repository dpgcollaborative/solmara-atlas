# Agriculture in Solmara

[Open the field notebook](data/agriculture/index.html) · [Inspect all 415 places](data/agriculture/coverage/places.csv) · [Open the fields in GIS](data/agriculture/land/fields.geojson) · [Inspect the exceptions](data/agriculture/registers/review.csv)

**2026.8-AG1** is an independent exercise for registry designers and agricultural officers. G2 supplies the map, P2 supplies the population and named story records, and I1 supplies livelihood examples. All three remain unchanged. The reference date is 1 January 2026. The exercise adds invented registrations, operating claims and crop reports. Every person, organisation, quantity and place in the demonstration is fictional.

Solmara has enough detail for a field registration and seasonal reporting pilot. A national count of farmers, irrigated holdings, livestock or production would require new observations. The [coverage notes](AGRICULTURE-COVERAGE.md) explain the difference between a livelihood zone and a farm. The [land notes](AGRICULTURE-LAND.md) explain how the GIS screen works. A map search finds 844 outlines in three communes in one district. By proximity these group around 14 settlements. The other 401 have no assigned field outline. That is a gap in mapping. It says nothing about how many people farm.

## Run a five-minute demonstration

1. Open **Two claims**. Select **12 Dec 2025**. Galel has one recorded operator on field MV-0169, and report S05 can be counted. On **1 Jan 2026** a claim received on 18 December also covers the November start. Both claims stay on file. The January exercise holds the report for a hearing. Ask what could establish the right to cultivate.
2. Open **Partial harvest**. Two growers share a customary holding. Count 12,000 m² sown once. The sample calculation uses 7,500 m² net harvested, or 0.75 ha, multiplied by an invented 3,520 kg/ha. The result is 2,640 kg of paddy. The remaining 4,200 m² of sown area outside the gross harvest provides a question for an assessor. There is no measured cause of loss or insurance decision.
3. On the same field choose **Correction**. Moving between dates replaces 10,500 m² with 11,500 m² for the rainy season. A separate **Area mismatch** leaves a different report on hold. The prepared area exceeds the mapped outline by 283 whole square metres. Recheck the unit, boundary and adjacent field before accepting a change.
4. **No water** records a fallow season. **New tenant** keeps two adjacent leases on the same field in different seasons. One holder's harvest cannot be transferred to the next.
5. In **Unmapped farm**, the Salvane partnership can register without a field polygon. Follow the April consignment. The evidence records delivery to AG-001, onward shipment, then a later purchase at MK-001. The purchase has no lot ID. It cannot prove the identity of the beans. The [three events](data/agriculture/registers/beans.csv) belong to a later scenario.

## What the three registers can answer

| Responsible office in the exercise | Question | Scope and limits |
| --- | --- | --- |
| [Producer registration](data/agriculture/registry-stack/producers/registry.yaml) | Which person or partnership registered? | Six registrations. Five exercise parties have no invented link to an existing resident. F06 refers to the established P2 partnership B-002. The two owners and the business count as different entities. |
| [Agricultural land](data/agriculture/registry-stack/land/registry.yaml) | Which field, and who claims to operate it during a given interval? | Six parcels classified as paddy or non-paddy and nine operating interests. An interest uses a captured local parcel UUID and an external producer key. A customary, tenant or occupier claim conveys no cadastral title. |
| [Seasonal cultivation](data/agriculture/registry-stack/cultivation/registry.yaml) | Which screened report is current for a given field and season? | Six current reports from nine receipts. The accompanying files retain two unresolved reports and one replaced original. The register does not adjudicate disputes. |

Both agricultural land classes share one steward and common field IDs in this pilot. Separating them into two deployments would be useful if their authority or disclosure rules diverge. Holding codes in these records identify an operating unit under the land office. One holding can span fields. An inventory of all holding assets is outside the pilot.

## Try the Registry Stack projects

Use Registry Stack 0.59.0 with local Docker available. The [producer](data/agriculture/registry-stack/producers/dev.yaml), [land](data/agriculture/registry-stack/land/dev.yaml) and [cultivation](data/agriculture/registry-stack/cultivation/dev.yaml) projects contain native authoring files, synthetic district officers, schema tests and development journeys. Run these commands from the kit directory containing this guide. In an Atlas checkout that directory is `data/agriculture`.

```sh
rstack breg check registry-stack/land --deny-warnings
rstack breg check registry-stack/land --file registry-stack/land/tests/journeys.yaml --deny-warnings
rstack dev check registry-stack/land --deny-warnings
rstack dev start registry-stack/land --ttl 10m
```

Choose a fresh exercise directory and a local development environment without a configured external database. Repeat for `producers` and `cultivation`. Each project is independent. A run creates synthetic data, checks readback and expects cross-district reads and duplicate keys to fail. Stop each run with `rstack dev stop RUN_ID` using the ID it returned. Managed data can persist after stopping. Use a fresh project copy for a pristine replay.

Across the three projects a full replay makes 27 creations, checks 27 reads, conceals four records from another district and refuses four duplicate writes. The projects grant the named district registrar creation and individual reads only. BReg supplies native UUIDs and recording time. The exercise's dated facts retain their original source dates. Cross-office identifiers are scoped business keys. The batch builder checks their joins before generating journeys. There is no live cross-office lookup, Evidence exchange, case review, payment, eligibility rule or production import. A direct API write outside this prepared batch cannot rely on its domain checks. The simulated review queue and earlier snapshot are portable files, not BReg history retroactively written into a live service.

## What informed the design

| Documented practice | Solmara choice |
| --- | --- |
| The Ministry’s [agriculture architecture, pp. 85–86](https://agrimin.gov.lk/wp-content/uploads/2026/01/SL-GAEA_V1.3.pdf#page=85) describes Geo Govia’s farmer, paddy and non-paddy databases and field mapping. It also distinguishes a separate input distribution system from planned crop monitoring. | Keep an independent registration key, the type of land and the field outline. A programme can request a purpose-specific answer later. A mapped field alone establishes no entitlement. |
| Sri Lanka’s [2000 Agrarian Development Act, s. 53](https://www.documents.gov.lk/view/acts/2000/8/46-2000_E.pdf#page=48) distinguishes roles and provides for changing entries. | Preserve intervals and conflicting reports. This historical precedent informs the example. No Sri Lankan legal rule, modern identity requirement or appeals deadline transfers to Solmara. |
| The [Department of Census and Statistics](https://www.statistics.gov.lk/abstract2025/chapter5) describes parcel listing by season, joint cultivation and yield sampling. The [Maha statistical bulletin](https://www.statistics.gov.lk/Resource/en/Agriculture/paddystatistics/PaddyStatsPages/2024_25_Maha.pdf#page=12) distinguishes gross area and net yield. | Use the field-season as the accounting unit, with separate cultivator links. Solmara uses its own rain calendar. An example yield cannot be extrapolated to another field. |
| The [insurance](https://agrimin.gov.lk/wp-content/uploads/2026/01/SL-GAEA_V1.3.pdf#page=91) and [seed sections](https://agrimin.gov.lk/wp-content/uploads/2026/01/SL-GAEA_V1.3.pdf#page=109) describe institutional records and target integrations. [Seed Certification Service](https://doa.gov.lk/scs-services/) describes inspection and certification. | Keep a variety, seed lot, planting, damage report, loss assessment, policy decision and disbursement distinct. None is automatic. This kit does not assert that a planned interface operates today. |

## Read the records

- [Producer applications](data/agriculture/registers/producers.csv) use the pair `party_authority` and `party_key`. The registration ID belongs to this pilot. A P2 business link does not give the business rights to any land.
- [Field classifications](data/agriculture/registers/plots.csv) join [G2 outlines](data/agriculture/land/fields.csv) by exact `field` to `field_id`. Areas in the register are truncated once from hectares to whole square metres for the exercise. The inventory preserves the more precise area. Agricultural class and water supply are invented independently of appearance or distance to a river.
- [Operating interests](data/agriculture/registers/claims.csv) have inclusive `since` and `through` dates. `recorded` is the exercise office's receipt date. The exercise selects claims covering the observation day and known by the reporting date. Two claims under one holding can coexist. An unresolved contest between holdings sends a report to review. A recorded interest is a claim, even when uncontested.
- The [nine receipts](data/agriculture/registers/statements.csv) explicitly record `observed` and `recorded`. The dry season runs from May through October 2025. The rains run from November 2025 through April 2026. Blank measurements are unobserved or inapplicable. `prepared_m2`, `sown_m2`, `harvested_m2` and `net_m2` have different denominators. Only the paddy example includes a sampled yield. `water=scheme` is a report of use. No canal or scheme membership has been established.
- Compare [12 December](data/agriculture/registers/history.csv) with [1 January](data/agriculture/registers/ledger.csv). The office knew seven countable reports in December and six in January. S09 supersedes S07. S05 moves to review. S06 enters review on receipt. The [exception file](data/agriculture/registers/review.csv) keeps those reasons separate. The earlier comparison uses the same geography. It cannot establish that the January field boundaries were unchanged historically.
- The [map](data/agriculture/index.html) uses the G2 chart for cartographic outlines, A4 lanes and small symbols for structures within 460 m of mapped plots. Colours separate adjoining fields. Dashed blue indicates intermittent flow. The chart cannot resolve a legal boundary, path right or irrigation delivery. The [field inventory](data/agriculture/land/fields.csv) uses the original analysis geometry for measurements.

## What to collect before expanding

| Question to ask in the field | Record separately | Demonstration to keep |
| --- | --- | --- |
| Who manages this operation and with whom? | Holding, registration, representative authority, start and change dates, household or organisation links with a stated purpose. | A partnership with no mapped parcel, a joint family holding and a hired worker who has no right to apply on behalf of the grower. |
| Which land is in use? | Named plot, mapped boundary or an explicit missing boundary, area basis, survey date, claimant, disputed use, evidence, decision and correction history. | A tenant switch, overlapping claims and an applicant without proof of title. |
| Was water available when needed? | Scheme and command area, connection, water turn, scheduled volume, measured delivery, outage and date. | A fallow field near a seasonal stream, a missed delivery and a grower using another source. |
| What was planted and lost? | Crop code, mixed crop components, variety, planting window, sown area, harvest, sampling design, seed lot and evidence of loss. | A revised return, mixed planting without double counting, a failed crop and an unknown outcome. |
| Which animals are kept where? | Premises, keeper, dated group count and species. Track individual tags, movements, veterinary events and permits separately. | Animal and herd totals differ, the keeper changes, or a permit is issued but movement remains unconfirmed. |
| Can a downstream service act? | Office, purpose, minimum answer needed, authority, source key and revision, observation date, decision, redress and payment reference. | Two claims on one field, a failed visit, an accepted correction and a retry without a duplicate payment. |

For national coverage, first build a holding list that can include unmapped and landless operations. Test it in the valley, Osnor, an upland settlement, a coastal village and an outer island. Sample independently of the field polygons. Measure omissions, duplicates and disputed links before using expansion weights. Keep nonresponse and seasonal absence separate from zero production. The best next integration is a water-turn record followed by an independently reviewed loss assessment. The same field can then demonstrate both adequate delivery and a service failure.

## Rebuild from the Atlas checkout

The source lives under `agriculture/` and `scripts/agri_*.py`. The archive contains the ready projects and data. A full rebuild also requires the original G2, P2, I1 and country data, a GIS Python environment with GDAL, PyProj, NumPy, Shapely 2.1 and PyYAML, plus the Atlas scripts. Use a fresh destination. The builder checks the selected sources, field digest, ID joins, date ordering, area relationships and output links. The digest check deliberately stops if the mapped field inventory changes. Re-examine the six sites and their area decisions before adopting another edition.

```sh
python -B scripts/agri_release.py build NEW_FOLDER
python -B scripts/agri_release.py verify NEW_FOLDER
python -B scripts/agri_release.py package NEW_FOLDER --zip NEW_ARCHIVE.zip
```

[Edition and parent checksums](data/agriculture/agriculture.json) · [File checksums](data/agriculture/SHA256SUMS)
