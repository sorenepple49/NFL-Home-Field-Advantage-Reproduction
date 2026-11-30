# NFL attendance integration — all study seasons now represented (2004–2023)

This updates the earlier attendance add-on with the **user's 2020 and 2021 PFR team-week tables**, alongside already integrated 2022/2023 tables and 2000–2019 records. It does **not** modify your original `run_all_models.R` or replace existing M1–M3 results.

## Source coverage and audit

- `data/attendance_source.csv`: **13,118 team-week records**, 2000–2023, with 2004–2023 the study scope.
- 2020: 32 teams × 17 weeks = 544 team-week records (216 numeric; 296 empty; 32 byes). **108 regular-season games with positive reported attendance**, 148 games with blank crowd entries; league total **1,210,937** attending games with reported figures. This is a COVID-restricted season. Blank is **not automatically converted to zero**.
- 2021: 32 teams × 18 weeks = 576 team-week records (540 numeric; 4 blanks; 32 byes). **270 games with numerical crowd figures; 2 games missing values** in the supplied table. League total **18,160,092**. The four blank team-week entries are Bills and Buccaneers in Week 14, and Browns and Raiders in Week 15. **Those were played games: do NOT impute zero**.
- 2022: 271 completed regular season games, 18,819,164 attendees; canceled Week 17 Bills–Bengals contest explicitly noted in `data/attendance_2022_week_status.csv`.
- 2023: 272 regular season games, 18,911,116 attendees.

For the 2020 and 2021 tables, every team's `Home + Away` equals `Total`; the sum of each team's numerical week cells equals `Total`; the league's week totals equal half the sum of the two teams' figures, and each positive weekly count occurs an even number of times. These are consistency checks, **not independent box-score verification of each game**.

Source references:
- https://www.pro-football-reference.com/years/2020/attendance.htm
- https://www.pro-football-reference.com/years/2021/attendance.htm
- https://www.pro-football-reference.com/years/2022/attendance.htm
- https://www.pro-football-reference.com/years/2023/attendance.htm

## Installation in the existing GitHub working tree

Extract into repository root. This replaces only prior add-on files with updated ones.

```powershell
Expand-Archive -Path "$HOME\Downloads\NFL_Attendance_Complete_2020_2023_Addon.zip" -DestinationPath "." -Force
Invoke-WebRequest -Uri "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv" -OutFile "data\nflverse_schedule.csv"
python code/nfl_venue/prepare_attendance.py
Import-Csv "results\venue_models_attendance\attendance_join_audit.csv" | Format-Table -AutoSize
```

`data/attendance_by_game.csv` includes at most one attendance count per eligible game after joining NFL's season/week schedule. **This is not 13,118 different games**—each game's attendance appears under both participating teams in the raw source. Check counts against your study sample, which excludes certain games. `prepare_attendance.py` has not been run on your *current* GitHub repo, so the full merged-game coverage is **not yet verified**.

For a paired full-period comparison, with both models fit and tested on the **same attendance-observed games**:

```powershell
python code/nfl_venue/build_attendance_full_period_model.py
Rscript code/nfl_venue/run_attendance_full_period.R
```

This writes into `results/venue_models_attendance_full/` (not the original results). It creates `M3_noattendance` and `M3`, using the original chronological TRAIN 2004–2017, validation 2018–2019, and TEST 2021–2023 splits. The partial 2020 cohort is shown only as a separate sensitivity split; do not interpret it as representative without verifying spectator restrictions and the absent crowd values. This builder is a source-text patch **for the current script layout**; it checks exact text anchors and stops if the source changes instead of silently modifying the original. Check resulting script and training/test counts before trusting the outputs.

The older `build_attendance_model.py` remains available for the **2004–2019 only** paired analysis; it does not replace the full-period model.

## Important statistical limitations

- **2020 blanks are not confirmed zeros**. Excluding them removes many fanless games; special pandemic/no-fan treatment requires independently documented game-level attendance statuses. Treat missingness as potentially non-random.
- Attendance is observed during the contest; using actual attendance conditions the evaluation on known same-game values. This is explanatory association, **not a genuine before-the-game forecast**.
- 2021 has two game attendance values missing; exclude the same games from both sides of any predictive comparison.
- Compare the original 2004–2023 M3 vs M1 results only on the original cohort, not directly to an attendance-augmented run on a different sample. A paired no-attendance M3 must be fit on exactly the same selected games.
- Counts do not tell us home versus visiting supporters; a verified stadium capacity variable would enable an occupancy-percentage analysis.
- Stadium, franchise, season, roof and travel may confound attendance effects; avoid causal claims. COVID-era restrictions especially need separate treatment.
- PFR reuse terms apply to the supplied data; cite the source.
