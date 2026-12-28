# OpenSPP household rehearsal

Use the Solmara add-on with OpenSPP 19 in a disposable, single-company training database named `solmara_demo` or `solmara_demo_` followed by a unique suffix. Keep external integrations off. Use a date on or after 24 March 2026. Set the trainer’s profile to Solmara time, UTC+05:00 (`Etc/GMT-5`), so membership start dates display on the intended day. Start with no sample data. Install `spp_demo_solmara` version `19.0.1.1.0` with its dependencies. Use a Settings administrator with full area access and permission for the Registry configuration menu.

## Show two different moments

1. Open **Settings > Registry > Configuration > Solmara Demo**. Keep **2026.8-P2** selected. Choose **January Household**. Find four people in the Participation tab for HH-0000001 in Marindi. There are nine households and 24 people in the six settlements of this sample.
2. On 12 March a hospital records Nela’s birth. The civil office registers it on 17 March. Neither event changes the January registry. The Marindi intake desk acts on 24 March.
3. Return to the wizard and choose **March Intake**. Nela becomes the fifth member and the 25th resident. Check for one **Draft** membership in Child Support Grant. Stop at Draft. Leave **Verify Eligibility** and **Enroll** untouched. There is no decision, entitlement, cycle or payment. OpenSPP displays ages using its own current clock.
4. Repeat March and verify the same record opens. January now opens the updated household. It cannot rewind the database. Use another clean database for the original **2026.4** edition with eight households and 22 people. Never mix the editions.

## Check the input

The add-on includes these exact files in `spp_demo_solmara/data/`. Compare their SHA-256 digests with the four `openspp/*.csv` entries in the package’s `SHA256SUMS` before rehearsal. The wizard reads the bundled data. Do not separately import these CSVs through the user interface.

- [Households](households.csv) give the January group and settlement keys.
- [People](people.csv) gives January members. P-001 identifies the mother. The source supplies no global identifier for Nela.
- [Gazetteer](solmara-gazetteer.csv) gives six settlement paths under XS.
- [Timeline](timeline.csv) gives the four dated steps. E-014 is the welfare action at SW-001. The civil check in the shared walkthrough is a separate exercise. No civil, clinical or payment system is called.

The sample tests membership and replay. It cannot support a population estimate or a conclusion about programme eligibility.
