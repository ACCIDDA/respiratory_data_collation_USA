# NHSN respiratory data 24-25

The aim of this repository is the routine (weekly) collection, collation and transformation of RSV, Influenza and COVID-19 respiratory disease data during the 2024-2025 season into a format compatible with FlepiMoP. Secondary objectives are performing a nowcasting on the raw data and making visualisations to enhance situational awareness during the respiratory season.

## Data sources

+ Influenza & COVID-19 weekly hospitalisation data are provided by NHSN. Shaun T has code (Python) from Lucie to pull these data from the server. #TODO: Code sent thru Slack add to this repository.
+ FluSight provides the weekly Influenza data directly on the following repository: https://github.com/cdcepi/FluSight-forecast-hub/blob/main/target-data/target-hospital-admissions.csv
+ The weekly RSV hospitalisation data is automatically pulled from RSVNet by using `extract_rsv.py` using a GitHub action (live in the .github/workflows folder) on the `HopkinsIDD/rsv-forecast-hub_data` repository. Link to the Github action script: https://github.com/HopkinsIDD/rsv-forecast-hub_data/blob/main/.github/workflows/update-rsv-data.yaml; Link to the data collation script: https://github.com/HopkinsIDD/rsv-forecast-hub_data/blob/main/auxiliary-data/rsv/extract_rsv.py 
+ Bonus points for drawing in the national wastewater surveillance data: https://www.cdc.gov/nwss/wastewater-surveillance.html

## Target format

+ See `us_data_Flu_2024_R1_allflu_projection.csv` in the `HopkinsIDD/Flu_USA/model_input/<model_name>/` Github repository for an example output fed to FlepiMoP for Influenza in the USA.
+ Make a script providing a visualisation of all three respiratory diseases, in every state as well as in the USA.
  
## Nowcasting 

Tentative tool: https://package.epinowcast.org/ 
