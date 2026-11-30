# Weather-adjusted NFL stadium home-field advantage index (M4)

**Scope:** physical venues observed during **2004–2015 training games**, ranked using the fitted M4 weather model. This is **not** a 2023 stadium ranking or an overall team power ranking. M4 was evaluated out of sample on 2016–2019; 2020 is sensitivity only. Weather observations stop in 2020.

## Definition

- **Venue effect:** Posterior estimate of `venue_base` from the weather-adjusted M4. The Stan definition incorporates modeled roof and altitude attributes plus a stadium residual. It is estimated after controlling for franchise/season strength, rest, travel, turf, game-day attendance and modeled outdoor weather.
- **HFA index:** `100 + 10 × venue_effect_points`. The reference **100** indicates **zero additional venue effect** relative to the model's common home-field component; every 10 index units represent one modeled scoring-margin point. This is a transparent **display scale**, not a fitted or validated new composite weighting scheme.
- **95% index interval:** Transform the same venue posterior's 2.5% and 97.5% quantiles with the formula above.
- **Ranking:** Descriptive ordering by posterior mean. Overlapping credible intervals make fine-grained rank claims uncertain; index values are associations, not causal venue effects.
- **Weather interpretation:** Weather was included as an explanatory adjustment, **not** as a fictional stadium-specific weather bonus. Turf is similarly controlled in the game-level design rather than automatically counted a second time in `venue_base`.
- **Coverage limitation:** Venues absent from the 2004–2015 training period have **no fitted venue index**, even if they operated in later seasons. Do not invent values for new venues.

## Ranked venues (top 15 of 37)

| Rank | Venue ID | HFA index | 95% interval | Home games in training |
|---:|---|---:|---|---:|
| 1 | DEN00 | 111.16 | [72.36, 151.27] | 90 |
| 2 | GNB00 | 110.29 | [88.45, 146.15] | 95 |
| 3 | PIT00 | 106.63 | [84.43, 135.48] | 80 |
| 4 | PHO00 | 105.97 | [76.63, 136.39] | 80 |
| 5 | SEA00 | 104.71 | [82.44, 132.98] | 96 |
| 6 | BAL00 | 104.57 | [81.35, 132.45] | 96 |
| 7 | SFO00 | 104.33 | [80.67, 133.68] | 78 |
| 8 | SDG00 | 103.47 | [79.97, 130.99] | 96 |
| 9 | PHO99 | 103.15 | [75.07, 134.25] | 15 |
| 10 | IND00 | 102.43 | [73.38, 130.21] | 64 |
| 11 | BUF00 | 102.34 | [78.51, 128.13] | 89 |
| 12 | BOS00 | 102.31 | [80.03, 129.77] | 96 |
| 13 | HOU00 | 101.62 | [73.89, 130.30] | 96 |
| 14 | JAX00 | 101.20 | [76.01, 126.41] | 85 |
| 15 | NYC01 | 100.76 | [80.92, 121.62] | 96 |

[Full stadium index CSV](home_field_advantage_index.csv)

**Comparator:** `paired_M3_rank` refers only to M3 fitted on **the same weather+attendance-matched sample**. It does not refer to your earlier 2021–2023 holdout experiment.
