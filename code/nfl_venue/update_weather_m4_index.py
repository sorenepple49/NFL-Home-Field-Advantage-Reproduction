#!/usr/bin/env python3
"""Publish a descriptive, weather-adjusted NFL venue HFA index from completed M4 CSVs.

Run from repository root: python code/nfl_venue/update_weather_m4_index.py
Stdlib only. Never modifies original model or fit files.
"""
from __future__ import annotations
import csv
import math
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path.cwd()
RESULTS = ROOT / "results" / "venue_models_weather_m4"
COEFS = RESULTS / "M4_weather_coefficients_labeled.csv"
COMPARISON = RESULTS / "model_comparison.csv"
DIAGNOSTICS = RESULTS / "all_diagnostics.csv"
M4_STADIUMS = RESULTS / "M4_weather" / "stadium_posteriors.csv"
M3_STADIUMS = RESULTS / "M3" / "stadium_posteriors.csv"
DOC_PATH = ROOT / "docs" / "WEATHER_M4_RESULTS.md"
INDEX_CSV = RESULTS / "home_field_advantage_index.csv"
INDEX_MD = RESULTS / "home_field_advantage_index.md"


def read_rows(p: Path):
    if not p.is_file():
        raise SystemExit(f"Missing: {p.relative_to(ROOT)}. Confirm the M4 run saved its results.")
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def require_fields(rows, fields, label):
    if not rows:
        raise SystemExit(f"{label} is empty")
    missing = set(fields) - rows[0].keys()
    if missing:
        raise SystemExit(f"{label} missing fields: {', '.join(sorted(missing))}")


def num(x, label):
    try:
        f = float(x)
    except (ValueError, TypeError):
        raise SystemExit(f"Non-numeric {label}: {x!r}")
    if not math.isfinite(f):
        raise SystemExit(f"Non-finite {label}: {x!r}")
    return f


def fmt(x, digits=3):
    return f"{num(x, 'display number'):.{digits}f}"


def find_coef(coefs, variable):
    values = [row for row in coefs if row['variable'] == variable and row['model'] == 'M4_weather']
    if len(values) != 1:
        raise SystemExit(f"Expected 1 M4_weather coefficient for {variable}, got {len(values)}")
    return values[0]


def maybe_stadium_label(record):
    for field in ('stadium_name', 'venue_name', 'stadium', 'venue_label', 'stadium_label', 'name'):
        if record.get(field, '').strip():
            return record[field].strip()
    return record['venue_id']


def main():
    coefs = read_rows(COEFS)
    comparison = read_rows(COMPARISON)
    diags = read_rows(DIAGNOSTICS)
    m4 = read_rows(M4_STADIUMS)
    m3 = read_rows(M3_STADIUMS)
    require_fields(coefs, {'model','variable','mean','lower_95','upper_95'}, 'M4 coefficients')
    require_fields(comparison, {'model','split','n_games','MAE','RMSE'}, 'model comparison')
    require_fields(diags, {'model','max_Rhat','min_n_eff','divergences'}, 'diagnostics')
    require_fields(m4, {'venue_id','model','mean','lower','upper','prob_positive','train_games'}, 'M4 stadium posteriors')
    require_fields(m3, {'venue_id','model','mean','lower','upper'}, 'M3 stadium posteriors')
    if not all(r['model'] == 'M4_weather' for r in m4):
        raise SystemExit('M4 stadium_posteriors.csv has other model records; refusing to publish incorrect rankings')
    if not all(r['model'] == 'M3' for r in m3):
        raise SystemExit('M3 stadium_posteriors.csv has other model records; refusing incorrect comparison')
    m3_sorted = sorted(m3, key=lambda r: num(r['mean'], 'M3 stadium effect'), reverse=True)
    m3_ranks = {r['venue_id']: i for i, r in enumerate(m3_sorted, 1)}
    m4_sorted = sorted(m4, key=lambda r: num(r['mean'], 'M4 stadium effect'), reverse=True)
    if len({r['venue_id'] for r in m4_sorted}) != len(m4_sorted):
        raise SystemExit('M4 stadium posteriors contain duplicate venue_id')
    fields = ['rank','venue_id','stadium_label','training_home_games','venue_effect_points',
              'venue_effect_lower_95','venue_effect_upper_95','prob_venue_effect_positive',
              'hfa_index','hfa_index_lower_95','hfa_index_upper_95','paired_M3_rank',
              'change_in_rank_vs_paired_M3']
    index_records = []
    for i, r in enumerate(m4_sorted, 1):
        effect = num(r['mean'], 'stadium effect')
        lower = num(r['lower'], 'lower bound')
        upper = num(r['upper'], 'upper bound')
        prob = num(r['prob_positive'], 'probability positive')
        count = int(num(r['train_games'], 'training games'))
        if lower > effect or upper < effect or not 0 <= prob <= 1 or count <= 0:
            raise SystemExit(f"Invalid posterior values for venue {r['venue_id']}")
        old_rank = m3_ranks.get(r['venue_id'])
        index_records.append({
            'rank': i, 'venue_id': r['venue_id'], 'stadium_label': maybe_stadium_label(r),
            'training_home_games': count,
            'venue_effect_points': round(effect, 4),
            'venue_effect_lower_95': round(lower, 4),
            'venue_effect_upper_95': round(upper, 4),
            'prob_venue_effect_positive': round(prob, 4),
            'hfa_index': round(100 + 10 * effect, 2),
            'hfa_index_lower_95': round(100 + 10 * lower, 2),
            'hfa_index_upper_95': round(100 + 10 * upper, 2),
            'paired_M3_rank': old_rank if old_rank is not None else '',
            'change_in_rank_vs_paired_M3': old_rank - i if old_rank is not None else '',
        })
    if not index_records:
        raise SystemExit('No stadium posterior rows; cannot create index')

    results = {(r['model'], r['split']): r for r in comparison}
    for pair in [('M0','test'),('M3','test'),('M4_weather','test'),
                 ('M3','validation'),('M4_weather','validation'),
                 ('M3','2020_sensitivity'),('M4_weather','2020_sensitivity')]:
        if pair not in results:
            raise SystemExit(f'Model comparison missing {pair}; refusing partial report')
    for split in ('validation','test','2020_sensitivity'):
        a = results['M3',split]; b = results['M4_weather',split]
        if a['n_games'] != b['n_games']:
            raise SystemExit(f'M3/M4 mismatch in {split} game count')
    dx = {r['model']:r for r in diags}
    for name in ('M3','M4_weather'):
        if name not in dx:
            raise SystemExit(f'Missing convergence diagnostics: {name}')
    for name in ('wx_wind10','wx_rain','wx_cold10','wx_hot10','attendance_10k',
                 'rest_diff','surface_turf','baseline_home_advantage'):
        find_coef(coefs, name)

    INDEX_CSV.parent.mkdir(parents=True, exist_ok=True)
    with INDEX_CSV.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(index_records)
    m3test = num(results['M3','test']['RMSE'], 'M3 test RMSE')
    m4test = num(results['M4_weather','test']['RMSE'], 'M4 test RMSE')
    diff = m4test-m3test
    def perf_row(split):
        a,b=results['M3',split],results['M4_weather',split]
        return f"| {split.replace('_',' ')} | {a['n_games']} | {fmt(a['RMSE'])} | {fmt(b['RMSE'])} | {num(b['RMSE'],'RMSE')-num(a['RMSE'],'RMSE'):+.3f} |"
    def coef_row(v, label):
        x=find_coef(coefs,v)
        return f"| {label} | {fmt(x['mean'])} | [{fmt(x['lower_95'])}, {fmt(x['upper_95'])}] |"
    markdown_table = '\n'.join(
        f"| {r['rank']} | {r['venue_id']} | {r['hfa_index']:.2f} | "
        f"[{r['hfa_index_lower_95']:.2f}, {r['hfa_index_upper_95']:.2f}] | {r['training_home_games']} |"
        for r in index_records[:15]
    )
    idx_report = f"""# Weather-adjusted NFL stadium home-field advantage index (M4)

**Scope:** physical venues observed during **2004–2015 training games**, ranked using the fitted M4 weather model. This is **not** a 2023 stadium ranking or an overall team power ranking. M4 was evaluated out of sample on 2016–2019; 2020 is sensitivity only. Weather observations stop in 2020.

## Definition

- **Venue effect:** Posterior estimate of `venue_base` from the weather-adjusted M4. The Stan definition incorporates modeled roof and altitude attributes plus a stadium residual. It is estimated after controlling for franchise/season strength, rest, travel, turf, game-day attendance and modeled outdoor weather.
- **HFA index:** `100 + 10 × venue_effect_points`. The reference **100** indicates **zero additional venue effect** relative to the model's common home-field component; every 10 index units represent one modeled scoring-margin point. This is a transparent **display scale**, not a fitted or validated new composite weighting scheme.
- **95% index interval:** Transform the same venue posterior's 2.5% and 97.5% quantiles with the formula above.
- **Ranking:** Descriptive ordering by posterior mean. Overlapping credible intervals make fine-grained rank claims uncertain; index values are associations, not causal venue effects.
- **Weather interpretation:** Weather was included as an explanatory adjustment, **not** as a fictional stadium-specific weather bonus. Turf is similarly controlled in the game-level design rather than automatically counted a second time in `venue_base`.
- **Coverage limitation:** Venues absent from the 2004–2015 training period have **no fitted venue index**, even if they operated in later seasons. Do not invent values for new venues.

## Ranked venues (top 15 of {len(index_records)})

| Rank | Venue ID | HFA index | 95% interval | Home games in training |
|---:|---|---:|---|---:|
{markdown_table}

[Full stadium index CSV](home_field_advantage_index.csv)

**Comparator:** `paired_M3_rank` refers only to M3 fitted on **the same weather+attendance-matched sample**. It does not refer to your earlier 2021–2023 holdout experiment.
"""
    INDEX_MD.write_text(idx_report, encoding='utf-8')
    raw_test_num=results['M4_weather','test']['n_games']
    results_doc=f"""# Weather M4 extension: results and interpretation

This is a **retrospective Bayesian sensitivity analysis** for the NFL home-field advantage research repository.

## Matched-sample methodology

Both **M3** (attendance aware) and **M4_weather** use identical games with reported attendance and usable historical weather. The M4 predictors include existing team strength, physical-stadium effects, roof, elevation, game-date turf, rest, travel and attendance, plus open-air kickoff wind, any recorded game precipitation, cold below 50°F and heat above 85°F. Weather effects are suppressed for indoor/unknown retractable-roof games.

- Training: **2004–2015**
- Validation: **2016–2017**
- Test: **2018–2019** ({raw_test_num} games)
- Sensitivity: **2020**, limited to games with reported attendance and matched weather.
- No weather source data for **2021–2023** in this extension. This is not directly comparable with the original 2021–2023 test score.

## Predictive evaluation

Lower RMSE is better. M4 − M3 is shown as the difference.

| Split | Matched games | M3 RMSE | M4 RMSE | M4 − M3 |
|---|---:|---:|---:|---:|
{perf_row('validation')}
{perf_row('test')}
{perf_row('2020_sensitivity')}

The test RMSE difference is **{diff:+.4f} points** (M4 minus M3); weather's apparent test gain is small and **not reproduced on validation or the 2020 sensitivity sample**. On the test set, the simpler M0 achieved **{fmt(results['M0','test']['RMSE'])} RMSE**, lower than either M3 or M4. Thus M4 is **not established as an overall predictive improvement**.

## M4 posterior effects

| Parameter | Posterior mean | 95% credible interval |
|---|---:|---|
{coef_row('baseline_home_advantage', 'Common home-field component (alpha0)')}
{coef_row('rest_diff', 'Rest difference (training-standardized)')}
{coef_row('surface_turf', 'Turf (model-scaled)')}
{coef_row('attendance_10k', 'Attendance (+10,000 spectators, centered)')}
{coef_row('wx_wind10', 'Outdoor wind (+10 mph)')}
{coef_row('wx_rain', 'Outdoor precipitation indicator')}
{coef_row('wx_cold10', 'Outdoor degrees below 50°F / 10')}
{coef_row('wx_hot10', 'Outdoor degrees above 85°F / 10')}

No individual weather predictor has a 95% credible interval excluding zero. The common home-field component is positive, but its value is conditional on the model coding/reference levels and should not be treated as a causal constant for every team or venue.

## RStan diagnostics

| Model | Maximum R-hat | Minimum effective sample size | Divergences |
|---|---:|---:|---:|
| M3 | {fmt(dx['M3']['max_Rhat'])} | {fmt(dx['M3']['min_n_eff'],0)} | {dx['M3']['divergences']} |
| M4_weather | {fmt(dx['M4_weather']['max_Rhat'])} | {fmt(dx['M4_weather']['min_n_eff'],0)} | {dx['M4_weather']['divergences']} |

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
"""
    DOC_PATH.parent.mkdir(parents=True, exist_ok=True)
    DOC_PATH.write_text(results_doc, encoding='utf-8')
    block = """<!-- weather-m4-index:start -->
### Weather-adjusted home-field advantage index (M4)

The [weather M4 results](docs/WEATHER_M4_RESULTS.md) compare the matched-sample attendance-aware M3 against M4 with outdoor wind, precipitation and temperature. The [stadium HFA index](results/venue_models_weather_m4/home_field_advantage_index.md) ranks M4 posterior venue effects with 95% credible intervals (**100 = no venue-specific adjustment; 10 index units = 1 scoring-margin point**). Weather's test RMSE benefit is very small and not consistent across evaluation periods. The index is historical (venues observed in 2004–2015 training), not a current stadium power ranking.
<!-- weather-m4-index:end -->"""
    readme = ROOT / 'README.md'
    if readme.exists():
        original = readme.read_text(encoding='utf-8')
        begin, end = '<!-- weather-m4-index:start -->', '<!-- weather-m4-index:end -->'
        if begin in original or end in original:
            if original.count(begin) != 1 or original.count(end) != 1 or original.index(end) < original.index(begin):
                raise SystemExit('README.md has inconsistent weather M4 markers; edit manually, not overwriting it')
            start = original.index(begin)
            stop = original.index(end) + len(end)
            updated = original[:start] + block + original[stop:]
        else:
            updated = original.rstrip() + '\n\n' + block + '\n'
        if updated != original:
            readme.write_text(updated, encoding='utf-8')
        print('PASS: Updated README.md M4/index section (rest of README preserved)')
    else:
        print('NOTICE: README.md does not exist; not creating or overwriting repository overview')

    print(f'PASS: Generated {INDEX_CSV.relative_to(ROOT)} ({len(index_records)} ranked historical venues)')
    print(f'PASS: Generated {INDEX_MD.relative_to(ROOT)}')
    print(f'PASS: Generated {DOC_PATH.relative_to(ROOT)}')
    print(f'PASS: Paired test games {raw_test_num}; M4-M3 test RMSE = {diff:+.4f}')
    print('Next: review files, stage only weather CSVs/code/results/docs; do not stage .rds or backups')


if __name__ == '__main__':
    main()
