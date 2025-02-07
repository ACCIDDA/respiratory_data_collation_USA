# Data readme

Contains an overview of the raw data sources, and the conversion scripts used to convert raw into interim data.

## Raw

### Archive

#### ending-<%Y-%m-%d>_gathered-<%Y-%m-%d>

+ `HRD_ending-<enddate>_gathered-<collection_date>.parquet.gzip`: Compressed interim NHSN respiratory dataset, with the last datapoint on `enddate` and collected on `collection_date`. Columns are: 'date' (indexed on Saturday), 'fips_state', 'abbreviation_state', 'name_region', 'covid_incidence', 'influenza_incidence', 'RSV_incidence'.

+ `HRD_ending-<%Y-%m-%d>_gathered-<%Y-%m-%d>.pdf`: Visualisation of the interim dataset.

### FIPS codes

+ `fips_names_mappings.csv`: Contains for a five-digit FIPS code for every US state and county. The first two numbers represent the state, the last three numbers represent the county. Post-2020 FIPS codes, contains the reshuffled Connecticut counties. Made using `build-FIPS-list.py`. After making the initial file, the corresponding region names were added, as well with a mapping that can be used to convert arrays where entries represent a US region (9) or US state (52) to an array of length US counties. The order of the US regions is: 0 (New England), 1 (Mid-Atlantic), 2 (East North Central), 3 (West North Central), 4 (South Atlantic), 5 (East South Central), 6 (West South Central), 7 (Mountain), 8 (Pacific).   

### Historic datasets

+ `hosp-admissions_FluSurvNet_USA_09-24_raw.csv`: Weekly hospital admissions for Influenza in the USA, from 2009-2010 until 2023-2024, based on FluSurvNet. Obtained from Shaun Truelove.

+ `2025-01-28_rsvnet_hospitalization.csv`: rsvNet historical data, obtained from Scenario modeling hub's Github. https://github.com/midas-network/rsv-scenario-modeling-hub/blob/main/target-data/2025-02-03_rsvnet_hospitalization.csv 

## Interim

### Historic datasets

+ `hosp-admissions_FluSurvNet_USA_09-24.csv`: Contains the weekly flu hospitalisation incidence from 2009-2024 at the US state level. Data start in week 40. Dataset has four columns: 'season_start', 'date', 'location' (fips), 'H_inc'.

## Conversion

### Historic datasets

+ `build-hospitalisations_per_state.py`: A script formatting the weekly flu hospitalisation incidence data per US state from 2009-2024 in `data/raw/cases/weekly_flu_incid_complete.csv` into `data/interim/hospitalisations_per_state.csv`. Swaps the US state name for it's FIPS code and guarantees the data always start in week 40 of the year.