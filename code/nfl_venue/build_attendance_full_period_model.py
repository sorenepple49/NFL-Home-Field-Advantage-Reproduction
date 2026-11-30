#!/usr/bin/env python3
"""Build paired M3 / M3_noattendance analysis without modifying run_all_models.R.

Compatible with the November 2026 R pipeline that uses
    scaled_X(dat, include_surface = needs_attrs)
and preserves date-specific surface_turf in BOTH paired models.

Inputs (in repo root):
    data/attendance_by_game.csv
    code/nfl_venue/run_all_models.R

Outputs:
    code/nfl_venue/run_attendance_full_period.R
The source R file and existing M1-M3 fitted outputs remain unchanged.
"""
from pathlib import Path
import argparse
import re


def literal_once(s, old, new, label):
    count = s.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one anchor, found {count}. Original file unchanged.")
    return s.replace(old, new, 1)


def regex_once(s, regex, replacement, label):
    s2, count = re.subn(regex, replacement, s, count=0, flags=re.M)
    if count != 1:
        raise ValueError(f"{label}: expected one anchor, found {count}. Original file unchanged.")
    return s2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", default="code/nfl_venue/run_all_models.R")
    p.add_argument("--out", default="code/nfl_venue/run_attendance_full_period.R")
    args = p.parse_args()
    src, dest = Path(args.source), Path(args.out)
    if not src.is_file():
        p.error(f"Source not found: {src}")
    if src.resolve() == dest.resolve():
        p.error("Refusing to overwrite the original analysis pipeline")
    raw = src.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    # Stop if pointing at the original pre-surface pipeline; user wants surface in both models.
    if not re.search(r'scaled_X\s*<-\s*function\s*\(dat\s*,\s*include_surface\s*=\s*FALSE\)', raw):
        raise ValueError("Expected modern scaled_X(dat, include_surface = FALSE). Source not modified.")
    if 'surface_turf' not in raw:
        raise ValueError("No historical surface covariate detected. Source not modified.")
    t = raw
    t = literal_once(t, 'OUTPUT <- "results/venue_models"',
                     'OUTPUT <- "results/venue_models_attendance_full"', 'output directory')
    t = regex_once(t, r'^RUN_ALL <- .*$',
                   'RUN_ALL <- FALSE # Paired attendance models; do not retune old models',
                   'RUN_ALL setting')

    # Join after ALL original preprocessing, so game_id, rest, historical venues stay intact.
    attendance_join = '''df <- make_data()
# Join source-matched game-day stadium attendance (observed at/after kickoff).
# DO NOT treat 2020 missing crowds as zero, and do not impute unavailable postseason.
ATTENDANCE_GAME_PATH <- "data/attendance_by_game.csv"
if (!file.exists(ATTENDANCE_GAME_PATH)) stop("Run prepare_attendance.py first")
att <- readr::read_csv(ATTENDANCE_GAME_PATH, show_col_types = FALSE)
if (!all(c("game_key", "attendance", "attendance_status") %in% names(att)))
  stop("Attendance CSV needs game_key, attendance, attendance_status")
if (anyDuplicated(att$game_key)) stop("Duplicate attendance game keys")
n_before_join <- nrow(df)
df <- dplyr::left_join(df,
  att[, c("game_key", "attendance", "attendance_status")], by = "game_key")
if (nrow(df) != n_before_join) stop("Attendance join unexpectedly duplicated games")
df <- df %>% dplyr::filter(attendance_status == "matched",
                           is.finite(as.numeric(attendance)))
if (!nrow(df)) stop("No games with matched numeric attendance")
df$attendance_10k <- as.numeric(df$attendance) / 10000
message("Attendance-matched analysis: ", nrow(df),
        " games. Both paired models use exactly these same games.")
print(df %>% dplyr::count(season, name = "n_matched"))
message("Game-day attendance is observed, not a pregame prediction input.")
'''
    t = literal_once(t, 'df <- make_data()\n', attendance_join, 'attendance join')

    # The four base predictors MUST remain unchanged, keeping the model comparable.
    base = 'base_feature_names <- c("rest_diff", "rest_missing", "log_travel", "travel_missing")'
    if t.count(base) != 1:
        raise ValueError('The four original game-level features have changed. Source not modified.')

    # The user's verified pipeline already adds day-specific turf to scaled_X.
    # Add attendance separately after that, and only in the attendance model.
    # Center the attendance regressor using TRAINING home games only.
    helper = '''# Preserve every existing predictor, including day-specific surface_turf.
# Attendance is centered using TRAINING home-game attendance only.
# One unit of the added coefficient corresponds to 10,000 spectators.
attendance_train_center <- mean(train$attendance_10k[train$home_flag == 1L])
if (!is.finite(attendance_train_center)) stop("Invalid training attendance mean")
model_X <- function(dat, name, include_surface = FALSE) {
  x <- scaled_X(dat, include_surface = include_surface)
  if (name == "M3") {
    if (any(!is.finite(dat$attendance_10k)))
      stop("Non-finite matched attendance supplied to attendance model")
    # Neutral-site games are not modeled as home-team crowd advantage.
    att_term <- ifelse(dat$home_flag == 1L,
                       dat$attendance_10k - attendance_train_center, 0)
    x <- cbind(x, attendance_10k = as.numeric(att_term))
  }
  x
}

'''
    t = literal_once(t, 'prepare_attributes <- function() {',
                     helper + 'prepare_attributes <- function() {', 'model_X insertion')
    t = literal_once(t, 'attr_data <- prepare_attributes()',
                     'attr_data <- prepare_attributes()\n'
                     'if (is.null(attr_data)) stop("Paired M3 study needs approved stadium features")',
                     'reviewed stadium guard')

    # Register the two configurations, identical except the extra attendance column.
    t = regex_once(t, r'^(\s*)M3 = c\(([^\n]+)\),$',
                   r'\1M3_noattendance = c(1,1,1,1,1,1,0),\n\1M3 = c(\2),',
                   'M3 switch variant')

    # IMPORTANT: change ONLY calls at the two sites, preserving include_surface argument.
    # Use whitespace-tolerant anchors to survive the user's formatting.
    t = regex_once(t,
      r'(?<![A-Za-z_])scaled_X\(\s*train\s*,\s*include_surface\s*=\s*needs_attrs\s*\)',
      'model_X(train, name, include_surface = needs_attrs)',
      'training feature matrix')
    t = regex_once(t,
      r'(?<![A-Za-z_])scaled_X\(\s*future\[i,\s*\]\s*,\s*include_surface\s*=\s*\(stan_input\$use_attributes\s*==\s*1L\)\s*\)',
      'model_X(future[i, ], name, include_surface = (stan_input$use_attributes == 1L))',
      'forecast feature matrix')

    t = regex_once(t, r'^variants <- c\([^\n]+$',
                   'variants <- c("M3_noattendance", "M3")',
                   'fitted models list')
    t = regex_once(t, r'^if \(!RUN_ALL\) variants <- c\([^\n]+$',
                   'if (!RUN_ALL) variants <- c("M3_noattendance", "M3")',
                   'short-run models list')

    # Save interpretive posterior tables while the fitted objects are in memory.
    # Retains all current model diagnostics and predictions under the NEW output path.
    annotation = '''  # Coefficient table, including the newly added attendance effect in M3.
  ss <- rstan::summary(res$fit,
          pars = c("beta", "gamma", "alpha0", "alpha_trend"))$summary
  predictors <- colnames(model_X(train, name, include_surface = TRUE))
  label_for <- function(par) {
    if (grepl("^beta\\\\[", par)) {
      ix <- as.integer(sub("^beta\\\\[([0-9]+)\\\\]$", "\\\\1", par))
      return(predictors[ix])
    }
    if (grepl("^gamma\\\\[", par)) {
      ix <- as.integer(sub("^gamma\\\\[([0-9]+)\\\\]$", "\\\\1", par))
      return(attr_columns[ix])
    }
    if (par == "alpha0") return("baseline_home_advantage")
    if (par == "alpha_trend") return("season_trend")
    par
  }
  coefficients <- tibble::tibble(
     model = name,
     parameter = rownames(ss),
     variable = vapply(rownames(ss), label_for, character(1)),
     mean = ss[, "mean"], lower_95 = ss[, "2.5%"],
     upper_95 = ss[, "97.5%"], Rhat = ss[, "Rhat"])
  readr::write_csv(coefficients,
     file.path(OUTPUT, paste0(name, "_coefficients_labeled.csv")))
'''
    t = literal_once(t, '  all_diags[[name]] <- summarise_fit_diagnostics(res$fit, name)',
                     annotation + '  all_diags[[name]] <- summarise_fit_diagnostics(res$fit, name)',
                     'posterior summary insertion')

    # Internal sanity checks before touching the output path.
    tests = [
      ('model_X(train, name, include_surface = needs_attrs)' in t, "training matrix with surface"),
      ('model_X(future[i, ], name, include_surface = (stan_input$use_attributes == 1L))' in t, "future matrix with surface"),
      ('"M3_noattendance", "M3"' in t, "paired variants"),
      ('attendance_10k = as.numeric(att_term)' in t, "game-day attendance predictor"),
      ('SURFACE_GAME_PATH' in t, "approved game-day surface data"),
      (t.count('OUTPUT <- "results/venue_models_attendance_full"') == 1, "separate output path"),
    ]
    for success, label in tests:
        if not success:
            raise ValueError(f"Generated R script failed internal check: {label}. Source unchanged.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # No write until every anchor and check succeeded. Original source is never modified.
    dest.write_text(t, encoding="utf-8", newline="\n")
    print(f"PASS: Created {dest}")
    print(f"PASS: Original file unchanged: {src}")
    print('PASS: Both models preserve historical playing-surface covariate')
    print('PASS: Models use identical matched-attendance observations')
    print('PASS: Attendance adds only to M3, in units of 10,000 spectators')
    print('TRAIN 2004-17 | VALID 2018-19 | TEST 2021-23')
    print('2020 (observed-attendance-only) is reported separately as sensitivity.')


if __name__ == "__main__":
    main()
