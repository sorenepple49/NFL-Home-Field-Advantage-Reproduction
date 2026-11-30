#!/usr/bin/env python3
"""Historical NFL HFA publication supplement. Never modifies source model/data files.

Outputs empirical home-margin and win rate (not causal/adjusted HFA), and original
M5 historical venue posteriors without extrapolating to new stadiums.
"""
import csv
import datetime as dt
import html
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path.cwd()
GAME = ROOT/'data/final/NFL_games.csv'
MATCH = ROOT/'results/venue_models/stadium_integration/stadium_game_matches_REVIEW.csv'
VENUES = ROOT/'results/venue_models/stadium_integration/stadium_features_REVIEW.csv'
M5 = ROOT/'results/venue_models_m5_influence/home_field_advantage_index_M5.csv'
OUT = ROOT/'docs/historical_hfa'

def load(p):
    if not p.is_file(): raise SystemExit(f'Missing required file: {p}')
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))

def save(name, rows, cols):
    with (OUT/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore');w.writeheader();w.writerows(rows)

def parse_date(s):
    s=s.strip()
    for fmt in ('%Y-%m-%d','%m/%d/%Y','%m/%d/%y'):
        try:return dt.datetime.strptime(s,fmt).date().isoformat()
        except ValueError:pass
    raise ValueError(f'Unexpected game date: {s}')

def namekey(s):return ' '.join(str(s).lower().strip().split())

# Legacy names may be in another dataset; this is a franchise normalization,
# not a re-assignment of designated hosts or a change to actual venue identity.
ALIASES = {
    'st. louis rams':'Los Angeles Rams', 'los angeles rams':'Los Angeles Rams',
    'san diego chargers':'Los Angeles Chargers','los angeles chargers':'Los Angeles Chargers',
    'oakland raiders':'Las Vegas Raiders','las vegas raiders':'Las Vegas Raiders',
    'washington redskins':'Washington Commanders','washington football team':'Washington Commanders',
    'washington commanders':'Washington Commanders',
}
def franchise(s):return ALIASES.get(namekey(s), s.strip())
def key(season,date,home,away):return (int(season),parse_date(date),namekey(franchise(home)),namekey(franchise(away)))
def safe_float(v):
    try:return float(v)
    except (ValueError,TypeError):return None

def stats(group):
    played=[r for r in group if r['margin'] is not None]
    wins=sum(x['margin']>0 for x in played)
    ties=sum(x['margin']==0 for x in played)
    return {'games':len(group),'scored_games':len(played),
            'avg_home_margin':round(mean(x['margin'] for x in played),3) if played else '',
            'home_win_pct':round(100*(wins+ties/2)/len(played),2) if played else ''}

def forest(filename,title,rows,mean_col,lo_col=None,hi_col=None,top=None):
    data=rows[:top] if top else rows
    data=[r for r in data if r.get(mean_col) not in ('',None)]
    if not data:return
    vals=[float(r[mean_col]) for r in data]
    if lo_col: vals += [float(r[lo_col]) for r in data if r.get(lo_col) not in ('',None)]
    if hi_col: vals += [float(r[hi_col]) for r in data if r.get(hi_col) not in ('',None)]
    lo=min(vals+[0]);hi=max(vals+[0]);pad=max(1,(hi-lo)*.12);lo-=pad;hi+=pad
    width=1160;left=325;right=110;toppx=105;rowh=29;height=toppx+rowh*len(data)+58
    x=lambda v:left+(v-lo)/(hi-lo)*(width-left-right)
    text=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">',
          '<rect width="100%" height="100%" fill="white"/>',
          f'<text x="26" y="40" font-family="Arial" fill="#18334a" font-size="22" font-weight="bold">{html.escape(title)}</text>',
          '<text x="26" y="66" font-family="Arial" fill="#536b7c" font-size="13">Historical descriptive outcomes are not strength-adjusted or causal effects; M5 is a separate model.</text>',
          f'<line x1="{x(0):.1f}" x2="{x(0):.1f}" y1="82" y2="{height-45}" stroke="#aa604b" stroke-dasharray="4 4"/>']
    for i,r in enumerate(data):
        y=toppx+i*rowh;label=str(r.get('label',''))
        if len(label)>39:label=label[:36]+'...'
        v=float(r[mean_col]);text.append(f'<text x="22" y="{y+5}" font-size="13" font-family="Arial" fill="#273e53">{html.escape(label)}</text>')
        if lo_col and hi_col and r.get(lo_col) not in ('',None) and r.get(hi_col) not in ('',None):
            text.append(f'<line x1="{x(float(r[lo_col])):.1f}" x2="{x(float(r[hi_col])):.1f}" y1="{y}" y2="{y}" stroke="#94b2c4" stroke-width="4"/>')
        else:
            text.append(f'<line x1="{x(0):.1f}" x2="{x(v):.1f}" y1="{y}" y2="{y}" stroke="#94b2c4" stroke-width="6"/>')
        text.append(f'<circle cx="{x(v):.1f}" cy="{y}" r="4" fill="#087d89"/>')
        text.append(f'<text x="{width-95}" y="{y+5}" font-size="13" font-family="Arial" fill="#273e53">{v:.2f}</text>')
    text.append('</svg>');(OUT/filename).write_text('\n'.join(text),encoding='utf-8')

def main():
    games=load(GAME);matches=load(MATCH);venues=load(VENUES);model=load(M5)
    OUT.mkdir(parents=True,exist_ok=True)
    venue_label={r['venue_id']:r['stadium_name'] for r in venues}
    # Match actual game by year/date/teams; reject duplicate ambiguity rather than selecting a venue arbitrarily.
    bykey=defaultdict(list)
    for r in matches:
        bykey[key(r['season'],r['game_date'],r['home_team'],r['away_team'])].append(r)
    selected=[];game_keys=set();missing=0
    for g in games:
        season=int(g['season'])
        if not (2004<=season<=2023):continue
        k=key(season,g['date'],g['home_team'],g['away_team'])
        if k in game_keys:raise SystemExit(f'Duplicate game key in source: {k}')
        game_keys.add(k)
        linked=bykey.get(k,[])
        if len(linked)>1:raise SystemExit(f'Ambiguous stadium matches for game: {k}')
        m=linked[0] if linked else None
        is_neutral=g['location'].strip().lower()=='neutral'
        is_home=g['location'].strip().lower()=='home'
        if not (is_neutral or is_home):raise SystemExit(f'Unrecognized location value: {g["location"]!r}')
        if m is None:missing+=1
        mid=(m or {}).get('stadium_id','').strip()
        match_status=(m or {}).get('match_status','').strip().lower()
        # Only matched physical venues receive attribution; do not credit a designated host on neutral ground.
        usable=bool(is_home and mid and match_status=='matched')
        hs=safe_float(g['home_score']);aways=safe_float(g['away_score'])
        selected.append({'season':season,'date':k[1], 'home_team':franchise(g['home_team']),
            'away_team':franchise(g['away_team']),'location':g['location'].strip(),
            'stadium_id':mid,'stadium_name':venue_label.get(mid,(m or {}).get('stadium_name','')),
            'match_status':match_status if m else 'unmatched_key',
            'eligible_home_venue':usable,'margin':hs-aways if hs is not None and aways is not None else None})
    # Require strong identity matching before claiming rankings, rather than silently dropping data.
    if missing > max(8,round(len(selected)*.01)):
        raise SystemExit(f'Found {missing}/{len(selected)} games without a unique stadium-game join. Inspect team names/date alignment; no figures written.')
    audit=[]
    for r in selected:
        audit.append({'season':r['season'],'date':r['date'],'designated_home_team':r['home_team'],
                      'away_team':r['away_team'],'location':r['location'],'stadium_id':r['stadium_id'],
                      'stadium_name':r['stadium_name'],'match_status':r['match_status'],
                      'credited_to_venue':str(r['eligible_home_venue']).lower(),
                      'home_minus_away_points':r['margin'] if r['margin'] is not None else ''})
    save('neutral_site_and_venue_audit_2004_2023.csv',audit,
         ['season','date','designated_home_team','away_team','location','stadium_id','stadium_name','match_status','credited_to_venue','home_minus_away_points'])
    eligible=[r for r in selected if r['eligible_home_venue']]
    # Use each 2023 franchise's modal home venue, not the top 30 distinct historical venues.
    teams2023=defaultdict(list)
    for r in eligible:
        if r['season']==2023:teams2023[r['home_team']].append(r)
    if len(teams2023)!=32:raise SystemExit(f'Expected 32 franchise histories represented in 2023, got {len(teams2023)}: {sorted(teams2023)}')
    current={t:Counter(r['stadium_id'] for r in rows).most_common(1)[0][0] for t,rows in teams2023.items()}
    current_ids=set(current.values())
    if len(current_ids)!=30:
        print(f'WARNING: 2023 home assignments imply {len(current_ids)} distinct primary stadiums (expected 30). Review audit before presenting as current 30.')
    bystadium=defaultdict(list)
    for r in eligible: bystadium[r['stadium_id']].append(r)
    stadium_rows=[]
    for sid in current_ids:
        grp=bystadium[sid];s=stats(grp)
        stadium_rows.append({'stadium_id':sid,'label':venue_label.get(sid,sid),
             'franchises_2023':' / '.join(sorted(t for t,v in current.items() if v==sid)),**s})
    stadium_rows.sort(key=lambda r:float(r['avg_home_margin']) if r['avg_home_margin']!='' else -999,reverse=True)
    for i,r in enumerate(stadium_rows,1):r['rank']=i
    save('current_2023_stadiums_historical_observed.csv',stadium_rows,
         ['rank','stadium_id','label','franchises_2023','games','scored_games','avg_home_margin','home_win_pct'])
    byfranchise=defaultdict(list)
    for r in eligible:byfranchise[r['home_team']].append(r)
    franchise_rows=[]
    for team,grp in byfranchise.items():franchise_rows.append({'label':team,**stats(grp)})
    franchise_rows.sort(key=lambda r:float(r['avg_home_margin']) if r['avg_home_margin']!='' else -999,reverse=True)
    for i,r in enumerate(franchise_rows,1):r['rank']=i
    save('franchise_historical_observed_2004_2023.csv',franchise_rows,
         ['rank','label','games','scored_games','avg_home_margin','home_win_pct'])
    if len(franchise_rows)!=32:raise SystemExit(f'Expected 32 franchises, found {len(franchise_rows)}')
    # Preserve M5 posterior values and time period: do not call these full-period or modern-stadium estimates.
    m5rows=[]
    for r in model:
        if r.get('model')!='M5_full':raise SystemExit('Unexpected M5 model label')
        m5rows.append({'label':r.get('stadium_label') or r.get('stadium_name') or venue_label.get(r['venue_id'],r['venue_id']),
                       'venue_id':r['venue_id'],'rank':'','hfa_index':r['hfa_index'],
                       'hfa_index_lower_95':r['hfa_index_lower_95'],
                       'hfa_index_upper_95':r['hfa_index_upper_95'],
                       'trained_games':r['train_games']})
    m5rows.sort(key=lambda r:float(r['hfa_index']),reverse=True)
    for i,r in enumerate(m5rows,1):r['rank']=i
    save('m5_all_historical_venues_training_period.csv',m5rows,
         ['rank','venue_id','label','trained_games','hfa_index','hfa_index_lower_95','hfa_index_upper_95'])
    forest('franchise_historical_observed_2004_2023.svg',
           '32 NFL franchises: observed home scoring margins, 2004–2023',franchise_rows,'avg_home_margin')
    forest('current_2023_stadiums_historical_observed.svg',
           '2023 primary home stadiums: historical observed margins',stadium_rows,'avg_home_margin')
    forest('m5_all_historical_venues_training_period.svg',
           'M5: all fitted historical venues, training period 2004–2015',m5rows,
           'hfa_index','hfa_index_lower_95','hfa_index_upper_95')
    location_count=Counter(r['location'] for r in selected)
    report=f'''# Historical NFL home-field comparison (2004–2023)\n\nGenerated directly from local project CSVs; source data and M5 model are untouched.\n\n- Research-period games: {len(selected)}; neutral-designated: {location_count.get('Neutral',0)}.\n- True designated-home games with matched physical venue: {len(eligible)}.\n- Unmatched game keys: {missing}.\n- Distinct 2023 primary stadiums: {len(current_ids)} (expected 30).\n- Distinct franchises: {len(franchise_rows)} (expected 32).\n- Original M5 historical venue estimates: {len(m5rows)}; fitted on 2004–2015 only.\n\n**Interpretation:** Franchise and primary-venue charts show *observed* home-team scoring margin, not a home-versus-away strength-adjusted effect; favorable team quality can increase these margins. Ties count as half a win in win percentages. Games labeled `Neutral` never contribute to these venue or franchise home figures. Games with unresolved stadium matches are omitted from venue-attributed figures and remain in the audit. The 2023 stadium list comes from the most common verified 2023 home venue for each franchise. Historical results pool those venues over the 2004–2023 window only while active. An M5 index of 100 is zero **additional** venue effect beyond common HFA; the M5 venue index is not a 2023 forecast. We have not calculated a strength-adjusted 2004–2023 franchise HFA or posterior interval for franchise aggregates.\n\nBefore publication, inspect the full audit for temporary homes incorrectly labeled `Home` by the input source; such games must not be interpreted as home-ground advantage without manual classification.\n'''
    (OUT/'README.md').write_text(report,encoding='utf-8')
    print(report)
    print(f'Wrote CSVs and SVGs to {OUT}')

if __name__=='__main__':main()
