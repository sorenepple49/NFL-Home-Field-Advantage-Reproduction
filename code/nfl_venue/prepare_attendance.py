#!/usr/bin/env python3
"""Join team-week attendance to NFL game records through official season/week schedule.

No API access required; uses local CSVs. Never imputes unavailable crowds.
Output includes ALL eligible original games so main study can stay unchanged.
"""
import argparse
import csv
import datetime as dt
import os
from collections import Counter, defaultdict
from pathlib import Path

TEAM_NICK = {
    "ARI": "Cardinals", "ARZ": "Cardinals", "ATL": "Falcons",
    "BAL": "Ravens", "BUF": "Bills", "CAR": "Panthers", "CHI": "Bears",
    "CIN": "Bengals", "CLE": "Browns", "DAL": "Cowboys", "DEN": "Broncos",
    "DET": "Lions", "GB": "Packers", "GNB": "Packers", "HOU": "Texans",
    "IND": "Colts", "JAX": "Jaguars", "JAC": "Jaguars", "KC": "Chiefs",
    "KAN": "Chiefs", "LAC": "Chargers", "SD": "Chargers", "SDG": "Chargers",
    "LAR": "Rams", "LA": "Rams", "STL": "Rams", "LV": "Raiders",
    "OAK": "Raiders", "MIA": "Dolphins", "MIN": "Vikings",
    "NE": "Patriots", "NWE": "Patriots", "NO": "Saints", "NOR": "Saints",
    "NYG": "Giants", "NYJ": "Jets", "PHI": "Eagles", "PIT": "Steelers",
    "SF": "49ers", "SFO": "49ers", "SEA": "Seahawks", "TB": "Buccaneers",
    "TAM": "Buccaneers", "TEN": "Titans", "WAS": "Redskins",
    "WSH": "Redskins", "WFT": "Redskins", "WS": "Redskins",
}
NICKS = set(TEAM_NICK.values())


def nickname(value):
    x = str(value or "").strip()
    if not x:
        return ""
    if x.upper() in TEAM_NICK:
        return TEAM_NICK[x.upper()]
    # Whole team names in final datasets; nickname is enough to distinguish 32 teams.
    if x == "Commanders":
        return "Redskins"  # 2023 source name, historical alias used as join key
    if x in NICKS:
        return x
    if x.lower() in ("washington football team", "washington commanders"):
        return "Redskins"  # historical 2004-19 file label
    for last in sorted(NICKS, key=len, reverse=True):
        if x.casefold().endswith(" " + last.casefold()):
            return last
    return ""  # Unknown aliases must be audited, not guessed.


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def date_of(value):
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%m/%d/%y"):
        try:
            return dt.datetime.strptime(str(value).strip()[:10], fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def truthy(value):
    return str(value or "").strip().lower() in ("true", "t", "1", "yes")


def numeric(value):
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def write_csv(path, fieldnames, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--games", default="data/final/NFL_games.csv")
    ap.add_argument("--attendance", default="data/attendance_source.csv")
    ap.add_argument("--schedule", default="data/nflverse_schedule.csv")
    ap.add_argument("--out", default="data/attendance_by_game.csv")
    ap.add_argument("--audit", default="results/venue_models_attendance/attendance_join_audit.csv")
    ap.add_argument("--min-coverage", type=float, default=0.95)
    args = ap.parse_args()
    for p in (args.games, args.attendance, args.schedule):
        if not Path(p).is_file():
            ap.error("Input missing: " + str(p))

    at = {}
    years = set()
    bad_source = []
    for r in read(args.attendance):
        year = int(r["year"])
        years.add(year)
        team = nickname(r.get("team_name", ""))
        if not team:
            bad_source.append((year, r.get("team_name")))
            continue
        week = int(r["week"])
        key = (year, week, team)
        if key in at:
            raise SystemExit("ERROR: Duplicate attendance team-week: " + repr(key))
        n = numeric(r["weekly_attendance"])
        at[key] = int(n) if n is not None and n >= 0 and n.is_integer() else None
    if bad_source:
        raise SystemExit("ERROR: Unrecognized attendance team aliases: " + repr(bad_source[:10]))

    # nflverse schedules: season, gameday, home_team, away_team, week, game_type.
    schedules = {}
    for r in read(args.schedule):
        typ = str(r.get("game_type") or r.get("season_type") or "REG").upper().strip()
        if typ not in ("REG", "REGULAR"):
            continue
        year = int(r["season"])
        if year not in years:
            continue
        d = date_of(r.get("gameday") or r.get("date"))
        home, away = nickname(r.get("home_team")), nickname(r.get("away_team"))
        if not (d and home and away):
            continue
        wk = int(r["week"])
        if wk < 1 or wk > (18 if year >= 2021 else 17):
            continue
        key = (year, d, home, away)
        if key in schedules:
            raise SystemExit("ERROR: Duplicate schedule match key: " + repr(key))
        schedules[key] = wk

    output = []
    used = set()
    keys = set()
    total = Counter()
    for r in read(args.games):
        year = int(r["season"])
        if not (2004 <= year <= 2023 and truthy(r.get("satisfies_cutoff", "true"))):
            continue
        if numeric(r.get("home_score")) is None or numeric(r.get("away_score")) is None:
            continue
        date = date_of(r.get("date"))
        raw_h, raw_a = str(r.get("home_team", "")).strip(), str(r.get("away_team", "")).strip()
        if not (date and raw_h and raw_a):
            continue
        key = f"{year}|{date}|{raw_h}|{raw_a}"
        if key in keys:
            # The analysis calls distinct(); preserve one game record only.
            continue
        keys.add(key)
        h, a = nickname(raw_h), nickname(raw_a)
        wk = schedules.get((year, date, h, a))
        if year not in years:
            status, n = "outside_source_years", None
        elif not h or not a:
            status, n = "unrecognized_team_name", None
        elif wk is None:
            status, n = "not_in_regular_schedule", None
        else:
            home_a, away_a = at.get((year, wk, h)), at.get((year, wk, a))
            if home_a is None:
                status, n = "attendance_missing", None
            elif away_a is not None and home_a != away_a:
                status, n = "home_away_attendance_conflict", None
            else:
                status, n = "matched", home_a
        output.append({
            "game_key": key, "season": year, "game_date": date,
            "home_team": raw_h, "away_team": raw_a, "week": wk if wk is not None else "",
            "attendance": n if n is not None else "",
            "attendance_status": status,
            "attendance_source": ("pfr_2020_team_week" if year == 2020 else "pfr_2021_team_week" if year == 2021 else "pfr_2022_team_week" if year == 2022 else "pfr_2023_team_week" if year == 2023 else "uploaded_2000_2019_team_week"),
        })
        total[(year, status)] += 1

    audit = []
    for (year, status), count in sorted(total.items()):
        audit.append({"season": year, "attendance_status": status, "n_games": count})
    fields = ["game_key", "season", "game_date", "home_team", "away_team",
              "week", "attendance", "attendance_status", "attendance_source"]
    write_csv(args.out, fields, output)
    write_csv(args.audit, ["season", "attendance_status", "n_games"], audit)

    valid = [r for r in output if r["season"] in years]
    match = sum(r["attendance_status"] == "matched" for r in valid)
    regular = match + sum(r["attendance_status"] in
                 ("attendance_missing", "home_away_attendance_conflict") for r in valid)
    unmatched = Counter(r["attendance_status"] for r in valid if r["attendance_status"] != "matched")
    print("Source years: ", min(years), "to", max(years))
    print("Study games:  ", len(output), "(2004-2023 eligible rows, unique game keys)")
    print("Attendance matches (available source seasons):", match)
    print("Known schedule regular games with no usable attendance:", regular - match)
    print("Not matched to schedule (includes postseason):", unmatched.get("not_in_regular_schedule", 0))
    print("Other unmatched statuses:", dict(unmatched))
    print("Available source seasons: 2004-2023. 2020 blank crowds and 2021 reporting gaps remain explicitly missing.")
    for y, n_expected in ((2020, 256), (2021, 272), (2022, 271), (2023, 272)):
        print(f"{y} matched:", sum(r["season"] == y and r["attendance_status"] == "matched" for r in output),
              f"of {n_expected} completed regular-season games before study filters")
    print("Written:", args.out, "and", args.audit)
    if not match:
        raise SystemExit("ERROR: No matches. Check schedule format/team identifiers.")
    if regular and match / regular < args.min_coverage:
        raise SystemExit(f"ERROR: Regular-season attendance coverage {match}/{regular} < {args.min_coverage:.1%}. Review the audit before modeling.")


if __name__ == "__main__":
    main()
