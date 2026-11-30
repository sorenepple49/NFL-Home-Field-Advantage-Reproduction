#!/usr/bin/env python3
"""Auditable 2000–2020 historical NFL weather preparation.

Reads the two uploaded Tom Bliss/WeatherData files (the file named games.xls
was actually CSV text), aggregates hourly measurements to each source game,
then optionally left-joins to the reviewed game/stadium crosswalk.

DOES NOT change existing model scripts or fill 2021–23 with fake weather.
No external Python dependencies.
"""
import collections
import csv
import datetime as dt
import pathlib
import re
import statistics
import zipfile

ROOT = pathlib.Path.cwd()
META_PATH = ROOT / 'data/weather_raw/games_metadata.csv'
ZIP_PATH = ROOT / 'data/weather_raw/games_weather.csv.zip'
SOURCE_OUTPUT = ROOT / 'data/weather_source_game_level.csv'
STUDY_CROSSWALK = ROOT / 'data/stadium_game_matches.csv'
STUDY_OUTPUT = ROOT / 'data/weather_by_game.csv'
AUDIT_OUTPUT = ROOT / 'results/venue_models_weather/weather_join_audit.csv'
MATCH_REVIEW = ROOT / 'results/venue_models_weather/weather_unmatched_review.csv'


def csv_reader(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def when(s):
    return dt.datetime.strptime(s.strip(), '%m/%d/%Y %H:%M')


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def mean(xs):
    vals = [x for x in xs if x is not None]
    return round(statistics.mean(vals), 4) if vals else ''


def extrema(xs, kind):
    vals = [x for x in xs if x is not None]
    return round(kind(vals), 4) if vals else ''


def clean(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())


# Historical rebrands are grouped by physical stadium.  The Minnesota
# U.S. Bank source label is anachronistically applied to PRE-2014 games;
# manually route these to the old venue for date-only crosswalk matching,
# and audit flag the metadata inconsistency. No coordinate accuracy implied.
VENUE_ALIASES = {
    'arrowheadstadium': 'kcarrowhead',
    'gehafieldatarrowheadstadium': 'kcarrowhead',
    'newerafield': 'buf', 'highmarkstadium': 'buf',
    'firstenergystadium': 'cle', 'huntingtonbankfield': 'cle',
    'clevelandbrownsstadium': 'cle',
    'fedexfield': 'was', 'northweststadium': 'was',
    'heinzfield': 'pit', 'acrisurestadium': 'pit',
    'paulbrownstadium': 'cin', 'paycorstadium': 'cin',
    'nrgstadium': 'hou', 'reliantstadium': 'hou',
    'mercedesbenzsuperdome': 'nosuperdome', 'caesarssuperdome': 'nosuperdome',
    'tiaabankfield': 'jax', 'tiaabankstadium': 'jax', 'everbankstadium': 'jax',
    'centurylinkfield': 'sea', 'lumenfield': 'sea',
    'the dome at americas center': 'stldome',
    'thedomeatamericascenter': 'stldome', 'edwardjonesdome': 'stldome',
    'oaklandcoliseum': 'oak', 'ringcentralcoliseum': 'oak',
    'dignityhealthsportspark': 'lacstubhub', 'stubhubcenter': 'lacstubhub',
    'mallofamericafield': 'minold',
    'usbankstadium': 'minnew',
    'tcfbankstadium': 'mintcf'
}


def venue_token(name, season):
    n = clean(name)
    if n == 'usbankstadium' and season <= 2013:
        return 'minold'
    return VENUE_ALIASES.get(n, n)


def aggregate(m, weather):
    kickoff = when(m['TimeStartGame'])
    ending = when(m['TimeEndGame'])
    season = int(m['Season'])
    in_game = []
    nearby = []
    for r in weather:
        measurement = when(r['TimeMeasure'])
        if kickoff <= measurement <= ending:
            in_game.append((measurement, r))
        minutes = abs((measurement-kickoff).total_seconds())/60
        if minutes <= 60:
            # Stable tie-break: prefer reading before actual kickoff.
            nearby.append((minutes, 1 if measurement > kickoff else 0, measurement, r))
    nearby.sort(key=lambda v: (v[0], v[1], v[2]))
    kick = nearby[0][3] if nearby else {}
    rs = [r for _,r in sorted(in_game)]
    get = lambda rows, k: [num(x.get(k, '')) for x in rows]
    precip_vals = [x for x in get(rs, 'Precipitation') if x is not None]
    distances = [x for x in get(weather, 'DistanceToStation') if x is not None]
    flag = 'historical_source_stadium_label' if clean(m['StadiumName']) == 'usbankstadium' and season <= 2013 else ''
    return {
        'weather_source_game_id':m['game_id'],
        'season':season,
        'game_date':kickoff.date().isoformat(),
        'source_stadium_name':m['StadiumName'],
        'source_start_local':m['TimeStartGame'],
        'source_end_local':m['TimeEndGame'],
        'source_venue_token':venue_token(m['StadiumName'],season),
        'source_stadium_warning':flag,
        'weather_source':weather[0]['Source'] if weather else '',
        'station_distance_miles_min':extrema(distances,min),
        'weather_observations':len(weather),
        'weather_in_game_observations':len(rs),
        'kickoff_nearest_minutes':round(nearby[0][0],1) if nearby else '',
        'kickoff_temp_f':num(kick.get('Temperature','')) if kick else '',
        'kickoff_wind_mph':num(kick.get('WindSpeed','')) if kick else '',
        'kickoff_humidity_pct':num(kick.get('Humidity','')) if kick else '',
        'kickoff_precip_in_hour':num(kick.get('Precipitation','')) if kick else '',
        'game_temp_mean_f':mean(get(rs,'Temperature')),
        'game_temp_min_f':extrema(get(rs,'Temperature'),min),
        'game_temp_max_f':extrema(get(rs,'Temperature'),max),
        'game_wind_mean_mph':mean(get(rs,'WindSpeed')),
        'game_wind_max_mph':extrema(get(rs,'WindSpeed'),max),
        'game_humidity_mean_pct':mean(get(rs,'Humidity')),
        'game_precip_total_in':round(sum(precip_vals),4) if precip_vals else '',
        'game_precip_hours':sum(x>0 for x in precip_vals),
        'game_any_precip':int(any(x>0 for x in precip_vals)) if precip_vals else '',
        'game_dewpoint_mean_f':mean(get(rs,'DewPoint')),
        'game_pressure_mean_inhg':mean(get(rs,'Pressure')),
    }


def write(path, rows, header=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not rows and not header:
        raise ValueError('No CSV rows to write: '+str(path))
    fields = header or list(rows[0])
    with open(path, 'w', encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
        writer.writeheader();writer.writerows(rows)



def normalize_crosswalk(rows):
    """Accept either the compact approved crosswalk or the reviewed full CSV.

    The stable key is SEASON|YYYY-MM-DD|HOME_TEAM|AWAY_TEAM.  The compact
    approved crosswalk distinguishes reviewed home matches from neutral
    sites by exact match_status; it does NOT claim to locate neutral venues.
    Refuse contradictions or unfamiliar statuses instead of guessing.
    """
    required = {'game_key', 'stadium_id', 'stadium_name', 'match_status'}
    if not rows or required - set(rows[0]):
        raise ValueError('Crosswalk lacks columns: ' +
                         ','.join(sorted(required - set(rows[0] if rows else []))))
    normalized = []
    for i, original in enumerate(rows, start=2):
        row = dict(original)
        key = (row['game_key'] or '').strip()
        parts = key.split('|')
        if len(parts) != 4:
            raise ValueError(f'Crosswalk row {i}: invalid game_key format: {key!r}')
        year, game_date, home_team, away_team = (p.strip() for p in parts)
        if not (year.isdigit() and len(year) == 4):
            raise ValueError(f'Crosswalk row {i}: invalid season in game_key')
        try:
            dt.date.fromisoformat(game_date)
        except ValueError as err:
            raise ValueError(f'Crosswalk row {i}: invalid date in game_key') from err
        if not home_team or not away_team:
            raise ValueError(f'Crosswalk row {i}: missing team name in game_key')
        expected = {'season':year, 'game_date':game_date,
                    'home_team':home_team, 'away_team':away_team}
        for field, parsed in expected.items():
            existing = (row.get(field) or '').strip()
            if existing and existing != parsed:
                raise ValueError(f'Crosswalk row {i}: {field} differs from game_key')
            row[field] = parsed
        status = (row['match_status'] or '').strip()
        current_flag = (row.get('home_flag') or '').strip()
        if current_flag in ('1', '1.0'):
            flag = '1'
        elif current_flag in ('0','0.0'):
            flag = '0'
        elif current_flag == '':
            # Only an approved MATCH is considered a verified physical
            # home venue; the producer labels neutrals not_required_neutral.
            if status == 'matched':
                flag = '1'
            elif status == 'not_required_neutral':
                flag = '0'
            else:
                flag = 'unknown'
        else:
            raise ValueError(f'Crosswalk row {i}: invalid home_flag {current_flag!r}')
        if status == 'matched':
            if flag != '1' or not row['stadium_id'] or not row['stadium_name']:
                raise ValueError(f'Crosswalk row {i}: invalid approved home match')
        elif status == 'not_required_neutral':
            if flag != '0':
                raise ValueError(f'Crosswalk row {i}: neutral status contradicts home_flag')
        elif flag == '1':
            # Unapproved home matches may be retained in the audit, but
            # never included in the weather modeling sample.
            pass
        else:
            raise ValueError(f'Crosswalk row {i}: ambiguous unverified status {status!r}')
        row['home_flag'] = flag
        normalized.append(row)
    return normalized

def main():
    # This version accepts the already-aggregated weather CSV. No source XLS
    # or raw hourly observations are needed.
    if not SOURCE_OUTPUT.is_file():
        raise SystemExit(f'Missing {SOURCE_OUTPUT}; copy the downloaded CSV into data/.')
    if not STUDY_CROSSWALK.is_file():
        raise SystemExit(f'Missing reviewed crosswalk {STUDY_CROSSWALK}.')
    source = csv_reader(SOURCE_OUTPUT)
    study = csv_reader(STUDY_CROSSWALK)
    required_source = {'weather_source_game_id', 'season', 'game_date',
                       'source_stadium_name', 'source_venue_token',
                       'weather_in_game_observations', 'weather_observations',
                       'kickoff_temp_f', 'kickoff_wind_mph',
                       'game_any_precip'}
    if not source or (required_source - set(source[0])):
        raise ValueError('Weather source is empty or lacks columns: '
                         + ','.join(sorted(required_source - set(source[0]))))
    # The owner-approved FINAL crosswalk stored in Git is intentionally
    # minimal: game_key, stadium_id, stadium_name, match_status.  The full
    # reviewed crosswalk has additional season/date/team/home_flag columns.
    # Normalize either version without inventing actual venues for neutral games.
    study = normalize_crosswalk(study)
    if len({r['game_key'] for r in study}) != len(study):
        raise RuntimeError('Duplicate study game keys; refusing weather merge')
    if len({r['weather_source_game_id'] for r in source}) != len(source):
        raise RuntimeError('Duplicate source game IDs')
    index = collections.defaultdict(list)
    for r in source:
        y = int(r['season'])
        if 2004 <= y <= 2020:
            # Re-evaluate the venue alias from source stadium name rather
            # than trusting existing alias output in case of version drift.
            index[y, r['game_date'], venue_token(r['source_stadium_name'], y)].append(r)
    out = []
    review = []
    audit = collections.Counter()
    used = collections.Counter()
    source_fields = list(source[0])
    for r in study:
        season = int(r['season'])
        got = None
        if season < 2004 or season > 2020:
            status = 'outside_source_years'
        elif r.get('home_flag') == '0':
            status = 'neutral_venue_unverified'
        elif r.get('home_flag') != '1' or r.get('match_status') != 'matched':
            status = 'study_stadium_unverified'
        else:
            m = index[season, r['game_date'], venue_token(r['stadium_name'], season)]
            if len(m) > 1:
                status = 'ambiguous_date_stadium'
            elif len(m) == 0:
                status = 'unmatched_date_stadium'
            elif not int(float(m[0]['weather_observations'] or 0)):
                status = 'source_weather_missing'
                got = m[0]
            elif not int(float(m[0]['weather_in_game_observations'] or 0)):
                status = 'no_in_game_weather'
                got = m[0]
            else:
                status = 'matched'
                got = m[0]
                used[got['weather_source_game_id']] += 1
        row = {'game_key':r['game_key'], 'season':season,
               'game_date':r['game_date'], 'home_team':r.get('home_team', ''),
               'away_team':r.get('away_team', ''),
               'stadium_id':r.get('stadium_id', ''),
               'stadium_name':r.get('stadium_name', ''),
               'weather_match_status':status}
        for col in source_fields:
            outcol = ('weather_' + col if col not in ('season', 'game_date')
                      else 'weather_source_' + col)
            row[outcol] = got[col] if got else ''
        out.append(row)
        audit[season, status] += 1
        if status != 'matched' and season <= 2020:
            review.append(row)
    if any(v > 1 for v in used.values()):
        raise RuntimeError('One weather game was matched to multiple study games')
    write(STUDY_OUTPUT, out)
    write(AUDIT_OUTPUT, [dict(season=y,weather_match_status=s,n_games=n)
                         for (y,s),n in sorted(audit.items())])
    write(MATCH_REVIEW, review, header=list(out[0]))
    print(f'Study rows: {len(out)}')
    print(f'Weather matched: {sum(r["weather_match_status"] == "matched" for r in out)}')
    print(f'Unmatched 2004-2020 study games: {len(review)}')
    print(f'Saved: {STUDY_OUTPUT}')
    print(f'Saved: {AUDIT_OUTPUT}')
    print('Review unmatched weather rows and historical source stadium-label warnings.')
    print('Existing model scripts and Git data are unchanged.')

if __name__ == '__main__':
    main()
