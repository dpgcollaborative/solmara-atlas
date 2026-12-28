# One birth across three services

Open the [offline walkthrough](data/partner-demos/index.html) in a browser. Choose a day and compare what the clinic, registrar and welfare officer can each establish. All data are fictional. The walkthrough makes no requests to a live system. Its downloads include the full exercises, so use the day view for a reveal and the files for training.

## A ten-minute demonstration in Marindi

1. On 1 January 2026, Elvessa Corgan is one of four members of household HH-0000001. On 3 February she visits the community health centre.
2. On 12 March the hospital records the delivery and sends a notification. E-012 and E-159 describe one birth. Pause on 16 March. There is still no evidence of receipt and no registration in the story.
3. On 17 March the civil office records the registration. The story supplies no certificate number. The January household is still unchanged.
4. On 24 March the welfare office adds Nela and opens one draft Child Support Grant membership. Try the civil check. An authorised match can answer whether the child is registered and under five. Change the outcome to unavailable, unmatched or refused. None of those responses answers either question. No response awards a grant.
5. On 23 April the six-week vaccination visit belongs to the child. P-001 remains the mother. The clinical follow-up cannot change a social programme decision.

Use [dated expectations](data/partner-demos/checkpoints.json) and [civil check examples](data/partner-demos/checks.json) as test results. The fifth birthday is a different fictional child. These examples carry no legal authority. They are neither event submissions nor a shared person register.

## Run a product session

| Start here | Task | Operator instructions |
| --- | --- | --- |
| [DHIS2](data/partner-demos/index.html#dhis2) | Check service capacity, compare school shifts on Pyr and in Marindi, then correct a clinic report after the 2025 cyclone. | [Aggregate files](data/partner-demos/dhis2/README.md), [climate and islands](data/partner-demos/dhis2/islands-guide.md) and [optional Tracker sequence](data/partner-demos/dhis2/tracker-guide.md) |
| [OpenCRVS](data/partner-demos/index.html#opencrvs) | Locate the hospital and registration office. On Pyr, replay a lost reply and a spelling change without creating another declaration. | [Locations, 2026 statistics and UUID checks](data/partner-demos/opencrvs/README.md) |
| [OpenSPP](data/partner-demos/index.html#openspp) | Compare January membership with March intake and repeat the intake without adding a second child. | [OpenSPP 19 wizard and extract](data/partner-demos/openspp/README.md) |

Use isolated training environments. Read the relevant guide before loading a file. The three systems work independently. For a Registry Stack presentation, start at the [civil check on 24 March](data/partner-demos/index.html#marindi/2026-03-24). Have the civil authority answer the two questions for an authorised purpose. Keep the programme decision with the welfare office. The example shows the expected answers, without requiring Registry Stack or configuring an exchange.

## Compare the inputs

The [manifest](data/partner-demos/manifest.json) pins G2 geography, P2 services and the first infrastructure history. January totals refer to the opening snapshot. Earlier examples use current location identifiers and selected historical observations or assumptions. They do not reconstruct an entire country in an earlier year. A centre is a travel proxy. Only an entrance is tied to a door. The DHIS2 and OpenCRVS directories agree on 261 health sites. OpenSPP uses a small named sample. No 2026.4 population rows enter the P2 extract.

From the unpacked package run `shasum -a 256 -c SHA256SUMS`. In the Atlas checkout run `uv run python scripts/partner_demo.py check` to compare the installed package with a fresh build. Use `uv run python scripts/partner_demo.py build PATH` for a new directory. The builder refuses an existing destination.

To compare an OpenSPP installation without changing it, run `uv run python scripts/partner_demo.py check --openspp /path/to/spp_demo_solmara` in the Atlas checkout. The four P2 extract files must match byte for byte. After loading a training system, use the [DHIS2 export check](data/partner-demos/dhis2/README.md) or the [OpenCRVS ID check](data/partner-demos/opencrvs/README.md) to verify the result. Neither checker needs a connection or credentials.

The product exercises are independent. The DHIS2 files were read back in an isolated 42.7.1 instance. The OpenSPP 19 wizard was exercised on fresh and upgraded samples. The OpenCRVS countryconfig and Core parsers were exercised separately with the seeds. A running country deployment, its field permissions and offline device sync still need verification before demonstrating a connected workflow.

Solmara Atlas by DPG Collaborative. [Apache 2.0 licence](data/partner-demos/LICENSE) and [Azgaar notice](data/partner-demos/Azgaar-MIT.txt).
