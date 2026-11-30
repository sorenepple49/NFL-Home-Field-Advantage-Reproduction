#!/usr/bin/env python3
"""Generate a separate M3-attendance vs M4-weather RStan analysis.

Run from repository root after prepare_weather_from_processed.py.
Reads existing, user-validated code/nfl_venue/run_attendance_full_period.R.
Does not overwrite any original model, code, or result file.
"""
from pathlib import Path
import re

SOURCE = Path('code/nfl_venue/run_attendance_full_period.R')
TARGET = Path('code/nfl_venue/run_weather_m4.R')


def once(s, old, new, label):
    n = s.count(old)
    if n != 1:
        raise ValueError(f'{label}: expected exactly one anchor, found {n}. Source unchanged.')
    return s.replace(old, new, 1)


def regex_once(s, pattern, replacement, label):
    updated, n = re.subn(pattern, replacement, s, flags=re.M)
    if n != 1:
        raise ValueError(f'{label}: expected exactly one anchor, found {n}. Source unchanged.')
    return updated


def main():
    if not SOURCE.is_file():
        raise SystemExit(f'Missing {SOURCE}. Run previous attendance analysis first.')
    for p in ['data/weather_by_game.csv', 'data/attendance_by_game.csv',
              'data/stadium_features.csv', 'data/stadium_surface_by_game.csv',
              'data/stadium_game_matches.csv']:
        if not Path(p).is_file():
            raise SystemExit(f'Missing {p}. Weather and original stadium inputs must exist.')
    src = SOURCE.read_text(encoding='utf-8-sig').replace('\r\n','\n')
    if 'model_X <- function(dat, name, include_surface = FALSE)' not in src:
        raise ValueError('Requires your completed November attendance model with model_X(...).')
    if 'surface_turf' not in src or 'attendance_10k' not in src:
        raise ValueError('Source is missing the previously modeled surface/attendance predictors.')
    txt = src
    txt = once(txt, 'OUTPUT <- "results/venue_models_attendance_full"',
               'OUTPUT <- "results/venue_models_weather_m4"', 'output folder')

    weather_join = r'''# --- Add audited game-level weather (2004-2020 only) ---
WX_PATH <- "data/weather_by_game.csv"
if (!file.exists(WX_PATH)) stop("Run prepare_weather_from_processed.py first")
wx <- readr::read_csv(WX_PATH, show_col_types = FALSE)
required_wx <- c("game_key", "weather_match_status",
                 "weather_kickoff_temp_f", "weather_kickoff_wind_mph",
                 "weather_game_any_precip")
if (length(setdiff(required_wx, names(wx))))
  stop("Weather CSV missing columns: ", paste(setdiff(required_wx, names(wx)), collapse=", "))
if (anyDuplicated(wx$game_key)) stop("Duplicate weather game keys")
n_before_weather <- nrow(df)
df <- dplyr::left_join(df, wx[, required_wx], by="game_key")
if (nrow(df) != n_before_weather) stop("Weather join changed game count")
df <- df %>% dplyr::filter(weather_match_status == "matched")
df$wx_temp_raw <- as.numeric(df$weather_kickoff_temp_f)
df$wx_wind_raw <- as.numeric(df$weather_kickoff_wind_mph)
df$wx_precip_raw <- as.numeric(df$weather_game_any_precip)
df <- df %>% dplyr::filter(is.finite(wx_temp_raw), is.finite(wx_wind_raw),
                           is.finite(wx_precip_raw))
if (!nrow(df)) stop("No attendance-and-weather matched games")
# Roof type is taken from the same approved stadium metadata as M3.
# A retractable roof is treated as indoor/unknown unless verified game-day status exists.
roof_data <- readr::read_csv(FEATURES_PATH, show_col_types = FALSE)
if (!all(c("venue_id", "roof_type") %in% names(roof_data)))
  stop("Approved stadium features need venue_id and roof_type")
if (anyDuplicated(roof_data$venue_id)) stop("Duplicate metadata venue IDs")
roof_data <- roof_data %>% dplyr::select(venue_id, roof_type)
df <- dplyr::left_join(df, roof_data, by="venue_id")
if (anyNA(df$roof_type)) stop("Weather-matched games have unclassified roof type")
df$wx_outdoor <- as.integer(tolower(trimws(df$roof_type)) == "open" &
                            df$home_flag == 1L)
# Interpret each coefficient only for open-air games. Zero weather values
# for domes/retractable roofs whose actual game-day status is not documented.
df$wx_wind10 <- ifelse(df$wx_outdoor == 1L, df$wx_wind_raw/10, 0)
df$wx_rain <- ifelse(df$wx_outdoor == 1L, df$wx_precip_raw, 0)
df$wx_cold10 <- ifelse(df$wx_outdoor == 1L,
                       pmax(50-df$wx_temp_raw, 0)/10, 0)
df$wx_hot10 <- ifelse(df$wx_outdoor == 1L,
                      pmax(df$wx_temp_raw-85, 0)/10, 0)
message("Weather+attendance matched analysis: ",nrow(df), " games")
print(df %>% dplyr::count(season, name="n_weather_attendance"))
readr::write_csv(df %>% dplyr::count(season, name="n_games"),
  file.path(OUTPUT, "dataset_counts_by_season.csv"))
readr::write_csv(df %>% dplyr::count(season, wx_outdoor, name="n_games"),
  file.path(OUTPUT, "weather_outdoor_game_audit.csv"))
message("Observed historical weather: retrospective analysis, not pregame forecasts")

'''
    txt = once(txt, 'train <- df %>% filter(season %in% 2004:2017)',
               weather_join + 'train <- df %>% filter(season %in% 2004:2015)', 'weather join and training split')
    txt = once(txt, 'valid <- df %>% filter(season %in% 2018:2019)',
               'valid <- df %>% filter(season %in% 2016:2017)', 'validation split')
    txt = once(txt, 'test <- df %>% filter(season %in% 2021:2023)',
               'test <- df %>% filter(season %in% 2018:2019)', 'test split')
    txt = once(txt,
       'from_season = c(2004, 2018, 2021, 2020),\n                     to_season = c(2017, 2019, 2023, 2020)',
       'from_season = c(2004, 2016, 2018, 2020),\n                     to_season = c(2015, 2017, 2019, 2020)',
       'split documentation')
    # Reuse attendance term in *both* paired models; append weather only to M4.
    txt = once(txt, '  if (name == "M3") {',
               '  if (name %in% c("M3", "M4_weather")) {', 'retaining attendance for both')
    wx_model = '''  if (name == "M4_weather") {
    weather_vars <- c("wx_wind10", "wx_rain", "wx_cold10", "wx_hot10")
    w <- as.matrix(dat[, weather_vars, drop = FALSE])
    if (any(!is.finite(w))) stop("Non-finite weather in model_X")
    x <- cbind(x, w)
  }
'''
    txt = once(txt,
       '  x\n}\n\nprepare_attributes <- function() {',
       wx_model+'  x\n}\n\nprepare_attributes <- function() {',
       'weather feature-matrix inclusion')
    # Only weather variant is novel; the control is the unchanged M3 with attendance.
    txt = regex_once(txt,
       r'^(\s*)M3 = c\(([^\n]+)\),$',
       r'\1M3 = c(\2),\n\1M4_weather = c(\2),',
       'M4_weather Stan configuration')
    txt = regex_once(txt, r'^variants <- c\([^\n]+$',
                     'variants <- c("M3", "M4_weather")', 'variants')
    txt = regex_once(txt, r'^if \(!RUN_ALL\) variants <- c\([^\n]+$',
                     'if (!RUN_ALL) variants <- c("M3", "M4_weather")',
                     'short-run variants')
    txt = once(txt,
       'if (name %in% c("M3b", "M3c", "M3") && is.null(attr_data)) {',
       'if (name %in% c("M3b", "M3c", "M3", "M4_weather") && is.null(attr_data)) {',
       'stadium-attributes guard')
    # Informative printed labels for 2020 sensitivity (only numeric crowd games).
    txt = once(txt, '# Coefficient table, including the newly added attendance effect in M3.',
       '# Posterior coefficient tables for paired attendance-aware M3 and M4 weather.',
       'coefficient heading')
    expected = ['M4_weather = c(', 'weather_outdoor_game_audit.csv',
                'x <- cbind(x, w)',
                'model_X(train, name, include_surface = needs_attrs)',
                'model_X(future[i, ], name, include_surface = (stan_input$use_attributes == 1L))',
                'variants <- c("M3", "M4_weather")',
                'SURFACE_GAME_PATH',
                'OUTPUT <- "results/venue_models_weather_m4"']
    for needle in expected:
        if needle not in txt:
            raise ValueError(f'Generated R script failed safety check: {needle}')
    if TARGET.resolve() == SOURCE.resolve():
        raise ValueError('Refusing to overwrite input R code')
    if TARGET.exists():
        raise ValueError(f'{TARGET} already exists. Move/archive it before regenerating; nothing changed.')
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(txt, encoding='utf-8', newline='\n')
    print(f'PASS: Generated {TARGET}')
    print(f'PASS: Original attendance R script untouched: {SOURCE}')
    print('PASS: M3 and M4 retain attendance, stadium effects, rest, travel and surface')
    print('PASS: M4 adds outdoor wind, game precipitation, cold and hot kickoff conditions')
    print('TRAIN 2004-15 | VALID 2016-17 | TEST 2018-19 | 2020 sensitivity')
    print('Outputs: results/venue_models_weather_m4')

if __name__ == '__main__':
    main()
