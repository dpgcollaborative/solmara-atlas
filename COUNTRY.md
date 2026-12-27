# Life in Solmara

On a market morning in Marindi, Elvessa Corgan sells beans from the Salvane family’s farm in Osnor. Marindi Santos, who wants to open a lunch counter, stops to ask about prices. At home, Elvessa and Torv are getting their daughter Lina ready for school. Their second child is due in March.

Use [the families](data/country/households.csv) to choose a story, [the service directory](data/country/services.csv) to find a service and [the district figures](data/country/districts.csv) to see how many people and facilities belong in a larger demo. The [January budgets](HOUSEHOLD-ECONOMY.md) show where the money comes from and what a missed ferry costs a family. All people, institutions and events are fictional. The starting date is **1 January 2026**.

## The country in brief

The Republic of Solmara occupies three volcanic islands in the Indian Ocean. Navaro is the capital and main port. Ferries connect Nor and Pyr to the main island. A chain of summits runs south from Vestrel (2,470 m) into Lydessa (3,000 m and 2,410 m).

South-east trade winds bring more rain to the eastern slopes. In the north, water from the hills around Fenyr reaches Lake Brenna in Eastmere and flows out along the Brenna River. On the drier north-west side, the Marindi River passes the town market and enters Lake Indara amid irrigated fields. Both [rivers](RIVERS.md) reach the sea.

| Measure | Baseline |
| --- | --- |
| Population | 1,318,200 across 7,631 km² of administrative area including the lakes, about 173 people per km² |
| Land and water | 7,616 km² of land. Lake Brenna covers 9.51 km² and Lake Indara 4.86 km². National totals are rounded independently |
| Households | 313,233, averaging 4.2 people |
| Urban and rural | 630,600 urban (47.8%) and 687,600 rural |
| Age | 425,397 under 18, including 116,312 under five. 91,283 aged 65 or over |
| Annual estimates | 23,728 births and 9,227 deaths |
| Administration | 4 provinces, 12 districts, 66 communes, 415 named places |
| Language and time | Esperanto is the national language. Esperanto, English, French and Arabic are co-official. Local time is UTC+05:00 year round |
| Money | 1 Solmaran stelo (XSL) equals 100 cendoj. A day of casual farm work pays about 300 stelo |
| Calendar | Three school terms from late January to early December. Rainy season from November to April. Fiscal year starts 1 July |

The [gazetteer](data/administrative/solmara-gazetteer.csv) supplies the population and household counts. Add the households in each place before calculating the average. Dividing by the rounded 4.2 would introduce 624 extra households. The port city, market town and eleven towns count as urban. A village can be a busy district centre and still count as rural.

## Choosing a language

Open the map in English, French, Esperanto or Arabic. English is the default for presentations. Arabic reads right to left. A resident’s preferred language is a separate choice for correspondence. Elvessa prefers Esperanto and Torv prefers English, even though they live together. A presenter can follow Elvessa in French without changing what she asks the registrar to use.

For a certificate or notice in a scenario, offer any of the four official languages. Keep the spelling of personal names, place names and identifiers stable. Each partner product needs its own document templates and translations. The preferences in [people.csv](data/country/people.csv) are fictional examples. They do not estimate how many people speak each language.

## Where people go

**Marindi** has 62,800 people in town, 69,944 in its commune and 194,400 in its district. Use the town for a school walk, the commune for a flood response and the district for a hospital referral area. The town serves growers from outside its district too. The cooperative collects produce in Osnor for onward sale in Marindi.

The Corgans live north of the river, west of the market. The fields extend beyond the town. From the same home, Lina can walk up the street to school while Elvessa crosses town to the hospital. Rain slows both walks.

**Use [G2 facility trips](data/reference/facility-travel.csv) in new demos.** The route to the market now follows the same streets in both seasons. The other two examples below start at the settlement centre and end at a specific service entrance.

| Current journey | Dry season | Rainy season |
| --- | ---: | ---: |
| G2 · Corgan home to Market Hall `MK-001`, on foot | 709 m, 11.5 min | 709 m, 15.9 min |
| G2 · Orvan to Carrowen District Hospital `HF-004`, on foot | 343.6 min | 514.4 min |
| G2 · Pyr Village to Carrowen Civil Registration Office `PS-004`, mixed with ferry | 240.0 min | 372.3 min |

**Replaying the original service story map** uses the earlier street layout. In that edition the quickest route to market changes with the rain.

| Walk from the Corgans’ home | Dry season | Rainy season |
| --- | --- | --- |
| Lina to Marindi Primary | 201 m, 3 min | 201 m, 4 min |
| Elvessa to Marindi District Hospital | 1.46 km, 21 min | 1.46 km, 27 min |
| Elvessa to Marindi Market Hall | 574 m, 9 min | 654 m, 13 min |

The [trip estimates](DATA.md#facility-trips-and-land-use) use a common walking pace for everyone on each type of road. Allow extra time in a story where a child needs company or a patient needs assistance.

**Navaro** has 247,200 people in the city. A bank teller can work at the central branch, have a son leaving secondary school in the capital and support a daughter living with her grandmother on Pyr. The family spans two households.

**Pyr Village** has 3,780 residents. Its commune has 10,218. The nursing station has radio and battery power. In the original regional model, a trip from the village centre to the Carrowen registration office takes 3 h 59 min in the dry season and 6 h 10 min in the rains, including the ferry wait and walking. Rough seas can cancel a visit entirely.

**Fenyr** has 1,380 residents and no road or mobile signal. Its primary school combines grades. A visiting team brings supplies on foot. The other four highland seats also rely on trails. The original regional estimate from **Orvan** to the hospital town takes 5 h 58 min in the dry season and 8 h 54 min in the rains. The original [travel table](data/context/travel-times.csv) leaves the coastal villages Edor and Corga without a mapped hospital route. In the [G2 walks](data/reference/walks/places.csv) all 701 occupied entrances across those two villages have a mixed route. Even the shortest takes more than 438 minutes in rain.

## How many services fit?

The [district table](data/country/districts.csv) gives one plausible distribution for the whole country. Population and household counts come from the atlas. The service counts are design assumptions. They include the named examples. The [70 named sites on the map](data/country/services.geojson) include the [23 sample facilities](data/context/facilities.csv) and [47 additional sites](data/country/sites.csv).

| Service | National model | How it works |
| --- | ---: | --- |
| Schools teaching primary grades | 620 | About 139,000 pupils, with smaller classes and combined grades in remote areas |
| Schools teaching secondary grades | 242 | About 114,000 pupils. A combined school like Pyr counts at both levels |
| Hospitals | 14 | Includes the national referral hospital in Navaro. Two districts have none. Ketterin refers its patients to Marindi, and Brenholm refers its patients to Mero Quay in Ovasse. From Brenholm Quay, Vellano Hospital in Eastmere is about as close by road |
| Health centres | 102 | Outpatient care, antenatal visits and immunisation |
| Nursing stations | 145 | Smaller communities, first contact and referrals |
| Civil registration offices | 22 | [Eleven among the 70 sites and eleven more](DATA.md#civil-registration), all on an optional map layer. Visiting teams take declarations elsewhere, including Ketterin |
| National ID centres | 30 | Enrolment and card collection. A visiting team reports back to its centre |
| District welfare offices | 12 | One district office each, supported by outreach visits |
| Bank branches | 113 | Nearly a third are in the capital district |
| ATMs | 398 | Concentrated around busy shopping and transport hubs |
| Mobile money agents | 636 | Retail counters where customers can deposit or withdraw cash, subject to signal and cash availability |

These are counts of services. A school used as a cyclone shelter is still one school. An ATM can sit at a branch or on a market wall. Offices do not gain a permanent branch every time a team visits another island.

### Why these numbers

**Schools.** Solmara’s five-year age bands contain 118,766 children aged 5–9, 120,238 aged 10–14 and 116,802 aged 15–19. Assuming even ages within each band gives about 143,108 children aged 6–11 and 142,224 aged 12–17. Planning for 97% and 80% respectively gives about 224 primary and 470 secondary pupils per school. Those percentages are scenario choices. They allow for lower participation at secondary age.

For comparison, [Fiji’s national plan](https://www.finance.gov.fj/wp-content/uploads/2024/09/NPDF_final.pdf#page=112) implies about 210 and 418 pupils per school. [Mauritius in 2024, table 1](https://statsmauritius.govmu.org/Documents/Statistics/ESI/2024/EI1815/Edu_Yr24_230924.pdf#page=11) gives about 246 and 541. The countries cover different grades. School size gives a useful check on the scale. Solmara gives rural districts more schools per resident to shorten trips. Brenholm has one primary school per 1,431 residents and Navaro one per 3,240.

**Hospital access.** The current [service atlas](data/reconciled/index.html#mode=access&area=XS) uses the [14 hospitals](HEALTH.md) and 890 inpatient beds from the national register. Five hospitals have linked doors. For the other nine, the model ends the journey at the settlement stop. The [earlier G2 simulation](SIMULATIONS.md) compares five named hospitals with a hypothetical expansion. Keep its candidate sites and assumed beds in that exercise.

**Health.** [Timor-Leste’s 2022 census](https://timor-leste.unfpa.org/sites/default/files/pub-pdf/final-main-report_tlphc-census_2022.pdf#page=39) counted 1,341,737 residents. Its [health strategy](https://cdn.who.int/media/docs/default-source/timor-leste-docs/6_national-strategic-plan-for-leprosy_clean_03apri2023.pdf?download=true#page=11) describes six hospitals, 70 community health centres and 309 active health posts. [Fiji’s fiscal review](https://www.fiji.gov.fj/getattachment/834ca037-330c-4eb7-816b-cb41c5c61fcd/Fiscal-Review-Committee-Report.aspx#page=41) describes a network including 19 subdivisional hospitals, 89 health centres and 100 nursing stations. Solmara uses the Fijian service names and keeps a substantial network of small posts for the rural half of its population. All 261 facilities are in the [health network](HEALTH.md).

**Banking.** Solmara has 8.6 branches and 30.2 ATMs per 100,000 residents. The [IMF’s Fiji profile](https://www.elibrary.imf.org/downloadpdf/view/journals/087/2024/003/article-A001-en.pdf#page=36) reports 10.7 branches or offices and 53 ATMs per 100,000 people. We chose a smaller branch and ATM network with shop agents in connected villages. An agent in Ketterin may run short of cash. A resident of Pyr cannot count on a mobile transaction at home.

## Who does what

The [institution directory](data/country/institutions.csv) names the organisations used in stories. It lists a selection of firms. Other providers can operate in the national totals.

- The **Civil Registration and Population Department** registers births, maintains the population register and assigns population numbers. The **National Identity Agency** issues ID cards. The card has its own [ten-digit number](DATA.md#civil-registration), separate from the population number. A birth notification, a registered birth and an issued card are three different events.
- The **Ministry of Social Protection** decides benefits. The Child Support Grant requires a registered birth and a household below the social registry threshold. The benefit is 600 stelo per eligible child under five each month.
- Residents aged 65 or older with a population number and no contributory pension qualify for the Old-Age Social Pension of 1,600 stelo a month.
- The **Ministry of Finance** authorises payments. **Solmara National Bank** holds treasury accounts and also serves households. **Marindi Community Bank** offers savings and seasonal loans. **Navaro Mobile Money** runs wallets and cash agents. The **Central Bank of Solmara** issues the currency and supervises providers.
- The **National Disaster Management Office** declares affected communes. The five districts most exposed to cyclones contain 182,905 households. A severe storm scenario budgets for 15,000 eligible households receiving 6,000 stelo each. A household must be registered and live in a commune declared affected.

## Try a story

The [24 residents](data/country/people.csv) form nine deliberately connected households. They illustrate particular situations. Use the district table for population proportions.

| Story | Start with | Follow the people |
| --- | --- | --- |
| A birth in Marindi | Elvessa Corgan, P-001 | Midwife Aurela sees her at HC-001. Staff at HF-002 notify the birth. Orlan registers it at PS-002. Lisvena takes the grant application at SW-001. Stop before the eligibility decision |
| An island visit | Halvi Tellen, P-010 | Follow the visiting ID team from ID-003 to ID-004 and back. The application waits until the team returns. The civil registration team at PS-008 has a different job |
| A school and a shelter | Belvina Rask, P-014 | Her son Galvo attends the school where she teaches. In a cyclone the hall opens as a shelter. School enrolment alone says nothing about which families used it |
| A pension in Marindi | Mira Corgan, P-004 | Follow an approved pension from the welfare office to her account at BK-001. She withdraws part of it at AT-002 on market day |
| A family across islands | Delmira Tellen, P-016 | Her son Veran finishes school in Navaro while her daughter Eska attends Pyr Island School and lives with Halvi |
| A route to market | Orra Salvane, P-005 | Follow beans from AG-001 to Elvessa’s stall at MK-001. Marindi Santos, P-012, tests a lunch recipe before approaching BK-001 about a business account |
| A return from abroad | Favina Peravel, P-018 | Her son Casimo was born overseas. Start with the documents the family brings to the registrar, without assuming a local hospital notification |

The [timeline](data/country/timeline.csv) separates the history leading up to January from later events that each demonstration can choose to include. At the starting date Elvessa is pregnant. Nela appears only if the birth story runs. For keys and joins see the [import guide](DATA.md#country-and-people).

## Follow a case

A bag of beans connects three businesses. Orra and Aurin Salvane farm in Osnor. The cooperative takes their beans to Elvessa Corgan in Marindi. Marindi Santos buys some to try a recipe. She needs a registered company and a place to serve lunch. The market trader and the lunch counter have different owners, different spaces and separate permissions.

Open **Explore a service story** on the map. The dates below belong to the fictional calendar. Follow the whole sequence or use the [starting conditions](data/country/scenarios.csv) for just one scene.

| Story | What the resident does | What happens across the desk |
|---|---|---|
| SCN-09 · Deliver beans | Orra takes the April harvest to Osnor Collection Point. | The cooperative sends the beans to Elvessa. On 10 April Marindi buys them at the hall. |
| SCN-01 · Sell vegetables | Elvessa already runs Corgan Produce at stall 12. She applies for July to December. | Sorin Palves checks the market and the goods. Only the issued permit covers the new term. |
| SCN-02 · Store equipment | On 1 July Elvessa shares her permit, saves a draft and requests storage. | Alva Tiren checks the permit and allocates locker 7. The trading permit alone gives her no locker. |
| SCN-04 · Register a company | Marindi files for Santos Lunch Counter Ltd and answers a question about notices. | Ysel Havrik registers the business. After the director appointment Marindi saves the registration in her wallet. |
| SCN-05 · Open the counter | Marindi shares her registration, checks the answers and applies for counter 4. | Aurin Belcaren checks current authority and approves the daytime use for 2027. This example has no application fee. |
| SCN-06 · Request extra hours | Marindi tries to book an evening slot and pays a simulated fee of 1,200 stelo. | The officer refuses the request because the slot is taken. The daytime grant stands. |
| SCN-03 · Correct an address | Favina Peravel declares her address next door to Elvessa. She leaves off the house number. | Evan Dorel explains the refusal. A new declaration gives the full address. Home Affairs records it separately from Population. |
| SCN-07 · Link a company | In Lydessa, Mirela Venn links her existing company to her online account. | Talia Meran checks the invitation. Mirela was already a director. An account link confers no new right to represent the company. |
| SCN-08 · Open a pharmacy | Mirela’s company applies for Lydessa Hill Pharmacy with her brother Ivo as pharmacist. | Mila Norven checks with the Companies Office and Pharmacy Council. Renan Sorell inspects. Lidia Parven decides independently. Approval adds a public listing with a 2027 licence. |
| SCN-10 · Replace a card | Halvi Tellen waits for the visiting team after the ferry is delayed. | Elda Sorin takes the request offline and submits it on return to Carrowen Harbour. The story ends before a decision. |

In January Mirela owns Venn Health Supplies Ltd and Ivo works elsewhere. The [family budget](HOUSEHOLD-ECONOMY.md#planning-a-pharmacy-in-lydessa) reflects that starting point. The licence, job change and proposed counter belong to later scenes. The service stories describe fictional applications. Opening one in the atlas leaves the starting data untouched.
