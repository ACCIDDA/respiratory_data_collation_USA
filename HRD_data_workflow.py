"""
This script contains the calibration of an influenza model to the 2017-2018 surveillance data
"""

__author__      = "Tijs Alleman, Clif McKee"

##################
## Dependencies ##
##################

import os, io
import glob
import math
import numpy as np
import pandas as pd
from typing import Tuple
from slack_sdk import WebClient
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.ticker import FixedLocator
from matplotlib.lines import Line2D
from datetime import datetime, timedelta
from slack_sdk.errors import SlackApiError

# Define relevant global  variables
abs_dir = os.path.dirname(__file__)
collection_datetime_str = datetime.today().strftime('%Y-%m-%d-%H-%M-%S')

####################
## Main Functions ##
####################

def get_raw_HRD_data():
    """
    Downloads the Hospital Respiratory Data (HRD) from the National Healthcare Safety Network (NHSN) & saves a copy in a timestamped folder

    output
    ------

    raw_HRD_data: pd.DataFrame
        An unaltered "raw" copy of the HRD dataset, retaining only relevant columns
        Retained columns: 'Week Ending Data', 'Geographic aggregation', 'Total COVID-19 Admissions', 'Total Influenza Admissions' and 'Total RSV Admissions'
        
    notes
    -----

    Data source: https://healthdata.gov/dataset/Weekly-Hospital-Respiratory-Data-HRD-Metrics-by-Ju/n3kj-exp9/about_data > Access this data > TEXT/CSV
    """

    # Input
    raw_data_path = 'data/raw/HRD_archive/'
    url = 'https://data.cdc.gov/api/views/ua7e-t2fy/rows.csv?accessType=DOWNLOAD'
    
    # Get raw data
    data = pd.read_csv(url, index_col=0, parse_dates=True).reset_index()
    # Determine date of last available datapoint
    enddate = data['Week Ending Date'].unique().max().strftime('%Y-%m-%d')

    # Save a copy in the data/raw/collection/collected_<collection_time> folder
    ## Make folder
    desired_path = os.path.join(abs_dir, raw_data_path,f'ending-{enddate}_gathered-{collection_datetime_str}')
    if not os.path.exists(desired_path):
        os.makedirs(desired_path)
    ## Dump a copy of the raw data
    data.to_parquet(os.path.join(desired_path,f'HRD_ending-{enddate}_gathered-{collection_datetime_str}.parquet.gzip'), compression='gzip', index=False)

    return data

def format_raw_HRD_data(raw_HRD_data):
    """
    A function converting the raw Hospital Respiratory Data (HRD) into a more enjoyable intermediate for visualisation and conversion into FlepiMoP input

    input
    -----

    raw_HRD_data: pd.DataFrame
        An unaltered "raw" copy of the HRD dataset, obtained using `get_raw_HRD_data()`.

    output
    ------

    interim_HRD_data: pd.DataFrame
        An altered "interim" copy of the HRD dataset. Retains only relevant columns, contains fips codes & region names and is sorted.
        - Retained columns: 'Week Ending Data', 'Geographic aggregation', 'Total COVID-19 Admissions', 'Total Influenza Admissions' and 'Total RSV Admissions'
        - Names changed into: 'date', 'abbreviation_state', 'covid_incidence', 'influenza_incidence', 'RSV_incidence'
    """

    # Retain only relevant columns
    data = raw_HRD_data[['Week Ending Date', 'Geographic aggregation', 'Total COVID-19 Admissions', 'Total Influenza Admissions', 'Total RSV Admissions']]

    # Get fips mappings
    fips_mappings = pd.read_csv(os.path.join(abs_dir, 'data/raw/fips/fips_names_mappings.csv'), dtype={'fips_state': str, 'fips_county': str})
    fips_mappings['fips_state'] += '000'

    # Add state FIPS code to dataframe
    state_fips_mapping = fips_mappings[["abbreviation_state", "fips_state"]].drop_duplicates()              # get abbreviation / fips
    mapping_dict = dict(zip(state_fips_mapping["abbreviation_state"], state_fips_mapping["fips_state"]))    # build map
    data["fips_state"] = data["Geographic aggregation"].map(mapping_dict)                                   # append fips codes
    data = data.rename(columns={'Geographic aggregation': 'abbreviation_state'})                            # give better names

    # Add region name
    region_fips_mapping = fips_mappings[["fips_state", "region_name"]].drop_duplicates()                    # get region name / fips
    mapping_dict = dict(zip(region_fips_mapping["fips_state"], region_fips_mapping["region_name"]))         # build map
    data["name_region"] = data["fips_state"].map(mapping_dict)                                              # append region name

    # Add CDC year and epiweek
    data[['year', 'MMWR']] = data['Week Ending Date'].apply(lambda x: pd.Series(get_epiweek(x)))

    # Retain only continental US, Alaska, Hawaii and Puerto Rico
    data = data[data['abbreviation_state'].isin(state_fips_mapping['abbreviation_state'])]

    # Give columns more "code-friendly" names
    data = data.rename(columns={'Week Ending Date': 'date', 'Total COVID-19 Admissions': 'covid_incidence',
                                'Total Influenza Admissions': 'influenza_incidence', 'Total RSV Admissions': 'RSV_incidence'})

    # Sort by date and fips code 
    data = data.sort_values(by=['date', 'fips_state'])

    # Re-arrange columns in a logical order
    interim_HRD_data = data[['date', 'year', 'MMWR', 'fips_state', 'abbreviation_state', 'name_region', 'covid_incidence', 'influenza_incidence', 'RSV_incidence']]

    return interim_HRD_data

def get_current_respiratory_season(date: datetime, switch_month: int) -> Tuple[datetime, datetime]:
    """
    Determines the start and end dates for the respiratory season visualisation based on the current date.
    """
    year = date.year
    if date < datetime(year, switch_month, 1):
        start = datetime(year - 1, switch_month, 1)  # Last year's September 1
        end = datetime(year, switch_month, 1)        # This year's September 1
    else:
        start = datetime(year, switch_month, 1)      # This year's September 1
        end = datetime(year + 1, switch_month, 1)    # Next year's September 1
    return start, end

def get_past_years(n, year, exclude=[]):
    """
    Returns a list of n past years from (year-1), skipping excluded years.
    """
    past_years = []
    current_year = year - 1  # Start from the previous year
    while len(past_years) < n:
        if current_year not in exclude:
            past_years.append(current_year)
        current_year -= 1  # Move to the next past year
    
    return past_years

# Get list of repository updates
def list_subdirectories(base_dir):
    """
    Finds all subdirectories within base_dir.
    """
    subdirectories = []
    # Use os.walk to generate directory names in a tree
    for root, dirs, files in os.walk(base_dir):
        for dir_name in dirs:
            full_path = os.path.join(root, dir_name)
            subdirectories.append([full_path]) # Append as a list
    sort_subdir = sorted(subdirectories)
    return sort_subdir

def visualise_HRD_data(interim_HRD_data, cumulative=False):
    """
    Make a visualisation of the HRD data and save a copy along with the archived dataset

    cumulative: bool
        If True, plot season-to-date (cumulative since Aug 1) admissions instead of weekly admissions.
    """

    # All years of data
    data_years = {2014, 2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024, 2025}
    len_years = len(data_years)

    # Colormap for shading historic datasets
    cmap = plt.get_cmap('turbo')
    norm = plt.Normalize(vmin=0, vmax=1)

    # Determine start- and enddate of the visualisation & slice the current season's data
    startdate, enddate = get_current_respiratory_season(date=datetime.today(), switch_month=8)
    data = interim_HRD_data[((startdate < interim_HRD_data['date']) & (interim_HRD_data['date'] <= enddate))]

    # Update enddate
    enddate = max(data['date'])

    # Compute US-level COVID-19, Influenza and RSV timeseries
    covid = data[['date', 'covid_incidence']].groupby(by='date').sum()
    flu = data[['date', 'influenza_incidence']].groupby(by='date').sum()
    RSV = data[['date', 'RSV_incidence']].groupby(by='date').sum()
    if cumulative:
        covid, flu, RSV = covid.cumsum(), flu.cumsum(), RSV.cumsum()

    # # Pull previous season data from NHSN
    # data_archive = interim_HRD_data[(('2022-09-01' < interim_HRD_data['date']) & (interim_HRD_data['date'] <= '2026-08-31'))]
    # data_archive.to_csv("data/raw/historic_data/data_archive_22_26.csv")
    # covid_archive = data_archive[['date', 'covid_incidence']].groupby(by='date').sum()
    # covid_archive.to_csv("data/raw/historic_data/covid_archive_22_26.csv")
    # flu_archive = data_archive[['date', 'influenza_incidence']].groupby(by='date').sum()
    # flu_archive.to_csv("data/raw/historic_data/flu_archive_22_26.csv")
    # rsv_archive = data_archive[['date', 'RSV_incidence']].groupby(by='date').sum()
    # rsv_archive.to_csv("data/raw/historic_data/rsv_archive_22_26.csv")

    # Pull last 60 days from NHSN
    last60 = interim_HRD_data[((datetime.today()-timedelta(days=60) < interim_HRD_data['date']) & (interim_HRD_data['date'] <= datetime.today()))]
    # last60.to_csv("last60.csv")
    covid_last60 = last60[['date', 'covid_incidence']].groupby(by='date').sum()
    # covid_last60.to_csv("covid_last60.csv")
    flu_last60 = last60[['date', 'influenza_incidence']].groupby(by='date').sum()
    # flu_last60.to_csv("flu_last60.csv")
    rsv_last60 = last60[['date', 'RSV_incidence']].groupby(by='date').sum()
    # rsv_last60.to_csv("rsv_last60.csv")

    # Import last two weeks of data from archive
    # Second to last directory (including newest one generated by this script)
    # Plus third to last directory
    listdir = list_subdirectories('data/raw/HRD_archive')
    lag1_data_file = glob.glob(os.path.join(''.join(listdir[-2]), '*.parquet.gzip'))
    lag2_data_file = glob.glob(os.path.join(''.join(listdir[-3]), '*.parquet.gzip'))

    lag1_df = format_raw_HRD_data(pd.read_parquet(lag1_data_file))
    lag1_last60 = lag1_df[((datetime.today()-timedelta(days=60) < lag1_df['date']) & (lag1_df['date'] <= datetime.today()))]
    lag1_covid_last60 = lag1_last60[['date', 'covid_incidence']].groupby(by='date').sum()
    lag1_flu_last60 = lag1_last60[['date', 'influenza_incidence']].groupby(by='date').sum()
    lag1_rsv_last60 = lag1_last60[['date', 'RSV_incidence']].groupby(by='date').sum()

    lag2_df = format_raw_HRD_data(pd.read_parquet(lag2_data_file))
    lag2_last60 = lag2_df[((datetime.today()-timedelta(days=60) < lag2_df['date']) & (lag2_df['date'] <= datetime.today()))]
    lag2_covid_last60 = lag2_last60[['date', 'covid_incidence']].groupby(by='date').sum()
    lag2_flu_last60 = lag2_last60[['date', 'influenza_incidence']].groupby(by='date').sum()
    lag2_rsv_last60 = lag2_last60[['date', 'RSV_incidence']].groupby(by='date').sum()

    # Cumulative figure: replace the weekly values of the last 60 days by each data version's season-to-date total
    if cumulative:
        def season_to_date(df, col, window):
            sel = df[(startdate < df['date']) & (df['date'] <= datetime.today())]
            return sel[['date', col]].groupby(by='date').sum().cumsum().reindex(window.index).dropna()
        flu_last60, covid_last60, rsv_last60 = (season_to_date(interim_HRD_data, 'influenza_incidence', flu_last60),
                                                season_to_date(interim_HRD_data, 'covid_incidence', covid_last60),
                                                season_to_date(interim_HRD_data, 'RSV_incidence', rsv_last60))
        lag1_flu_last60, lag1_covid_last60, lag1_rsv_last60 = (season_to_date(lag1_df, 'influenza_incidence', lag1_flu_last60),
                                                               season_to_date(lag1_df, 'covid_incidence', lag1_covid_last60),
                                                               season_to_date(lag1_df, 'RSV_incidence', lag1_rsv_last60))
        lag2_flu_last60, lag2_covid_last60, lag2_rsv_last60 = (season_to_date(lag2_df, 'influenza_incidence', lag2_flu_last60),
                                                               season_to_date(lag2_df, 'covid_incidence', lag2_covid_last60),
                                                               season_to_date(lag2_df, 'RSV_incidence', lag2_rsv_last60))

    # Calculate percent adjustments from previous weeks (flu)
    lag1_flu_adj = pd.merge(flu_last60, lag1_flu_last60, on='date', how='left')
    lag1_flu_adj['flu_ratio'] = lag1_flu_adj['influenza_incidence_y'] / lag1_flu_adj['influenza_incidence_x']
    lag1_flu_adj = lag1_flu_adj.drop(['influenza_incidence_x', 'influenza_incidence_y'], axis=1).dropna()

    lag2_flu_adj = pd.merge(flu_last60, lag2_flu_last60, on='date', how='left')
    lag2_flu_adj['flu_ratio'] = lag2_flu_adj['influenza_incidence_y'] / lag2_flu_adj['influenza_incidence_x']
    lag2_flu_adj = lag2_flu_adj.drop(['influenza_incidence_x', 'influenza_incidence_y'], axis=1).dropna()

    # Calculate percent adjustments from previous weeks (covid)
    lag1_covid_adj = pd.merge(covid_last60, lag1_covid_last60, on='date', how='left')
    lag1_covid_adj['covid_ratio'] = lag1_covid_adj['covid_incidence_y'] / lag1_covid_adj['covid_incidence_x']
    lag1_covid_adj = lag1_covid_adj.drop(['covid_incidence_x', 'covid_incidence_y'], axis=1).dropna()

    lag2_covid_adj = pd.merge(covid_last60, lag2_covid_last60, on='date', how='left')
    lag2_covid_adj['covid_ratio'] = lag2_covid_adj['covid_incidence_y'] / lag2_covid_adj['covid_incidence_x']
    lag2_covid_adj = lag2_covid_adj.drop(['covid_incidence_x', 'covid_incidence_y'], axis=1).dropna()

    # Calculate percent adjustments from previous weeks (rsv)
    lag1_rsv_adj = pd.merge(rsv_last60, lag1_rsv_last60, on='date', how='left')
    lag1_rsv_adj['rsv_ratio'] = lag1_rsv_adj['RSV_incidence_y'] / lag1_rsv_adj['RSV_incidence_x']
    lag1_rsv_adj = lag1_rsv_adj.drop(['RSV_incidence_x', 'RSV_incidence_y'], axis=1).dropna()

    lag2_rsv_adj = pd.merge(rsv_last60, lag2_rsv_last60, on='date', how='left')
    lag2_rsv_adj['rsv_ratio'] = lag2_rsv_adj['RSV_incidence_y'] / lag2_rsv_adj['RSV_incidence_x']
    lag2_rsv_adj = lag2_rsv_adj.drop(['RSV_incidence_x', 'RSV_incidence_y'], axis=1).dropna()

    # Custom legends for plots of lagged data
    custom_lines = [Line2D([0], [0], marker='o', color='black', lw=2),
                Line2D([0], [0], marker='o', color='gray', lw=2),
                Line2D([0], [0], marker='o', color='lightgray', lw=2)]

    # Get the historic dataset for influenza
    historic_flu = pd.read_csv('data/raw/historic_data/2026-09-07_updated_historic_flu.csv', parse_dates=True)
    historic_flu['date'] = pd.to_datetime(historic_flu['date'])
    historic_flu = historic_flu.groupby(['season_start', 'date'])['H_inc'].sum().reset_index()
    # historic_flu.to_csv("historic_flu.csv")

    # Get the historic dataset for RSV
    historic_RSV1 = pd.read_csv('data/raw/historic_data/2025-09-15_updated_historic_rsv_RSV-NET.csv', parse_dates=True)
    historic_RSV1['date'] = pd.to_datetime(historic_RSV1['date'])
    historic_RSV1 = historic_RSV1[((historic_RSV1['location'] == 'US') & (historic_RSV1['target'] == 'inc hosp') & (historic_RSV1['age_group'] == '0-130'))][['date', 'value']].dropna().set_index('date').sort_index()

    historic_RSV2 = pd.DataFrame(pd.read_csv('data/raw/historic_data/2026-09-07_updated_historic_rsv_NHSN.csv', parse_dates=True))
    historic_RSV2['date'] = pd.to_datetime(historic_RSV2['date'])
    historic_RSV2 = historic_RSV2.groupby(['date'])['value'].sum().reset_index().set_index('date').sort_index()
    
    historic_RSV = pd.concat([historic_RSV1, historic_RSV2]).sort_index()
    # historic_RSV.to_csv("historic_rsv.csv")

    # Needed to generate plot
    # x-axis = days since Aug 1 of the season's start year; put each label on the 1st of its month
    season_origin = datetime(startdate.year, 8, 1)
    tick_dates = [datetime(startdate.year, m, 1) for m in (9, 11)] + [datetime(startdate.year + 1, m, 1) for m in (1, 3, 5, 7)]
    months = [d.strftime('%b') for d in tick_dates]
    month_ticks = [(d - season_origin).days for d in tick_dates]

    # Visualise
    fig,ax=plt.subplots(nrows=3, ncols=3, figsize=(11.7, 11.7))
    ylabel = 'Cumulative hospital admissions' if cumulative else 'Hospital admissions'
    # Legend position per row (linear, log); cumulative curves fill the upper right
    season_legend_loc = ('upper left', 'lower right') if cumulative else ('upper right', 'upper right')
    fig.suptitle('NHSN Hospital Respiratory Dataset' + (' (cumulative admissions since Aug 1)' if cumulative else ''), fontsize=14, y=0.995)
    fig.text(0.5, 0.965, '2020 and 2021 influenza and RSV hospitalizations excluded', ha='center', fontsize=9)

    # Influenza
    ## Whole-season
    ### Historic
    n_years_i = 10
    for season_start, alpha, ls in zip(get_past_years(n_years_i, startdate.year, exclude=[2020, 2021]), (np.linspace(0, 1, len_years))[:n_years_i], (['solid', 'dashed'] * math.ceil(n_years_i/2))[:n_years_i]):
        df = historic_flu[((historic_flu['season_start'] == season_start) & (datetime(season_start, 8, 1) < historic_flu['date']) & (historic_flu['date'] <= datetime(season_start+1, 8, 1)))]
        if cumulative:
            df = df.assign(H_inc=df['H_inc'].cumsum())
        df_log = df.query('H_inc > 0')
        color = cmap(norm(alpha))
        ax[0,0].plot((df['date'] - datetime(season_start, 8, 1))/timedelta(days=1), df['H_inc'], color=color, linestyle=ls, alpha=0.6, label=season_start)
        ax[1,0].plot((df_log['date'] - datetime(season_start, 8, 1))/timedelta(days=1), df_log['H_inc'], color=color, linestyle=ls, alpha=0.6, label=season_start)
    ### Current 
    ax[0,0].plot((flu.index - datetime(startdate.year, 8, 1))/timedelta(days=1), flu.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[0,0].set_ylabel(ylabel)
    ax[0,0].set_title('Influenza')
    ax[0,0].set_xticks(month_ticks)  # Set tick positions
    ax[0,0].set_xticklabels(months)  # Set month labels
    ax[0,0].legend(title='Start year', title_fontsize='small', loc=season_legend_loc[0], fontsize='x-small', frameon=False, alignment='right')
    ### Current (log10 scale)
    ax[1,0].plot((flu.index - datetime(startdate.year, 8, 1))/timedelta(days=1), flu.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[1,0].set_yscale('log', base=10)
    ax[1,0].set_ylabel('Log10 ' + ylabel.lower())
    ax[1,0].set_xticks(month_ticks)  # Set tick positions
    ax[1,0].set_xticklabels(months)  # Set month labels
    ax[1,0].legend(title='Start year', title_fontsize='small', loc=season_legend_loc[1], fontsize='x-small', frameon=False, alignment='right')
    ## Close-up (with lagged updates)
    ax[2,0].plot(lag2_flu_last60, color='lightgray', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,0].plot(lag1_flu_last60, color='gray', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,0].plot(flu_last60, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,0].axvline(x=datetime.today(), color='orange', linestyle='dashed')
    ax[2,0].annotate(f'{lag2_flu_adj['flu_ratio'].iloc[-1]*100:.1f}%',
            xy=(lag2_flu_last60.index[-1], lag2_flu_last60.iloc[-1]),
            xytext=(lag2_flu_last60.index[-1] + timedelta(days=2), lag2_flu_last60.iloc[-1]),
            fontsize=6)
    ax[2,0].annotate(f'{lag1_flu_adj['flu_ratio'].iloc[-1]*100:.1f}%',
            xy=(lag1_flu_last60.index[-1], lag1_flu_last60.iloc[-1]),
            xytext=(lag1_flu_last60.index[-1] + timedelta(days=2), lag1_flu_last60.iloc[-1]),
            fontsize=6)
    ax[2,0].set_ylabel(ylabel)
    ax[2,0].xaxis.set_major_locator(two_week_locator())
    ax[2,0].xaxis.set_major_formatter(mdates.DateFormatter('%b %d'))
    ax[2,0].legend(custom_lines, ['Current data', 'Data 1 week prior', 'Data 2 weeks prior'],
                title='Updates', title_fontsize='small', loc='upper left', fontsize='x-small', frameon=False, alignment='left')

    # COVID-19
    ## Whole-season
    ### Historic
    historic_covid = interim_HRD_data[['date', 'covid_incidence']].groupby(by='date').sum()
    # historic_covid.to_csv("historic_covid.csv")
    n_years_c = 3
    for season_start, alpha, ls in zip(get_past_years(n_years_c, startdate.year, exclude=[2020, 2021]), (np.linspace(0, 1, len_years))[:n_years_c], (['solid', 'dashed'] * math.ceil(n_years_c/2))[:n_years_c]):
        df = historic_covid.loc[slice(datetime(season_start, 8, 1), datetime(season_start+1, 8, 1))]
        if cumulative:
            df = df.cumsum()
        df.index = (df.index - datetime(season_start, 8, 1))/timedelta(days=1)
        df_log = df.query('covid_incidence > 0')
        color = cmap(norm(alpha))
        ax[0,1].plot(df, color=color, linestyle=ls, alpha=0.6, label=season_start)
        ax[1,1].plot(df_log, color=color, linestyle=ls, alpha=0.6, label=season_start)
    ### Current 
    ax[0,1].plot((covid.index - datetime(startdate.year, 8, 1))/timedelta(days=1), covid.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[0,1].set_title('COVID-19')
    ax[0,1].set_xticks(month_ticks)  # Set tick positions
    ax[0,1].set_xticklabels(months)  # Set month labels
    ax[0,1].legend(title='Start year', title_fontsize='small', loc=season_legend_loc[0], fontsize='x-small', frameon=False, alignment='right')
    ### Current (log10 scale)
    ax[1,1].plot((covid.index - datetime(startdate.year, 8, 1))/timedelta(days=1), covid.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[1,1].set_yscale('log', base=10)
    ax[1,1].set_xticks(month_ticks)  # Set tick positions
    ax[1,1].set_xticklabels(months)  # Set month labels
    ax[1,1].legend(title='Start year', title_fontsize='small', loc=season_legend_loc[1], fontsize='x-small', frameon=False, alignment='right')
    ## Close-up (with lagged updates)
    ax[2,1].plot(lag2_covid_last60, color='lightgray', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,1].plot(lag1_covid_last60, color='gray', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,1].plot(covid_last60, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,1].axvline(x=datetime.today(), color='orange', linestyle='dashed')
    ax[2,1].annotate(f'{lag2_covid_adj['covid_ratio'].iloc[-1]*100:.1f}%',
            xy=(lag2_covid_last60.index[-1], lag2_covid_last60.iloc[-1]),
            xytext=(lag2_covid_last60.index[-1] + timedelta(days=2), lag2_covid_last60.iloc[-1]),
            fontsize=6)
    ax[2,1].annotate(f'{lag1_covid_adj['covid_ratio'].iloc[-1]*100:.1f}%',
            xy=(lag1_covid_last60.index[-1], lag1_covid_last60.iloc[-1]),
            xytext=(lag1_covid_last60.index[-1] + timedelta(days=2), lag1_covid_last60.iloc[-1]),
            fontsize=6)
    ax[2,1].xaxis.set_major_locator(two_week_locator())
    ax[2,1].xaxis.set_major_formatter(mdates.DateFormatter('%b %d'))
    ax[2,1].legend(custom_lines, ['Current data', 'Data 1 week prior', 'Data 2 weeks prior'],
                title='Updates', title_fontsize='small', loc='upper left', fontsize='x-small', frameon=False, alignment='left')

    # RSV
    ## Whole-season
    ### Historic
    n_years_r = 5
    for season_start, alpha, ls in zip(get_past_years(n_years_r, startdate.year, exclude=[2020, 2021]), (np.linspace(0, 1, len_years))[:n_years_r], (['solid', 'dashed'] * math.ceil(n_years_r/2))[:n_years_r]):
        df = historic_RSV.loc[slice(datetime(season_start, 8, 1), datetime(season_start+1, 8, 1))]
        if cumulative:
            df = df.cumsum()
        df.index = (df.index - datetime(season_start, 8, 1))/timedelta(days=1)
        df_log = df.query('value > 0')
        color = cmap(norm(alpha))
        ax[0,2].plot(df, color=color, linestyle=ls, alpha=0.6, label=season_start)
        ax[1,2].plot(df_log, color=color, linestyle=ls, alpha=0.6, label=season_start)
    ### Current 
    ax[0,2].plot((RSV.index - datetime(startdate.year, 8, 1))/timedelta(days=1), RSV.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[0,2].set_title('RSV')
    ax[0,2].set_xticks(month_ticks)  # Set tick positions
    ax[0,2].set_xticklabels(months)  # Set month labels
    ax[0,2].legend(title='Start year', title_fontsize='small', loc=season_legend_loc[0], fontsize='x-small', frameon=False, alignment='right')
    ### Current (log10 scale)
    ax[1,2].plot((RSV.index - datetime(startdate.year, 8, 1))/timedelta(days=1), RSV.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[1,2].set_yscale('log', base=10)
    ax[1,2].set_xticks(month_ticks)  # Set tick positions
    ax[1,2].set_xticklabels(months)  # Set month labels
    ax[1,2].legend(title='Start year', title_fontsize='small', loc=season_legend_loc[1], fontsize='x-small', frameon=False, alignment='right')
    ## Close-up (with lagged updates)
    ax[2,2].plot(lag2_rsv_last60, color='lightgray', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,2].plot(lag1_rsv_last60, color='gray', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,2].plot(rsv_last60, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,2].axvline(x=datetime.today(), color='orange', linestyle='dashed')
    ax[2,2].annotate(f'{lag2_rsv_adj['rsv_ratio'].iloc[-1]*100:.1f}%',
            xy=(lag2_rsv_last60.index[-1], lag2_rsv_last60.iloc[-1]),
            xytext=(lag2_rsv_last60.index[-1] + timedelta(days=2), lag2_rsv_last60.iloc[-1]),
            fontsize=6)
    ax[2,2].annotate(f'{lag1_rsv_adj['rsv_ratio'].iloc[-1]*100:.1f}%',
            xy=(lag1_rsv_last60.index[-1], lag1_rsv_last60.iloc[-1]),
            xytext=(lag1_rsv_last60.index[-1] + timedelta(days=2), lag1_rsv_last60.iloc[-1]),
            fontsize=6)
    ax[2,2].xaxis.set_major_locator(two_week_locator())
    ax[2,2].xaxis.set_major_formatter(mdates.DateFormatter('%b %d'))
    ax[2,2].legend(custom_lines, ['Current data', 'Data 1 week prior', 'Data 2 weeks prior'],
                title='Updates', title_fontsize='small', loc='upper left', fontsize='x-small', frameon=False, alignment='left')

    plt.tight_layout()
    plt.savefig(f'data/raw/HRD_archive/ending-{enddate.strftime('%Y-%m-%d')}_gathered-{collection_datetime_str}/HRD_ending-{enddate.strftime('%Y-%m-%d')}_gathered-{collection_datetime_str}{'_cumulative' if cumulative else ''}.pdf')
    plt.close()

    return fig

def make_interactive_HRD_html(interim_HRD_data):
    """
    Save an interactive HTML version of the visualisation (with a dropdown to toggle between the US and each state)
    next to the archived dataset. Returns the path to the HTML file, or None if it could not be made.
    """
    from HRD_interactive_html import build_interactive_html

    try:
        # Same data vintages as the close-up panels: current run (last folder) and the two before it
        listdir = list_subdirectories('data/raw/HRD_archive')
        lag1_df = format_raw_HRD_data(pd.read_parquet(glob.glob(os.path.join(''.join(listdir[-2]), '*.parquet.gzip'))))
        lag2_df = format_raw_HRD_data(pd.read_parquet(glob.glob(os.path.join(''.join(listdir[-3]), '*.parquet.gzip'))))

        enddate = interim_HRD_data['date'].max().strftime('%Y-%m-%d')
        folder = f'data/raw/HRD_archive/ending-{enddate}_gathered-{collection_datetime_str}'
        html_path = os.path.join(abs_dir, folder, f'HRD_ending-{enddate}_gathered-{collection_datetime_str}.html')
        return build_interactive_html(interim_HRD_data, lag1_df, lag2_df, html_path,
                                      collected=datetime.today().strftime('%Y-%m-%d'))
    except Exception as e:
        # Never let the interactive figure break the weekly data collection / static post
        print(f"Could not build interactive HTML: {e}")
        return None

def respibot_post(fig, interim_HRD_data, html_path=None, fig_cumulative=None):
    """"
    Post the visualisation in the JHU #flepimop-production Slack channel
    """

    # Slack bot token: read from the RESPIBOT_TOKEN environment variable (a GitHub Actions secret), never hardcode it
    RESPIBOT_TOKEN = os.environ.get("RESPIBOT_TOKEN")
    CHANNEL_ID = "C08BGC204B1" #"flepimop-production"
    if not RESPIBOT_TOKEN:
        # "::warning::" makes the message show up on the GitHub Actions run page
        print("::warning::RESPIBOT_TOKEN is not set, skipping the Slack post")
        return

    # Derive enddate data
    enddate = interim_HRD_data.date.unique().max()

    # Save the figure to the BytesIO object (in this case, as PNG)
    image_stream = io.BytesIO()
    fig.savefig(image_stream, format="png", dpi=200)
    image_stream.seek(0)  # Go to the beginning of the stream

    # Initialize Slack client
    client = WebClient(token=RESPIBOT_TOKEN)

    try:
        # Upload the image to Slack
        response = client.files_upload_v2(
            channels=CHANNEL_ID,
            file=image_stream,
            title=f'NHSN Hospital Respiratory Dataset (ends {enddate.strftime('%Y-%m-%d')})',
            initial_comment="This week's birds-eye view of the Hospital Respiratory Dataset (HRD) by NHSN for the USA."
        )
        print("File uploaded successfully:", response["file"]["permalink"])
    except SlackApiError as e:
        print(f"::warning::Slack upload of the PNG failed: {e.response['error']}")

    # Upload the cumulative (season-to-date) version of the figure
    if fig_cumulative is not None:
        image_stream = io.BytesIO()
        fig_cumulative.savefig(image_stream, format="png", dpi=200)
        image_stream.seek(0)
        try:
            response = client.files_upload_v2(
                channels=CHANNEL_ID,
                file=image_stream,
                filename=f'HRD_ending-{enddate.strftime('%Y-%m-%d')}_cumulative.png',
                title=f'NHSN Hospital Respiratory Dataset, cumulative (ends {enddate.strftime('%Y-%m-%d')})',
                initial_comment="Same view as cumulative admissions since Aug 1 (season to date)."
            )
            print("Cumulative PNG uploaded successfully:", response["file"]["permalink"])
        except SlackApiError as e:
            print(f"::warning::Slack upload of the cumulative PNG failed: {e.response['error']}")

    # Upload the interactive (state-toggle) HTML version
    if html_path is not None and os.path.exists(html_path):
        try:
            response = client.files_upload_v2(
                channels=CHANNEL_ID,
                file=html_path,
                filename=os.path.basename(html_path),
                title=f'NHSN HRD interactive, US & states (ends {enddate.strftime('%Y-%m-%d')})',
                initial_comment="Interactive version: download and open in a browser, then use the dropdown (or arrow keys) to switch between the US and individual states, and the toggle to switch between weekly and cumulative admissions."
            )
            print("HTML uploaded successfully:", response["file"]["permalink"])
        except SlackApiError as e:
            print(f"::warning::Slack upload of the HTML failed: {e.response['error']}")

######################
## Helper Functions ##
######################

def two_week_locator():
    """
    Ticks every 2 weeks on Sundays, anchored to Sunday 2000-01-02 so the dates match those of the interactive HTML
    (plotly's default anchor for 2-week ticks).
    """
    anchor = datetime(2000, 1, 2)
    first = anchor + timedelta(days=14 * ((datetime.today() - timedelta(days=200) - anchor).days // 14))
    return FixedLocator(mdates.date2num([first + timedelta(days=14 * k) for k in range(30)]))

def get_epiweek(date: datetime) -> Tuple[str, str]:
    """Convert a date string ("YYYY-MM-DD") to CDC epiweek year and week.
    """

    # Compute Thursday of the same week
    days_to_thursday = (3 - date.weekday()) % 7
    thursday = date + timedelta(days=days_to_thursday)

    # Get the epidemiological year (based on Thursday's year)
    epi_year = thursday.year

    # Compute the first Thursday of the epidemiological year
    first_thursday = datetime(epi_year, 1, 4) + timedelta(days=(3 - datetime(epi_year, 1, 4).weekday()) % 7)

    # Compute the MMWR week number (difference in weeks from the first Thursday)
    epi_week = ((thursday - first_thursday).days // 7) + 1

    return epi_year, epi_week

######################
## Trigger workflow ##
######################

if __name__ == "__main__":
    df = get_raw_HRD_data()
    df = format_raw_HRD_data(df)
    fig = visualise_HRD_data(df)
    fig_cumulative = visualise_HRD_data(df, cumulative=True)
    html_path = make_interactive_HRD_html(df)
    respibot_post(fig, df, html_path=html_path, fig_cumulative=fig_cumulative)
