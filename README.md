# Respiratory data collation USA

The aim of this repository is the routine (weekly), automated collection of RSV, Influenza and COVID-19 respiratory incidence data and its transformation into a format compatible with FlepiMoP for forecasting. A secondary aim of this repository is to perform nowcasting or outlier detection on the raw data and making visualisations to enhance the JHU-UNC team's situational awareness during the respiratory season. A third aim is to archive the new data when it comes in, as data is often retrospectively altered by the source, this will allow for more faithfull retrospective analyses. The repository is set up in Python, similar to FlepiMoP. 

## Data sources

+ Influenza & COVID-19 weekly hospitalisation data are provided by NHSN. See: https://healthdata.gov/dataset/Weekly-Hospital-Respiratory-Data-HRD-Metrics-by-Ju/n3kj-exp9/about_data 
+ FluSight provides the weekly Influenza data directly on the following repository: https://github.com/cdcepi/FluSight-forecast-hub/blob/main/target-data/target-hospital-admissions.csv
+ The weekly RSV hospitalisation data is automatically pulled from RSVNet by using `extract_rsv.py` using a GitHub action (live in the .github/workflows folder) on the `HopkinsIDD/rsv-forecast-hub_data` repository. Link to the Github action script: https://github.com/HopkinsIDD/rsv-forecast-hub_data/blob/main/.github/workflows/update-rsv-data.yaml; Link to the data collation script: https://github.com/HopkinsIDD/rsv-forecast-hub_data/blob/main/auxiliary-data/rsv/extract_rsv.py 
+ National wastewater surveillance data can be found here: https://www.cdc.gov/nwss/wastewater-surveillance.html. Influenza: https://www.cdc.gov/371ace40-06dd-4b6b-969f-fdf5d7298c1f, COVID-19: https://www.cdc.gov/68b3766d-a829-46ae-be81-c7661ce47080, RSV: https://www.cdc.gov/afc29ed7-349c-4be3-a505-076209f4c3b4 

## Targets

+ FlepiMoP-compatible data. See `us_data_Flu_2024_R1_allflu_projection.csv` in the `HopkinsIDD/Flu_USA/model_input/<model_name>/` Github repository for an example output fed to FlepiMoP for Influenza in the USA.
+ Automatic visualisation of all three respiratory diseases, in every state as well as in the USA. Potentially with a Slack plugin.
+ Outlier detection or nowcasting (see https://package.epinowcast.org/)

## Installation instructions Delphi API

1. Install the anaconda environment by running `conda env create -f RESP-DATA-COLLATION-ENV.yml`. Activate the environment using the command `conda activate `RESP-DATA-COLLATION`. Activating the conda environment automatically sets the environment variable `DELPHI_EPIDATA_KEY`, which is needed to pull the data.
2. Install `epidatpy` by Delphi Group per the [installation instructions](https://cmu-delphi.github.io/epidatpy/). For now, run the command `pip install -e "git+https://github.com/cmu-delphi/epidatpy.git#egg=epidatpy"` inside the `RESP-DATA-COLLATION` conda environment (installs `epidatpy` in the folder `src/epidatpy` in the working directory); installation through pyPI will be made available soon. 
3. An example pull of the NHSN dataset through the Delphi API is provided in `trout-delphi-api.py`.

## Instructions on the use of RespiBot

1. Install Slack SDK: `pip install slack-sdk`
2. Open Slack API to access the apps installed in HopkinsIDD: https://app.slack.com/apps-manage/T0E61Q9UM/integrations/installed 
3. Bot User OAuth Token: xoxb-14205825973-8393140127250-0gunwM7AsL5X8n6fRim3zJYi