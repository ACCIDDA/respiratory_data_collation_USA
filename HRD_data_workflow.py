"""
This script contains the calibration of an influenza model to the 2017-2018 surveillance data
"""

__author__      = "Tijs Alleman, Clif McKee"

##################
## Dependencies ##
##################

import os, io
import math
import numpy as np
import pandas as pd
from typing import Tuple
from slack_sdk import WebClient
import matplotlib.pyplot as plt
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

def visualise_HRD_data(interim_HRD_data):
    """
    Make a visualisation of the HRD data and save a copy along with the archived dataset
    """

    # All years of data
    data_years = {2013, 2014, 2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024}
    len_years = len(data_years)

    # Colormap for shading historic datasets
    cmap = plt.get_cmap('turbo')
    norm = plt.Normalize(vmin=0, vmax=1)

    # Determine start- and enddate of the visualisation & slice the current season's data
    startdate, enddate = get_current_respiratory_season(date=datetime.today(), switch_month=9)
    data = interim_HRD_data[((startdate < interim_HRD_data['date']) & (interim_HRD_data['date'] <= enddate))]

    # Update enddate
    enddate = max(data['date'])

    # Compute US-level COVID-19, Influenza and RSV timeseries
    covid = data[['date', 'covid_incidence']].groupby(by='date').sum()
    flu = data[['date', 'influenza_incidence']].groupby(by='date').sum()
    RSV = data[['date', 'RSV_incidence']].groupby(by='date').sum()

    # # Pull previous season data from NHSN
    # data_archive = interim_HRD_data[(('2022-09-01' < interim_HRD_data['date']) & (interim_HRD_data['date'] <= '2025-08-31'))]
    # data_archive.to_csv("data/raw/historic_data/data_archive_22_25.csv")
    # covid_archive = data_archive[['date', 'covid_incidence']].groupby(by='date').sum()
    # covid_archive.to_csv("data/raw/historic_data/covid_archive_22_25.csv")
    # flu_archive = data_archive[['date', 'influenza_incidence']].groupby(by='date').sum()
    # flu_archive.to_csv("data/raw/historic_data/flu_archive_22_25.csv")
    # rsv_archive = data_archive[['date', 'RSV_incidence']].groupby(by='date').sum()
    # rsv_archive.to_csv("data/raw/historic_data/rsv_archive_22_25.csv")

    # Pull last 60 days from NHSN
    last60 = interim_HRD_data[((datetime.today()-timedelta(days=60) < interim_HRD_data['date']) & (interim_HRD_data['date'] <= datetime.today()))]
    # last60.to_csv("last60.csv")
    covid_last60 = last60[['date', 'covid_incidence']].groupby(by='date').sum()
    # covid_last60.to_csv("covid_last60.csv")
    flu_last60 = last60[['date', 'influenza_incidence']].groupby(by='date').sum()
    # flu_last60.to_csv("flu_last60.csv")
    rsv_last60 = last60[['date', 'RSV_incidence']].groupby(by='date').sum()
    # rsv_last60.to_csv("rsv_last60.csv")

    # Get the historic dataset for influenza
    historic_flu = pd.read_csv('data/raw/historic_data/2025-09-15_updated_historic_flu.csv', parse_dates=True)
    historic_flu['date'] = pd.to_datetime(historic_flu['date'])
    historic_flu = historic_flu.groupby(['season_start', 'date'])['H_inc'].sum().reset_index()
    # historic_flu.to_csv("historic_flu.csv")

    # Get the historic dataset for RSV
    historic_RSV1 = pd.read_csv('data/raw/historic_data/2025-09-15_updated_historic_rsv_RSV-NET.csv', parse_dates=True)
    historic_RSV1['date'] = pd.to_datetime(historic_RSV1['date'])
    historic_RSV1 = historic_RSV1[((historic_RSV1['location'] == 'US') & (historic_RSV1['target'] == 'inc hosp') & (historic_RSV1['age_group'] == '0-130'))][['date', 'value']].dropna().set_index('date').sort_index()

    historic_RSV2 = pd.DataFrame(pd.read_csv('data/raw/historic_data/2025-09-15_updated_historic_rsv_NHSN.csv', parse_dates=True))
    historic_RSV2['date'] = pd.to_datetime(historic_RSV2['date'])
    historic_RSV2 = historic_RSV2.groupby(['date'])['value'].sum().reset_index().set_index('date').sort_index()
    
    historic_RSV = pd.concat([historic_RSV1, historic_RSV2]).sort_index()
    # historic_RSV.to_csv("historic_rsv.csv")

    # Needed to generate plot
    months = ["Sep", "Nov", "Jan", "Mar", "May", "Jul", "Sep"]
    month_ticks = [0, 61, 123, 184, 245, 306, 365]  # Approx days since Sept 1

    # Visualise
    fig,ax=plt.subplots(nrows=3, ncols=3, figsize=(11.7, 11.75))
    fig.suptitle('NHSN Hospital Respiratory Dataset', fontsize=14, y=0.995)
    fig.text(0.5, 0.965, '2020 and 2021 influenza and RSV hospitalizations excluded', ha='center', fontsize=9)

    # Influenza
    ## Whole-season
    ### Historic
    n_years_i = 10
    for season_start, alpha, ls in zip(get_past_years(n_years_i, startdate.year, exclude=[2020, 2021]), (np.linspace(0, 1, len_years))[:n_years_i], (['solid', 'dashed'] * math.ceil(n_years_i/2))[:n_years_i]):
        df = historic_flu[((historic_flu['season_start'] == season_start) & (datetime(season_start, 9, 1) < historic_flu['date']) & (historic_flu['date'] <= datetime(season_start+1, 9, 1)))]
        df_log = df.query('H_inc > 0')
        color = cmap(norm(alpha))
        ax[0,0].plot((df['date'] - datetime(season_start, 9, 1))/timedelta(days=1), df['H_inc'], color=color, linestyle=ls, alpha=0.6, label=season_start)
        ax[1,0].plot((df_log['date'] - datetime(season_start, 9, 1))/timedelta(days=1), df_log['H_inc'], color=color, linestyle=ls, alpha=0.6, label=season_start)
    ### Current 
    ax[0,0].plot((flu.index - datetime(startdate.year, 9, 1))/timedelta(days=1), flu.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[0,0].set_ylabel('Hospital admissions')
    ax[0,0].set_title('Influenza')
    ax[0,0].set_xticks(month_ticks)  # Set tick positions
    ax[0,0].set_xticklabels(months)  # Set month labels
    ax[0,0].legend(title='Start year', title_fontsize='small', loc='upper right', fontsize='x-small', frameon=False, alignment='right')
    ### Current (log10 scale)
    ax[1,0].plot((flu.index - datetime(startdate.year, 9, 1))/timedelta(days=1), flu.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[1,0].set_yscale('log', base=10)
    ax[1,0].set_ylabel('Log10 hospital admissions')
    ax[1,0].set_xticks(month_ticks)  # Set tick positions
    ax[1,0].set_xticklabels(months)  # Set month labels
    ax[1,0].legend(title='Start year', title_fontsize='small', loc='upper right', fontsize='x-small', frameon=False, alignment='right')
    ## Close-up
    ax[2,0].plot(flu_last60, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,0].set_ylabel('Hospital admissions')
    ax[2,0].xaxis.set_major_locator(plt.MaxNLocator(5))
    ax[2,0].set_xticklabels(ax[2,0].get_xticklabels(), rotation=30, ha='right')

    # COVID-19
    ## Whole-season
    ### Historic
    historic_covid = interim_HRD_data[['date', 'covid_incidence']].groupby(by='date').sum()
    # historic_covid.to_csv("historic_covid.csv")
    n_years_c = 3
    for season_start, alpha, ls in zip(get_past_years(n_years_c, startdate.year, exclude=[2020, 2021]), (np.linspace(0, 1, len_years))[:n_years_c], (['solid', 'dashed'] * math.ceil(n_years_c/2))[:n_years_c]):
        df = historic_covid.loc[slice(datetime(season_start, 9, 1), datetime(season_start+1, 9, 1))]
        df.index = (df.index - datetime(season_start, 9, 1))/timedelta(days=1)
        df_log = df.query('covid_incidence > 0')
        color = cmap(norm(alpha))
        ax[0,1].plot(df, color=color, linestyle=ls, alpha=0.6, label=season_start)
        ax[1,1].plot(df_log, color=color, linestyle=ls, alpha=0.6, label=season_start)
    ### Current 
    ax[0,1].plot((covid.index - datetime(startdate.year, 9, 1))/timedelta(days=1), covid.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[0,1].set_title('COVID-19')
    ax[0,1].set_xticks(month_ticks)  # Set tick positions
    ax[0,1].set_xticklabels(months)  # Set month labels
    ax[0,1].legend(title='Start year', title_fontsize='small', loc='upper right', fontsize='x-small', frameon=False, alignment='right')
    ### Current (log10 scale)
    ax[1,1].plot((covid.index - datetime(startdate.year, 9, 1))/timedelta(days=1), covid.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[1,1].set_yscale('log', base=10)
    ax[1,1].set_xticks(month_ticks)  # Set tick positions
    ax[1,1].set_xticklabels(months)  # Set month labels
    ax[1,1].legend(title='Start year', title_fontsize='small', loc='upper right', fontsize='x-small', frameon=False, alignment='right')
    ## Close-up
    ax[2,1].plot(covid_last60, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,1].xaxis.set_major_locator(plt.MaxNLocator(5))
    ax[2,1].set_xticklabels(ax[2,0].get_xticklabels(), rotation=30, ha='right')

    # RSV
    ## Whole-season
    ### Historic
    n_years_r = 5
    for season_start, alpha, ls in zip(get_past_years(n_years_r, startdate.year, exclude=[2020, 2021]), (np.linspace(0, 1, len_years))[:n_years_r], (['solid', 'dashed'] * math.ceil(n_years_r/2))[:n_years_r]):
        df = historic_RSV.loc[slice(datetime(season_start, 9, 1), datetime(season_start+1, 9, 1))]
        df.index = (df.index - datetime(season_start, 9, 1))/timedelta(days=1)
        df_log = df.query('value > 0')
        color = cmap(norm(alpha))
        ax[0,2].plot(df, color=color, linestyle=ls, alpha=0.6, label=season_start)
        ax[1,2].plot(df_log, color=color, linestyle=ls, alpha=0.6, label=season_start)
    ### Current 
    ax[0,2].plot((RSV.index - datetime(startdate.year, 9, 1))/timedelta(days=1), RSV.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[0,2].set_title('RSV')
    ax[0,2].set_xticks(month_ticks)  # Set tick positions
    ax[0,2].set_xticklabels(months)  # Set month labels
    ax[0,2].legend(title='Start year', title_fontsize='small', loc='upper right', fontsize='x-small', frameon=False, alignment='right')
    ### Current (log10 scale)
    ax[1,2].plot((RSV.index - datetime(startdate.year, 9, 1))/timedelta(days=1), RSV.values, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[1,2].set_yscale('log', base=10)
    ax[1,2].set_xticks(month_ticks)  # Set tick positions
    ax[1,2].set_xticklabels(months)  # Set month labels
    ax[1,2].legend(title='Start year', title_fontsize='small', loc='upper right', fontsize='x-small', frameon=False, alignment='right')
    ## Close-up
    ax[2,2].plot(rsv_last60, color='black', alpha=1, marker = 'o', markersize=5, linewidth=1.5)
    ax[2,2].xaxis.set_major_locator(plt.MaxNLocator(5))
    ax[2,2].set_xticklabels(ax[2,0].get_xticklabels(), rotation=30, ha='right')

    plt.tight_layout()
    plt.savefig(f'data/raw/HRD_archive/ending-{enddate.strftime('%Y-%m-%d')}_gathered-{collection_datetime_str}/HRD_ending-{enddate.strftime('%Y-%m-%d')}_gathered-{collection_datetime_str}.pdf')
    plt.close()

    return fig

def respibot_post(fig, interim_HRD_data):
    """"
    Post the visualisation in the JHU #flepimop-production Slack channel
    """

    # Your Slack Bot Token (Keep this secret)
    RESPIBOT_TOKEN = "xoxb-14205825973-8393140127250-0gunwM7AsL5X8n6fRim3zJYi"
    CHANNEL_ID = "C08BGC204B1" #"flepimop-production"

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
        print("Error uploading file: {e.response['error']}")

    pass

######################
## Helper Functions ##
######################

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

df = get_raw_HRD_data()
df = format_raw_HRD_data(df)
fig = visualise_HRD_data(df)
respibot_post(fig, df)