# Orvan between two homes

**Can a visiting team arrange a meeting without learning where a family sleeps?** Open [Orvan in 2026](data/reference/Growth.html#ST-0904/2026), expand **When a hamlet moves** and slide through the nights of 4 to 19 May. The [growth model](GROWTH.md) shows the village. The two exercises change counts in the side panel, leaving the register untouched. The field house and the relocation sites have no coordinates. The appointment is a discussion prompt.

![Four households move in two groups](data/growth/Uplands.png)

## What exists today

In the [2026.8-A4 register](REFERENCE.md), Orvan (`ST-0904`) has 186 main sites with unnumbered doors. Of these, 180 serve housing, five have mixed uses and one serves an office. The 185 occupied doors account for [189 households and 1,020 residents](data/reference/addresses/settlements.csv). Paths connect the terraces to trails. The current model does not resolve every step. The atlas models seasonal travel and a separate storm shelter exercise. It does not define an ethnic group or a recurring cycle of field residence.

## A fortnight above the village

Find the [original door](data/reference/addresses/Addresses.html#ST-0904/D-0904-100271) labelled **190 m east of the garden steps**. The synthetic household `HH-1307314` has five residents in unit `U-D-0904-100271-1`. Imagine that two stay by a distant garden during harvest to avoid the daily return climb. Three remain in Orvan. One of the two comes back for a visiting service and spends the night. The family chooses **The meeting tree** (`K-0904-00002`) for the appointment and declines to map the garden.

| Nights in 2026, both dates included | Village home | Field house | What changed |
| --- | ---: | ---: | --- |
| 4 May | 5 | 0 | All sleep at home |
| 5 to 10 May | 3 | 2 | Two walk up |
| 11 May | 4 | 1 | One returns for the visit |
| 12 to 18 May | 3 | 2 | The visitor walks back up |
| 19 May | 5 | 0 | Both return home |

These are invented dates and roles. A daytime appointment alone would leave the overnight count unchanged. During the 14 nights from 5 through 18 May, expect **43 village nights and 27 field nights** across the five people. The usual count stays at five throughout. A team looking only at the village door on 6 May could miss two people even with a perfect map.

## A hamlet changes site

Select **Four households relocate**. This separate version uses four household sizes from the same register. Two households with nine residents change their usual base on 8 May. The other two with 13 residents follow on 14 May. The group still has 22 members. On 17 May one person sleeps at the old site. A headcount there would find a resident of the new site.

In [the nightly counts](data/reference/orvan-nights.csv), filter to one scenario and day. Never sum the two alternatives. The field case uses the village as `first` and the garden house as `second`. The shift uses the old and new hamlet sites respectively. The three overnight counts `first`, `second` and `unknown` add to `usual`. Of that total, `usual_second` ordinarily live at the second site. The test rejects overlapping stays and counts a missing stay as unknown. These are aggregate scenarios within Orvan. No ethnic classification, new village code or eligibility rule follows.

## What did the agricultural register miss?

Compare the [two garden seasons](data/reference/orvan-gardens.csv) separately from the nights. In 2025 plots A and C are cultivated. In 2026 A lies fallow, B comes into use and C continues. Cultivation stays at two plots in this fictional example. Recorded cultivation falls from two plots to one. The office knows A but lacks a current observation. B has no entry in either season.

For an office view filter out rows marked `no entry`, omit `scenario_use` and read only `recorded_use`. Blank means unknown. For a simulation audit compare both columns. The three exercise IDs are independent of cadastral parcels. Neither the number of registered homes nor an overnight location identifies a cultivator, title, area, yield or plot boundary. The [2016 Federated States of Micronesia agricultural census manual, p. 35](https://www.fao.org/fileadmin/templates/ess/ess_test_folder/World_Census_Agriculture/WCA_2020/WCA_2020_new_doc/FSM_ENG_MAN_2016_2017.pdf#page=35) illustrates why enumeration asks about land operated across ownership arrangements. No undercount rate is inferred for Solmara.

## How to test a future service

1. Keep the existing household, unit, building and settlement IDs. Give each fictional participant and the field house a stable scenario ID. Record dated stays separately from usual residence. Start each stay on the first night and end it before the first night away. Reuse the field house ID next season even if its label changes.
2. Count each participant once per night. Flag overlapping stays for review and retain unknown whereabouts as unknown. Do not copy the household into a second occupancy row, add [weighted origins](HOMES.md) or count a meeting point as a home. Replaying a visit offline must leave all totals unchanged.
3. Offer the same service if someone declines to identify a second site. With permission, give the visiting team only the agreed landmark and time. Let the household change or withdraw that arrangement. Keep appointments and individual movements off public maps and out of shared offline exports. Without a verified approach, leave field travel time unknown. A missed visit supplies no evidence of a move, ineligibility or intent.

Run variations independently. **Shifting cultivation** rotates cultivated and fallow plots and can occur with everyone sleeping in the village. **Relocation** changes the usual home from an effective date and can leave an older site in use. **Displacement** involves a forced departure and can occur without a new usual home. Test a blocked trail separately from all three. No single pattern follows from elevation.

## Why these distinctions matter

- [James C. Scott, *The Art of Not Being Governed*, preface and p. 11](https://asiasociety.org/sites/default/files/inline-files/JamesScott_The_Art_of_not_being_governed.pdf#page=9) asks how mobility can preserve autonomy in the uplands of Southeast Asia. Scott himself limits the historical argument to roughly 1950. [Jean Michaud](https://www.cambridge.org/core/journals/journal-of-global-history/article/editorial-zomia-and-beyond/1794862D91856B784DF02961EB9D11A6) describes long histories of trade across those mountains and questions who uses the regional label. People can choose which connections they want. A remote address tells us little about those choices.
- [Olivier Évrard and Yves Goudineau, *Planned Resettlement, Unexpected Migrations and Cultural Trauma in Laos*, especially p. 952](https://data.opendevelopmentmekong.net/dataset/7ca51e9c-0bbe-4f3c-ba70-8f0057ef682d/resource/f1b979b3-e732-4527-863a-25111bffcf96/download/planned_resettlement_unexpected_migratio.pdf#page=16) describe seasonal field dwellings alongside stable villages and continued use of old sites after official resettlement. The exercise borrows the possibility of two bases. Its duration and household split are fictional.
- [La Poste’s account of Mafate on Réunion](https://www.lapostegroupe.com/fr/actualite/cyril-maillot-33-ans-rene-claude-augustine-40-ans-deux-postiers-extraordinaires) gives an island example of regular delivery on foot. It informs the visiting round. It provides no estimate of seasonal residence in Orvan.
