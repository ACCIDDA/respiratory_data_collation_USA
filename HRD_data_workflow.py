import os
import pandas as pd
from datetime import datetime
from datetime import timedelta    
import matplotlib.pyplot as plt

abs_dir = os.path.dirname(__file__)
collection_datetime_str = datetime.today().strftime('%Y-%m-%d-%H-%M-%S')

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

    # Retain only continental US, Alaska, Hawaii and Puerto Rico
    data = data[data['abbreviation_state'].isin(state_fips_mapping['abbreviation_state'])]

    # Give columns more "code-friendly" names
    data = data.rename(columns={'Week Ending Date': 'date', 'Total COVID-19 Admissions': 'covid_incidence',
                                'Total Influenza Admissions': 'influenza_incidence', 'Total RSV Admissions': 'RSV_incidence'})
    
    # Sort by date and fips code 
    data = data.sort_values(by=['date', 'fips_state'])

    # Re-arrange columns in a logical order
    interim_HRD_data = data[['date', 'fips_state', 'abbreviation_state', 'name_region', 'covid_incidence', 'influenza_incidence', 'RSV_incidence']]

    return interim_HRD_data


def visualise_HRD_data(interim_HRD_data, visualisation_length=1.5*365):
    """
    Make a visualisation of the HRD data and save a copy along with the archived dataset
    """

    # Find current enddate and compute startdate, slice data
    enddate = interim_HRD_data.date.unique().max()
    startdate = enddate - timedelta(days=visualisation_length)
    data = interim_HRD_data[((startdate < interim_HRD_data['date']) & (interim_HRD_data['date'] <= enddate))]

    # Compute US-level COVID-19, Influenza and RSV timeseries
    covid = data[['date', 'covid_incidence']].groupby(by='date').sum()
    flu = data[['date', 'influenza_incidence']].groupby(by='date').sum()
    RSV = data[['date', 'RSV_incidence']].groupby(by='date').sum()

    fig,ax=plt.subplots(nrows=2, ncols=1, figsize=(8.3, 11.7/5*2))
    fig.suptitle('Hospital Respiratory Dataset')
    # Long view
    ax[0].plot(covid, linewidth=2, color='black', label='COVID-19')
    ax[0].plot(flu, color='red', linewidth=2, label='Influenza')
    ax[0].plot(RSV, color='green', linewidth=2, label='RSV')
    ax[0].set_ylabel('Hospital admissions')
    ax[0].legend()

    # Close-up view
    ax[1].plot(covid.loc[slice(enddate-timedelta(days=120), None)], linewidth=2, color='black')
    ax[1].plot(flu.loc[slice(enddate-timedelta(days=120), None)], linewidth=2, color='red')
    ax[1].plot(RSV.loc[slice(enddate-timedelta(days=120), None)], linewidth=2, color='green')
    ax[1].set_ylabel('Hospital admissions')

    plt.tight_layout()
    plt.savefig(f'data/raw/HRD_archive/ending-{enddate.strftime('%Y-%m-%d')}_gathered-{collection_datetime_str}/HRD_ending-{enddate.strftime('%Y-%m-%d')}_gathered-{collection_datetime_str}.pdf')
    plt.close()

    return fig

import io
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

def respibot_post(fig, interim_HRD_data):
    """"
    Post the visualisation in the JHU #csp-production Slack channel
    """

    # Your Slack Bot Token (Keep this secret)
    RESPIBOT_TOKEN = "xoxb-14205825973-8393140127250-0gunwM7AsL5X8n6fRim3zJYi"
    CHANNEL_ID = "C011YTUBJ7R" #"csp-production"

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
        print(f"Error uploading file: {e.response['error']}")

    pass

# call functions to test them
df = get_raw_HRD_data()
df = format_raw_HRD_data(df)
fig = visualise_HRD_data(df)
respibot_post(fig, df)