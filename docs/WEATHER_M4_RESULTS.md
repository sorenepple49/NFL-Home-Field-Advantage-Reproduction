# Weather M4 extension: results and interpretation

This is a **retrospective Bayesian sensitivity analysis** for the NFL home-field advantage research repository.

## Matched-sample methodology

Both **M3** (attendance aware) and **M4_weather** use identical games with reported attendance and usable historical weather. The M4 predictors include existing team strength, physical-stadium effects, roof, elevation, game-date turf, rest, travel and attendance, plus open-air kickoff wind, any recorded game precipitation, cold below 50°F and heat above 85°F. Weather effects are suppressed for indoor/unknown retractable-roof games.

- Training: **2004–2015**
- Validation: **2016–2017**
- Test: **2018–2019** (504 games)
- Sensitivity: **2020**, limited to games with reported attendance and matched weather.
- No weather source data for **2021–2023** in this extension. This is not directly comparable with the original 2021–2023 test score.

## Predictive evaluation

Lower RMSE is better. M4 − M3 is shown as the difference.

| Split | Matched games | M3 RMSE | M4 RMSE | M4 − M3 |
|---|---:|---:|---:|---:|
| validation | 503 | 13.440 | 13.487 | +0.047 |
| test | 504 | 14.807 | 14.787 | -0.020 |
| 2020 sensitivity | 94 | 15.654 | 15.683 | +0.030 |

The test RMSE difference is **-0.0202 points** (M4 minus M3); weather's apparent test gain is small and **not reproduced on validation or the 2020 sensitivity sample**. On the test set, the simpler M0 achieved **14.685 RMSE**, lower than either M3 or M4. Thus M4 is **not established as an overall predictive improvement**.

## M4 posterior effects

| Parameter | Posterior mean | 95% credible interval |
|---|---:|---|
| Common home-field component (alpha0) | 2.563 | [1.508, 3.633] |
| Rest difference (training-standardized) | 0.632 | [0.151, 1.108] |
| Turf (model-scaled) | 0.879 | [0.039, 1.748] |
| Attendance (+10,000 spectators, centered) | -0.235 | [-1.079, 0.592] |
| Outdoor wind (+10 mph) | -0.061 | [-1.051, 0.930] |
| Outdoor precipitation indicator | -0.362 | [-1.817, 1.116] |
| Outdoor degrees below 50°F / 10 | 0.640 | [-0.151, 1.443] |
| Outdoor degrees above 85°F / 10 | 0.315 | [-2.403, 3.071] |

No individual weather predictor has a 95% credible interval excluding zero. The common home-field component is positive, but its value is conditional on the model coding/reference levels and should not be treated as a causal constant for every team or venue.

## RStan diagnostics

| Model | Maximum R-hat | Minimum effective sample size | Divergences |
|---|---:|---:|---:|
| M3 | 1.004 | 1413 | 0 |
| M4_weather | 1.003 | 1405 | 0 |

## Updated stadium HFA index

The new [M4 weather-adjusted stadium index](../results/venue_models_weather_m4/home_field_advantage_index.md) ranks **posterior venue effects conditional on the other predictors**. The CSV includes 95% posterior intervals, `train_games`, and ranking changes relative to the paired M3 fit. See the index documentation for the scale definition and why ranks with overlapping intervals are uncertain. **It is not a league-wide current-season stadium ranking.**

## Important limitations

- Some stadium names in historical external weather source data are anachronistic; review the matching audit and historical stadium aliases.
- Weather station readings may differ from field conditions; day-of-game retractable roof status is unavailable for some games.
- Precipitation is measured over the game, so this is retrospective, **not** a fully pregame forecast. Do not infer causation.
- Unreported 2020 attendance was **not treated as zero**. The 2020 sensitivity comparison excludes many games and cannot by itself identify an empty-stadium effect.
- The index and M4 only include stadiums observed in 2004–2015 training; newly built stadiums are not assigned extrapolated ranks.
- Reported effects and index scores have posterior uncertainty; avoid ranking neighboring stadiums conclusively.

## Reproduce

1. `python code/nfl_venue/prepare_weather_from_processed.py`
2. `python code/nfl_venue/build_weather_m4_model.py` (only if the generated R file is not already present)
3. `Rscript code/nfl_venue/run_weather_m4.R` (expensive; existing results need not be refit)
4. `python code/nfl_venue/update_weather_m4_index.py`

Model summaries: [`results/venue_models_weather_m4/`](../results/venue_models_weather_m4/)
