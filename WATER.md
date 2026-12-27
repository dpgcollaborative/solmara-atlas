# Can the piped places maintain pressure?

**The adjusted network meets ordinary-day demand at all 176 piped places using their registered elevations.** Five places fall below the 15 m service target when the terrain grid supplies the heights and pumps compensate for the changed lift. Using registered heights, 30% more demand brings 83 places below target and a separate four-hour grid interruption brings 44 below it. Water still flows in both stress tests. These results concern pressure at settlement centres. They say nothing about whether the water is safe to drink.

[Place results](data/studies/water/places.csv) · [Storage sites](data/studies/water/sites.csv) · [Supply systems](data/studies/water/systems.csv) · [Mains](data/studies/water/pipes.csv) · [Reproduction record](data/studies/water/audit.json)

## Compare one day

Each link opens a complete network for [EPANET](https://www.epa.gov/water-research/epanet). The simulation runs six ordinary days to settle the tanks. The table covers day seven alone. A metre of pressure head is the height of a water column producing that pressure. The service target of 15 m applies at the modelled outlet in each place.

| Network and final day | Places below 15 m | Lowest outlet head | Delivered | Unmet | Pump energy | Lowest tank fill |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Initial layout](data/studies/water/initial.inp) | 44 | 12.96 m | 216,242 m³ | 328 m³ | 69.60 MWh | 46.9% |
| [Adjusted layout](data/studies/water/adjusted.inp) | 0 | 15.75 m | 216,570 m³ | 0 m³ | 24.30 MWh | 44.6% |
| [Adjusted, 30% higher demand](data/studies/water/peak.inp) | 83 | 11.30 m | 278,218 m³ | 3,323 m³ | 26.00 MWh | 10.2% |
| [Adjusted, grid off 06:00 to 10:00](data/studies/water/outage.inp) | 44 | 14.45 m | 215,940 m³ | 630 m³ | 21.65 MWh | 27.4% |

The higher-demand day draws down storage by 34,478 m³. The outage draws it down by 14,314 m³. Lower energy during the outage reflects stopped pumps and deferred refilling. Neither stress test demonstrates that the system can sustain repeated disruptions. The 854,557 residents in places below target on the high-demand day and 761,923 in the outage case are populations exposed to a pressure dip. Counting them as people without water would misrepresent the result.

The initial layout sends the whole town's water high enough to serve the highest branch. Across the day, 147 places exceed 40 m and 44 fall below 15 m. These groups overlap. Peak outlet pressure reaches 188 m. The revised layout separates 39 low centres from their uphill branches. It also uses larger mains, 80 outlet pressure-reducing valves and two regulators on steep descents from Dormela and Vestrel. All 176 outlets now stay between 15.75 and 40 m on the ordinary day. Trunk pressure still reaches 145 m. Pump energy falls 65% relative to the deliberately simple first layout. More storage sites, larger pipes and new corridors would cost money. This comparison does not price them.

## How much do local heights matter?

At 36 of the 176 piped places, the register and the 100 m terrain grid differ by more than 1 m. Two ordinary-day runs use the grid for all outlets and supply seats, including source water levels and headers. Bilinear interpolation drops missing coastal cells and rescales the remaining weights. Neither run moves a place or changes the tanks, pipe sizes, valve settings or demand.

1. **[Keep the original pump curves](data/studies/water/elevation_fixed.inp).** The grid puts the source 4.13 m lower at Orivale and 4.26 m lower at Onvera. On day seven, one tank at Orivale and two at Onvera run dry. Their zones serve seven places. Three other tanks reach capacity at Havyr and South Cape. EPANET reported no warnings, but a pressurised network model cannot establish service through a dry tank. Only the storage limits are reported for this run.
2. **[Match the original delivery head](data/studies/water/elevation.inp).** Each pump curve shifts vertically by the registered source elevation minus its terrain elevation. This increases the lift on 49 curves and reduces it on 49, preserving the head after the pump at a given flow. These are hypothetical duties. No pump upgrades were selected, and existing equipment may be unable to supply the extra lift.

With that compensation, **Tamor, Kelyr, Serano, Havyr and South Cape** dip below 15 m. These places have 35,925 residents. The lowest pressure is 13.94 m at Havyr and total unmet demand is 41.19 m³. The lowest tank fill is 44.6%. Surveying source and outlet heights would help distinguish a local pressure problem from a difference in how the two datasets represent ground level.

## Which assumptions come from other islands?

- [Statistics Mauritius, Energy and Water Statistics 2025, table 1](https://statsmauritius.govmu.org/Documents/Statistics/ESI/2026/EI1929/Energy_Water_Yr25_050626.pdf#page=13) reports 199.6 and 198.9 litres per person per day under domestic tariffs on the island of Mauritius in 2024 and 2025. Solmara rounds to **200 L per resident per day**. The high-load case uses 260 L. This is close to Mauritius's total use of 262.1 L in 2025 across all tariffs. The 30% increase is a synthetic sensitivity, with no claim about peak frequency.
- [Water Authority of Fiji, Customer Service Charter 2023–2025, page 14](https://waterauthority.com.fj/wp-content/uploads/2024/04/WAF-Customer-Service-Charter-2023-2025.pdf#page=14) gives a 10 m target at a customer's meter. Solmara records hours below 10 m separately and assumes a further 5 m at the settlement outlet for unmodelled local distribution. Every outlet remained above 10 m in the five runs with sustained storage. Actual household pressures could be lower. The 40 m upper target is a scenario choice.
- [Office de l'eau Réunion, basin summary](https://donnees.eaureunion.fr/) reports 422 drinking-water reservoirs, 7,165 km of distribution network excluding connections and 62.2% network efficiency. This illustrates the difference between a trunk model and a full utility system. The [World Bank's explanation of non-revenue water](https://blogs.worldbank.org/en/water/water-utility-creditworthiness--reduce-leaks--secure-future) distinguishes physical and commercial losses. Applying the whole gap as pipe leakage would overstate what those figures establish. The model omits leakage, so its pumping requirements are optimistic.
- The [World Bank's 2017 Mauritius partnership framework](https://documents1.worldbank.org/curated/en/648161499047236511/pdf/Mauritius-CPF-Final-05022017.pdf#page=30) describes intermittent service despite widespread connections. Solmara therefore retains the connection register and reports pressure, delivered volume and storage separately. No historical interruption rates are transferred.

## Where the tanks could go

At **Ketterin** the main tank needs a base 119.8 m above fictional sea level. The highest dry cell within 2 km is only 19.38 m. The selected candidate sits 4.45 km away at 117.48 m on a 5.02° slope. A 2.32 m stand reaches the target. The low town zone uses a separate tank 825 m from the seat.

Twenty main tanks need more elevation than any dry cell within 2 km can provide. The search uses the [national 100 m grids](TERRAIN.md), extending to 6 km from each seat. It finds **62 ground pads** with up to 2 m of fill and **36 short towers** with stands up to 11.55 m. Each site has a dry three-by-three neighbourhood and a central slope at most 8°. Tanks larger than 1,000 m³ require a ground pad. The screen keeps a nominal 20 m margin around the equivalent cylindrical footprint against mapped building envelopes. A separate projected check verifies at least 15 m clearance. The nearest eligible grid point can lose to a flatter one or a shorter stand. The score adds 25 m per degree of slope and 100 m per metre of stand above 2 m to the straight distance. Seats and their zones are processed in a fixed order, excluding the immediate neighbours of selected cells.

Each candidate uses a pumped rising main and a separate gravity return to the seat along the same alignment. The 98 straight corridors span 139.53 km in total, or 279.05 km of feeder pipes. The longest is 4.81 km to Tesaro's main site. Samples at most 25 m apart must fall on land (code 0) or a channel (code 1) with a valid elevation at least 1 m below the tank base. This excludes the sea, lakes and missing cells. Eighteen alignments touch channel cells. Check these crossings, land access, earthworks and nearby buildings before using a route in a more detailed study. The grid cannot establish continuous clearance or slope across a foundation. The largest equivalent tank holds 24,720 m³ and stands for combined storage serving Navaro's low zone.

Siting matters even with identical nominal tank levels. At the same five-minute step, an earlier calculation with storage at the seat and a 25 m outlet link left about 53 m³ unmet in the outage and 2,092 m³ on the higher-demand day. Accounting for the longer feeds raises those deficits to 630 and 3,323 m³. The final adjusted and stress networks include those feeds.

## Reuse the model

The [2026.6 national geography](NATIONAL.md) provides 59 commune seats and 176 piped places with 1,082,851 residents. The other 227 local-source and 12 rain-storage places are outside the hydraulic model. No village moves. Each source shares its upstream pipes among dependent places. One physical link carries two separate systems, giving 367 mains over 366 mapped links. The 352.36 km of mains count both pipes there and exclude the new feeders.

| File | Keys and interpretation |
| --- | --- |
| [places.csv](data/studies/water/places.csv) | Filter `scenario` before joining `place_id` to `places.place_id`. Each row represents one day. `min_route_m` and `max_route_m` cover the seat header and distribution path, upstream of the outlet. `regulated` marks a fitted outlet regulator. |
| [systems.csv](data/studies/water/systems.csv) | Join `source_id` to the supplying place. Energy and storage aggregate its zones. `head_gap_m` is the main tank base above the highest dry point within 2 km, floored at zero. `residual_m3` is pumped plus starting storage minus ending storage and delivery. |
| [sites.csv](data/studies/water/sites.csv) | Join adjusted and stress rows by `zone_id`. A main zone uses the seat ID. A separate low zone prefixes it with `L`. Coordinates are WGS 84. `stand_m` is relative to local ground. `feeder_min_m` and `feeder_max_m` cover both pipes and all three sited scenarios. `channel_cells` counts sampled channel cells, which can belong to the same crossing. |
| [pipes.csv](data/studies/water/pipes.csv) | Join `link_id` to `utility_links.id` and preserve `source_id`. Match `pipe_id` to the INP. Diameters are assumed internal millimetres. `trunk_prv_m` gives the revised pressure setting where fitted. Residents repeat along upstream links. |
| [elevation.csv](data/studies/water/elevation.csv) | Join by `place_id`. `delta_m` is terrain minus registered height. Compare `adjusted_min_m` with `revised_min_m` at matched pump duty. `band_changed` records a change in whether pressure crosses a target, allowing 0.01 m above 40 m for rounding. Only `fixed_empty` describes the original-pump run. |
| [elevation_curves.csv](data/studies/water/elevation_curves.csv) | Join by `zone_id`. Match `curve_id` to the INP. Heights here refer to the source. Duties give head at mean flow. Positive `pump_head_delta_m` means extra lift. `fixed_empty` and `fixed_full` record tank limits with original curves. `fixed_first_empty_s` counts seconds from the start of day seven and is blank if the tank never emptied that day. |

The initial layout has schematic storage at each seat. All alternatives assume an unlimited source of treated water at seat elevation. The hydraulic model cannot establish yield, treatment capacity, water age, potability, fire flow, transient pressure or material safety. No commercial loads, building plumbing, pipe ageing or measured operating records are available. The [Fiji example of intermittent supply](https://waterauthority.com.fj/intermittent-supply-list/) motivates testing supply constraints. The four-hour grid interruption itself is fictional. It affects pumps at the 54 grid seats. The five local-solar seats assume sufficient battery support.

### Calculation and checks

The [builder](scripts/water_supply.py) uses the native [Open Water Analytics EPANET toolkit 2.3.5](https://pypi.org/project/owa-epanet/2.3.5/). Its pressure-dependent demand model delivers zero at 0 m, full demand at 15 m and uses exponent 0.5 in between. The assumed hourly profile averages one and peaks at 1.924 times the mean at 07:00. An 8 m working depth stores 12 mean-demand hours per zone. The initial level is 5 m. The model assumes 75% pump efficiency. Relative to the lift from source to tank base, the three pump curve points add 10 m at shutoff, 5 m at mean flow and −2.8 m at 1.6 times mean flow.

The initial bores limit nominal peak velocity to 1 m/s. Revised mains also limit Hazen–Williams loss to 3 m/km at that flow with coefficient 130. The revised tank base allows 12.5 m at each outlet after estimated ordinary peak friction, and 5 m at each pipe crest after estimated high-load friction. The initial allowances are 9 m at outlets and 5 m at crests using ordinary friction. Feeder bores rise in 25 mm increments from the velocity-based size until ordinary peak loss is at most 0.6 m per pipe. These are illustrative hydraulic sizes. Actual products and installation constraints will differ.

The builder checks route lengths, endpoints and elevations against the register. It compares EPANET's hydraulic grade with 8,939 terrain samples along the mains, at intervals of at most 50 nominal metres. All runs must finish without solver warnings. Runs reporting service also reject empty tanks and volume residuals above 0.1 m³ per system or zone. Small numerical deliveries above demand are capped at requested volume after a 0.01 m³ tolerance check per place. Raw tank balances are checked separately. Maximum absolute daily residual was below 0.043 m³. Pump energy agreed with a separate flow and lift integration to within 0.08%. The [tests](tests/water_supply.py) repeat all six networks at one-minute intervals. The same three tanks run dry and the same three reach capacity with fixed pumps. In the five service comparisons, counts below 15 m are unchanged and daily delivered totals differ by less than 12 m³ per scenario.

### Rebuild offline after installing dependencies

Extract the full archive and run from the folder containing this guide. Keep the 2026.6 inputs in `data/national` intact. Use Python 3.11 and GDAL commands `gdalinfo`, `gdal_translate` and `gdaltransform` on the path, with matching PROJ data. The example used GDAL 3.13.3. Python wheels are available for Apple silicon and Linux x86-64. The first run of uv may download the packages. The output directory must be new.

```sh
uv run --no-project --python 3.11 --with owa-epanet==2.3.5 --with numpy==2.4.3 --with shapely==2.1.2 python -B scripts/water_supply.py NEW_DIRECTORY
uv run --no-project --python 3.11 --with owa-epanet==2.3.5 --with numpy==2.4.3 --with shapely==2.1.2 python -B tests/water_supply.py
```

[Audit metadata](data/studies/water/audit.json) records input and output hashes and the exact tool versions. Byte comparison is intended for the same environment and national snapshot. Other library builds can differ in floating-point rounding and metadata.
