"""
Interactive (HTML) version of the weekly NHSN Hospital Respiratory Dataset (HRD) figure.

The figure mirrors the static 3x3 PNG/PDF made by `visualise_HRD_data()` in `HRD_data_workflow.py`:

    columns: Influenza | COVID-19 | RSV
    rows:    whole season (linear) | whole season (log10) | last 60 days with the two previous data vintages

but adds a dropdown to toggle between the US total and every individual state (+ DC and PR).
The output is a single HTML file that can be posted on Slack and opened in any browser.

Usage
-----
Called from `HRD_data_workflow.py` every week. To (re)build the page from the archived data without
downloading anything or posting to Slack, run:

    python HRD_interactive_html.py [output.html] [--inline]

`--inline` embeds plotly.js (~4.5 MB) so the page also works offline; by default it is loaded from the plotly CDN.
"""

import os
import sys
import glob
import json
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import plotly
import plotly.offline
import matplotlib
from plotly.subplots import make_subplots

abs_dir = os.path.dirname(os.path.abspath(__file__))

# Historic datasets (same files as the static figure)
HISTORIC_FLU = 'data/raw/historic_data/2026-09-07_updated_historic_flu.csv'
HISTORIC_RSV_NET = 'data/raw/historic_data/2025-09-15_updated_historic_rsv_RSV-NET.csv'
HISTORIC_RSV_NHSN = 'data/raw/historic_data/2026-09-07_updated_historic_rsv_NHSN.csv'

# Same settings as the static figure
SWITCH_MONTH = 8                     # seasons run Aug 1 -> Aug 1
EXCLUDE_YEARS = [2020, 2021]
N_YEARS = {'flu': 10, 'covid': 3, 'rsv': 5}
LEN_YEARS = 10                       # number of colours in the historic colour ramp
DISEASES = [('flu', 'Influenza', 'influenza_incidence'),
            ('covid', 'COVID-19', 'covid_incidence'),
            ('rsv', 'RSV', 'RSV_incidence')]


###############
## Utilities ##
###############

def _season_bounds(date, switch_month=SWITCH_MONTH):
    year = date.year if date >= datetime(date.year, switch_month, 1) else date.year - 1
    return datetime(year, switch_month, 1), datetime(year + 1, switch_month, 1)


def _past_years(n, year, exclude=EXCLUDE_YEARS):
    out, y = [], year - 1
    while len(out) < n:
        if y not in exclude:
            out.append(y)
        y -= 1
    return out


def _season_colours():
    """Same colours (turbo ramp) and line styles as the static figure, indexed by how many seasons back."""
    cmap = matplotlib.colormaps['turbo']
    colours = [matplotlib.colors.to_hex(cmap(a)) for a in np.linspace(0, 1, LEN_YEARS)]
    dashes = ['solid', 'dash'] * (LEN_YEARS // 2 + 1)
    return colours, dashes


def _clean(values):
    """Convert to a JSON-friendly list (NaN -> None, numpy -> python)."""
    return [None if (v is None or (isinstance(v, float) and not np.isfinite(v))) else float(v) for v in values]


def _series_to_season(series, season_start, current_season_start):
    """
    Slice a date-indexed series to the season starting `season_start` and shift it onto the current season's
    calendar so all seasons line up on a shared month axis. Returns (x, actual_dates, y).
    """
    lo, hi = datetime(season_start, SWITCH_MONTH, 1), datetime(season_start + 1, SWITCH_MONTH, 1)
    s = series[(series.index > lo) & (series.index <= hi)].sort_index()
    offset = (s.index - lo)
    x = [(datetime(current_season_start, SWITCH_MONTH, 1) + d).strftime('%Y-%m-%d') for d in offset]
    return x, [d.strftime('%Y-%m-%d') for d in s.index], _clean(s.values)


######################
## Data preparation ##
######################

def load_historic_data():
    """Load historic influenza and RSV hospitalisations, keyed by state fips (int, e.g. 24 for MD)."""
    flu = pd.read_csv(os.path.join(abs_dir, HISTORIC_FLU))
    flu['date'] = pd.to_datetime(flu['date'], format='%m/%d/%y')
    flu['state'] = flu['location'].astype(int) // 1000

    rsv_net = pd.read_csv(os.path.join(abs_dir, HISTORIC_RSV_NET), dtype={'location': str})
    rsv_net = rsv_net[(rsv_net['target'] == 'inc hosp') & (rsv_net['age_group'] == '0-130')].dropna(subset=['value'])
    rsv_net['date'] = pd.to_datetime(rsv_net['date'], format='%m/%d/%y')

    rsv_nhsn = pd.read_csv(os.path.join(abs_dir, HISTORIC_RSV_NHSN))
    rsv_nhsn['date'] = pd.to_datetime(rsv_nhsn['date'], format='%m/%d/%y')
    rsv_nhsn['state'] = rsv_nhsn['location'].astype(int)

    return flu, rsv_net, rsv_nhsn


def _historic_series(disease, loc_fips, interim, flu, rsv_net, rsv_nhsn):
    """Historic weekly series (date-indexed) for one location. `loc_fips` is None for the US total."""
    if disease == 'flu':
        df = flu if loc_fips is None else flu[flu['state'] == loc_fips]
        return df.groupby('date')['H_inc'].sum()
    if disease == 'covid':
        return interim.groupby('date')['covid_incidence'].sum(min_count=1)
    # RSV: RSV-NET (older seasons) + NHSN (recent seasons), as in the static figure
    net = rsv_net[rsv_net['location'] == ('US' if loc_fips is None else str(loc_fips))]
    net = net.groupby('date')['value'].sum()
    nhsn = rsv_nhsn if loc_fips is None else rsv_nhsn[rsv_nhsn['state'] == loc_fips]
    nhsn = nhsn.groupby('date')['value'].sum()
    return pd.concat([x for x in (net, nhsn) if len(x)] or [nhsn]).sort_index()


def _last60(df, col, today):
    sel = df[(df['date'] > today - timedelta(days=60)) & (df['date'] <= today)]
    return sel.groupby('date')[col].sum(min_count=1).sort_index()


def _season_to_date(df, col, season_start, today):
    """Cumulative admissions since the start of the season (missing weeks count as 0)."""
    sel = df[(df['date'] > season_start) & (df['date'] <= today)]
    return sel.groupby('date')[col].sum(min_count=1).sort_index().fillna(0).cumsum()


def build_location_payload(interim, lag1, lag2, loc_fips, today, historic):
    """
    Build everything needed to draw the 3x3 figure for one location.
    `interim`, `lag1`, `lag2` must already be filtered to that location.
    """
    flu, rsv_net, rsv_nhsn = historic
    season_start, season_end = _season_bounds(today)
    colours, dashes = _season_colours()

    payload = {}
    for key, _, col in DISEASES:
        # Current season
        cur = interim[(interim['date'] > season_start) & (interim['date'] <= season_end)]
        cur = cur.groupby('date')[col].sum(min_count=1).sort_index()

        # Historic seasons
        hist_series = _historic_series(key, loc_fips, interim, flu, rsv_net, rsv_nhsn)
        seasons = []
        for i, yr in enumerate(_past_years(N_YEARS[key], season_start.year)):
            x, d, y = _series_to_season(hist_series, yr, season_start.year)
            if not any(v is not None for v in y):
                continue
            seasons.append({'year': yr, 'x': x, 'date': d, 'y': y, 'colour': colours[i], 'dash': dashes[i]})

        # Last 60 days, current data and the two previous vintages
        vintages, cumulative = {}, {}
        for name, df in (('current', interim), ('lag1', lag1), ('lag2', lag2)):
            s = _last60(df, col, today)
            cumulative[name] = _season_to_date(df, col, season_start, today)
            ycum = cumulative[name].reindex(s.index)   # weeks before the season starts have no cumulative value
            vintages[name] = {'x': [d.strftime('%Y-%m-%d') for d in s.index], 'y': _clean(s.values),
                              'ycum': _clean(ycum.values)}

        # Ratio (previous vintage / current data) at the last date of each previous vintage
        cur60 = _last60(interim, col, today)
        ratios = {}
        for name, df in (('lag1', lag1), ('lag2', lag2)):
            s = _last60(df, col, today).dropna()
            if len(s) and s.index[-1] in cur60.index and cur60[s.index[-1]] not in (0, None) and pd.notna(cur60[s.index[-1]]):
                ratios[name] = {'x': s.index[-1].strftime('%Y-%m-%d'), 'y': float(s.iloc[-1]),
                                'pct': float(s.iloc[-1] / cur60[s.index[-1]] * 100)}

        # Same ratio on the season-to-date (cumulative) values
        ratios_cum = {}
        for name in ('lag1', 'lag2'):
            s = cumulative[name].reindex(pd.DatetimeIndex(vintages[name]['x'])).dropna()
            cur_cum = cumulative['current']
            if len(s) and s.index[-1] in cur_cum.index and cur_cum[s.index[-1]] > 0:
                ratios_cum[name] = {'x': s.index[-1].strftime('%Y-%m-%d'), 'y': float(s.iloc[-1]),
                                    'pct': float(s.iloc[-1] / cur_cum[s.index[-1]] * 100)}

        payload[key] = {
            'current': {'x': [d.strftime('%Y-%m-%d') for d in cur.index], 'y': _clean(cur.values)},
            'seasons': seasons,
            'recent': vintages,
            'ratios': ratios,
            'ratios_cum': ratios_cum,
        }
    return payload


def build_all_payloads(interim_HRD_data, lag1_HRD_data, lag2_HRD_data, today=None):
    """Payload for the US total and for every state/territory present in the HRD data."""
    today = today or datetime.today()
    historic = load_historic_data()

    fips = pd.read_csv(os.path.join(abs_dir, 'data/raw/fips/fips_names_mappings.csv'), dtype={'fips_state': str})
    names = fips.drop_duplicates('abbreviation_state').set_index('abbreviation_state')['name_state'].str.title()
    names = names.replace({'District Of Columbia': 'District of Columbia'})

    locations = [{'id': 'US', 'name': 'United States (total)'}]
    payloads = {'US': build_location_payload(interim_HRD_data, lag1_HRD_data, lag2_HRD_data, None, today, historic)}

    states = interim_HRD_data[['abbreviation_state', 'fips_state']].drop_duplicates()
    states = states.assign(name=states['abbreviation_state'].map(names)).sort_values('name')
    for abbr, fips_state, name in states.itertuples(index=False):
        loc_fips = int(fips_state) // 1000
        sel = lambda df: df[df['abbreviation_state'] == abbr]
        payloads[abbr] = build_location_payload(sel(interim_HRD_data), sel(lag1_HRD_data), sel(lag2_HRD_data),
                                                loc_fips, today, historic)
        locations.append({'id': abbr, 'name': f'{name} ({abbr})'})
    return locations, payloads


##########
## HTML ##
##########

def _base_layout(today):
    """3x3 subplot layout identical in structure to the static figure."""
    season_start, season_end = _season_bounds(today)
    fig = make_subplots(rows=3, cols=3, subplot_titles=[d[1] for d in DISEASES],
                        vertical_spacing=0.09, horizontal_spacing=0.06)
    layout = fig.layout.to_plotly_json()
    season_range = [season_start.strftime('%Y-%m-%d'), season_end.strftime('%Y-%m-%d')]
    grid = '#e6e6e6'
    for i in range(1, 10):
        sfx = '' if i == 1 else str(i)
        row = (i - 1) // 3
        xa, ya = layout[f'xaxis{sfx}'], layout[f'yaxis{sfx}']
        xa.update(type='date', gridcolor=grid, linecolor='#999', ticks='outside', showline=True)
        ya.update(gridcolor=grid, linecolor='#999', ticks='outside', showline=True, rangemode='tozero')
        if row < 2:
            xa.update(range=season_range, dtick='M2', tickformat='%b')
        else:
            # every 2 weeks on Sundays, anchored to 2000-01-02 (same dates as the static figure)
            xa.update(tickformat='%b %d', dtick=14 * 86400000, tick0='2000-01-02')
        if row == 1:
            ya.update(type='log', rangemode='normal', dtick=1, tickformat=',d')
    layout['yaxis']['title'] = {'text': 'Hospital admissions'}
    layout['yaxis4']['title'] = {'text': 'Log10 hospital admissions'}
    layout['yaxis7']['title'] = {'text': 'Hospital admissions'}
    layout.update(
        template='plotly_white', height=1000, margin={'l': 70, 'r': 30, 't': 40, 'b': 40},
        hovermode='closest', font={'family': 'Helvetica, Arial, sans-serif', 'size': 12},
        legend={'orientation': 'v', 'x': 1.01, 'y': 1, 'groupclick': 'togglegroup', 'font': {'size': 11}},
        # Separate legend for the bottom row, aligned with the top of that row
        legend2={'orientation': 'v', 'x': 1.01, 'y': layout['yaxis7']['domain'][1], 'yanchor': 'top',
                 'title': {'text': 'Updates'}, 'font': {'size': 11}},
        shapes=[{'type': 'line', 'xref': f'x{i}', 'yref': f'y{i} domain', 'x0': today.strftime('%Y-%m-%d'),
                 'x1': today.strftime('%Y-%m-%d'), 'y0': 0, 'y1': 1,
                 'line': {'color': 'orange', 'dash': 'dash', 'width': 1.5}} for i in (7, 8, 9)],
    )
    return layout


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NHSN Hospital Respiratory Dataset &ndash; ending __ENDDATE__</title>
__PLOTLYJS__
<style>
  body { font-family: Helvetica, Arial, sans-serif; margin: 0; padding: 16px 24px; color: #222; background: #fff; }
  header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 12px 28px; margin-bottom: 4px; }
  h1 { font-size: 20px; margin: 0; font-weight: 600; }
  .controls { display: flex; align-items: center; gap: 8px; }
  select { font-size: 15px; padding: 4px 8px; min-width: 240px; }
  button { font-size: 14px; padding: 4px 10px; cursor: pointer; }
  .toggle { display: inline-flex; border: 1px solid #888; border-radius: 6px; overflow: hidden; }
  .toggle button { border: 0; border-radius: 0; background: #fff; color: #222; }
  .toggle button + button { border-left: 1px solid #888; }
  .toggle button[aria-pressed="true"] { background: #222; color: #fff; }
  .sub { font-size: 12px; color: #555; margin: 4px 0 0 0; }
  #chart { width: 100%; max-width: 1400px; }
</style>
</head>
<body>
<header>
  <h1>NHSN Hospital Respiratory Dataset &mdash; <span id="locname"></span></h1>
  <div class="controls">
    <button id="prev" title="Previous location (&larr;)">&larr;</button>
    <label for="loc" style="font-size:14px">Location</label>
    <select id="loc"></select>
    <button id="next" title="Next location (&rarr;)">&rarr;</button>
  </div>
  <div class="controls" role="group" aria-label="Measure">
    <span style="font-size:14px">Show</span>
    <div class="toggle">
      <button id="mode-incident" data-mode="incident" title="Weekly admissions (I)">Weekly incident</button>
      <button id="mode-cumulative" data-mode="cumulative" title="Season-to-date admissions since Aug 1 (C)">Cumulative</button>
    </div>
  </div>
</header>
<p class="sub">Data through week ending __ENDDATE__ (collected __COLLECTED__). Black = current season (Aug&ndash;Jul);
coloured lines = previous seasons (start year), 2020 and 2021 influenza and RSV excluded. Bottom row: last 60 days in the
current data vs. the data as published 1 and 2 weeks ago; labels give the earlier value as a % of the current value.
Cumulative = season-to-date admissions since Aug 1 (weeks with missing data count as 0).
Historic RSV seasons before 2024 are RSV-NET (only available for the US and the RSV-NET catchment states).
Click legend entries to hide/show seasons; drag to zoom, double-click to reset.</p>
<div id="chart"></div>
<script>
const LOCATIONS = __LOCATIONS__;
const DATA = __DATA__;
const BASE_LAYOUT = __LAYOUT__;
const DISEASES = ['flu', 'covid', 'rsv'];
const VINTAGES = [['lag2', 'Data 2 weeks prior', 'lightgray', 3], ['lag1', 'Data 1 week prior', 'gray', 2], ['current', 'Current data', 'black', 1]];

let MODE = 'incident', UNIT = 'admissions';
function ax(i) { return i === 1 ? '' : String(i); }
// Running total; leading missing weeks stay empty, later missing weeks count as 0
function cumsum(arr) { let t = null; return arr.map(v => { if (v !== null) t = (t || 0) + v; return t; }); }
function measure(y) { return MODE === 'cumulative' ? cumsum(y) : y; }

function buildTraces(loc) {
  const d = DATA[loc], traces = [], annotations = [];
  const shownSeason = new Set();
  DISEASES.forEach((dis, c) => {
    const p = d[dis];
    [0, 1].forEach(row => {          // row 0: linear, row 1: log
      const i = row * 3 + c + 1;
      p.seasons.forEach(s => {
        const ys = measure(s.y);
        const y = row === 1 ? ys.map(v => (v !== null && v > 0) ? v : null) : ys;
        const key = String(s.year);
        traces.push({x: s.x, y: y, customdata: s.date, type: 'scatter', mode: 'lines', name: key,
          legendgroup: key, legendgrouptitle: shownSeason.size === 0 ? {text: 'Start year'} : undefined,
          showlegend: !shownSeason.has(key), opacity: 0.6, connectgaps: true,
          line: {color: s.colour, dash: s.dash, width: 1.5}, xaxis: 'x' + ax(i), yaxis: 'y' + ax(i),
          hovertemplate: '%{customdata|%b %d, %Y}<br>%{y:,.0f} ' + UNIT + '<extra>' + key + '/' + String(s.year + 1).slice(2) + '</extra>'});
        shownSeason.add(key);
      });
      const yc = measure(p.current.y);
      const y = row === 1 ? yc.map(v => (v !== null && v > 0) ? v : null) : yc;
      traces.push({x: p.current.x, y: y, type: 'scatter', mode: 'lines+markers', name: 'Current season',
        legendgroup: 'current', showlegend: c === 0 && row === 0, line: {color: 'black', width: 1.5},
        marker: {size: 6, color: 'black'}, xaxis: 'x' + ax(i), yaxis: 'y' + ax(i),
        hovertemplate: 'Week ending %{x|%b %d, %Y}<br>%{y:,.0f} ' + UNIT + '<extra>current</extra>'});
    });
    // Row 2: last 60 days with previous data vintages
    const i = 6 + c + 1;
    VINTAGES.forEach(([k, label, colour, rank]) => {
      const v = p.recent[k];
      traces.push({x: v.x, y: MODE === 'cumulative' ? v.ycum : v.y, type: 'scatter', mode: 'lines+markers', name: label,
        legend: 'legend2', legendgroup: 'vintage-' + k, legendrank: rank,
        showlegend: c === 0, line: {color: colour, width: 1.5}, marker: {size: 6, color: colour},
        xaxis: 'x' + ax(i), yaxis: 'y' + ax(i),
        hovertemplate: 'Week ending %{x|%b %d, %Y}<br>%{y:,.0f} ' + UNIT + '<extra>' + label + '</extra>'});
    });
    ['lag2', 'lag1'].forEach(k => {
      const r = (MODE === 'cumulative' ? p.ratios_cum : p.ratios)[k];
      if (!r) return;
      annotations.push({x: r.x, y: r.y, xref: 'x' + ax(i), yref: 'y' + ax(i), text: r.pct.toFixed(1) + '%',
        showarrow: false, xanchor: 'left', xshift: 6, font: {size: 10, color: '#444'}});
    });
  });
  return {traces, annotations};
}

const sel = document.getElementById('loc');
LOCATIONS.forEach(l => { const o = document.createElement('option'); o.value = l.id; o.textContent = l.name; sel.appendChild(o); });

function parseHash() {
  const [loc, mode] = decodeURIComponent(location.hash.slice(1)).split('/');
  return {loc: (loc || 'US').toUpperCase(), mode: mode === 'cumulative' ? 'cumulative' : 'incident'};
}
function setMode(mode) { MODE = mode; draw(sel.value); }

function draw(loc) {
  if (!DATA[loc]) loc = 'US';
  sel.value = loc;
  UNIT = MODE === 'cumulative' ? 'admissions since Aug 1' : 'admissions';
  document.querySelectorAll('.toggle button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === MODE)));
  document.getElementById('locname').textContent = LOCATIONS.find(l => l.id === loc).name;
  const {traces, annotations} = buildTraces(loc);
  const layout = JSON.parse(JSON.stringify(BASE_LAYOUT));
  layout.annotations = (layout.annotations || []).concat(annotations);
  if (MODE === 'cumulative') {
    layout.yaxis.title.text = 'Cumulative hospital admissions';
    layout.yaxis4.title.text = 'Log10 cumulative hospital admissions';
    layout.yaxis7.title.text = 'Cumulative hospital admissions';
  }
  layout.uirevision = loc + '/' + MODE;
  Plotly.react('chart', traces, layout, {responsive: true, displaylogo: false,
    toImageButtonOptions: {filename: 'NHSN_HRD___ENDDATE___' + loc + (MODE === 'cumulative' ? '_cumulative' : ''), scale: 2}});
  const hash = '#' + loc + (MODE === 'cumulative' ? '/cumulative' : '');
  if (location.hash !== hash) history.replaceState(null, '', hash);
}
function step(n) { const idx = LOCATIONS.findIndex(l => l.id === sel.value); draw(LOCATIONS[(idx + n + LOCATIONS.length) % LOCATIONS.length].id); }
sel.addEventListener('change', () => draw(sel.value));
document.getElementById('prev').addEventListener('click', () => step(-1));
document.getElementById('next').addEventListener('click', () => step(1));
document.querySelectorAll('.toggle button').forEach(b => b.addEventListener('click', () => setMode(b.dataset.mode)));
document.addEventListener('keydown', e => {
  if (e.target === sel) return;
  if (e.key === 'ArrowLeft') step(-1);
  if (e.key === 'ArrowRight') step(1);
  if (e.key === 'i' || e.key === 'I') setMode('incident');
  if (e.key === 'c' || e.key === 'C') setMode('cumulative');
});
function fromHash() { const h = parseHash(); MODE = h.mode; draw(h.loc); }
window.addEventListener('hashchange', fromHash);
fromHash();
</script>
</body>
</html>
"""


def build_interactive_html(interim_HRD_data, lag1_HRD_data, lag2_HRD_data, output_path,
                           today=None, collected=None, inline_plotlyjs=False):
    """
    Build the interactive state-toggle HTML and write it to `output_path`.

    input
    -----
    interim_HRD_data: pd.DataFrame
        Current HRD data, as returned by `format_raw_HRD_data()`.
    lag1_HRD_data, lag2_HRD_data: pd.DataFrame
        The HRD data as collected 1 and 2 weeks ago, formatted with `format_raw_HRD_data()`.
    output_path: str
        Where to save the HTML file.
    inline_plotlyjs: bool
        Embed plotly.js in the file (works offline, ~4.5 MB larger) instead of loading it from the plotly CDN.
    """
    today = today or datetime.today()
    collected = collected or today.strftime('%Y-%m-%d')
    enddate = pd.to_datetime(interim_HRD_data['date']).max().strftime('%Y-%m-%d')

    locations, payloads = build_all_payloads(interim_HRD_data, lag1_HRD_data, lag2_HRD_data, today)

    if inline_plotlyjs:
        plotlyjs = '<script type="text/javascript">' + plotly.offline.get_plotlyjs() + '</script>'
    else:
        plotlyjs = f'<script src="https://cdn.plot.ly/plotly-{plotly.offline.get_plotlyjs_version()}.min.js" charset="utf-8"></script>'

    html = (_PAGE
            .replace('__PLOTLYJS__', plotlyjs)
            .replace('__LOCATIONS__', json.dumps(locations))
            .replace('__DATA__', json.dumps(payloads, separators=(',', ':')))
            .replace('__LAYOUT__', json.dumps(_base_layout(today), default=str))
            .replace('__ENDDATE__', enddate)
            .replace('__COLLECTED__', collected))

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)
    return output_path


###########################################
## Stand-alone use: rebuild from archive ##
###########################################

if __name__ == '__main__':
    sys.path.insert(0, abs_dir)
    from HRD_data_workflow import format_raw_HRD_data  # safe: the workflow is guarded by __main__

    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    folders = sorted(glob.glob(os.path.join(abs_dir, 'data/raw/HRD_archive/*/')))
    read = lambda folder: format_raw_HRD_data(pd.read_parquet(glob.glob(os.path.join(folder, '*.parquet.gzip'))[0]))
    current, lag1, lag2 = read(folders[-1]), read(folders[-2]), read(folders[-3])
    collected = '-'.join(os.path.basename(folders[-1].rstrip('/')).split('gathered-')[1].split('-')[:3])
    out = args[0] if args else os.path.join(folders[-1], os.path.basename(folders[-1].rstrip('/')).replace('ending', 'HRD_ending') + '.html')
    build_interactive_html(current, lag1, lag2, out, today=datetime.strptime(collected, '%Y-%m-%d'),
                           collected=collected, inline_plotlyjs='--inline' in sys.argv)
    print('Saved', out)
