# Respiratory data collation USA

The aim of this repository is the automated weekly collection of RSV, Influenza and COVID-19 respiratory incidence data, their transformation into a format compatible with FlepiMoP for forecasting, as well as their visualisation in the relevant JHU Slack channel to enhance the team's awareness during the respiratory season. The repository is set up in Python, similar to FlepiMoP. 


## Aims

+ Automatic visualisation of all three respiratory diseases, along with with a Slack plugin to post to the relevant JHU-IDD channels.

+ Outlier detection or nowcasting (see https://package.epinowcast.org/ or potentially through Delphi API).

+ FlepiMoP-compatible data. See `us_data_Flu_2024_R1_allflu_projection.csv` in the `HopkinsIDD/Flu_USA/model_input/<model_name>/` Github repository for an example output fed to FlepiMoP for Influenza in the USA.


## Data sources

+ RSV, Influenza, COVID-19 weekly hospitalisation data are provided by NHSN. See: https://healthdata.gov/dataset/Weekly-Hospital-Respiratory-Data-HRD-Metrics-by-Ju/n3kj-exp9/about_data 

+ These data can be accessed through Delphi API: https://cmu-delphi.github.io/delphi-epidata/api/covidcast-signals/nhsn.html#estimation

+ National wastewater surveillance data can be found here: https://www.cdc.gov/nwss/wastewater-surveillance.html. Influenza: https://www.cdc.gov/371ace40-06dd-4b6b-969f-fdf5d7298c1f, COVID-19: https://www.cdc.gov/68b3766d-a829-46ae-be81-c7661ce47080, RSV: https://www.cdc.gov/afc29ed7-349c-4be3-a505-076209f4c3b4 


## Getting started

1. All dependencies needed are located in the conda environment, defined in `RESP-DATA-COLLATION-ENV.yml`. To install the environment for the first time,

```bash
conda env create -f RESP-DATA-COLLATION-ENV.yml
conda activate RESP-DATA-COLLATION
```

or to update it after adding or removing dependencies,

```bash
conda activate RESP-DATA-COLLATION
conda env update -f RESP-DATA-COLLATION-ENV.yml --prune
```

2. The magic in this repository is automated through a GitHub action, which is located in `~/.github/workflows/automated_data_collection.yml`. It is triggered automatically every Monday morning at 8:30 AM EST but can also be triggered manually through the GitHub website. The workflow steps through the following steps:

- Activate the conda environment to set up the dependencies accessible through Anaconda

- Installs `epidatpy` -- needed to pull data through Delphi API -- using `pip`.

- Installs `slack-sdk` -- needed to post into the JHU-IDD Slack channel -- using `pip`

- Executes `HRD_data_workflow.py`, which is this repo's most important script. In this script, the raw data is pulled, archived, formatted, visualised and posted in the JHU-IDD Slack channel. Currently, the data is pulled from CDC's website, but this will be swapped to Delphi API.

- Makes an appropriately named GitHub branch, commits the new datasets to it and merges it into the repository's main branch.


- Besides the static PNG/PDF figure, the workflow saves an interactive HTML version (`HRD_ending-<date>_gathered-<timestamp>.html`, next to the PDF in `data/raw/HRD_archive/`) with the same panels, a dropdown to switch between the US total and each state, DC and PR, and a toggle between weekly and cumulative (season-to-date, since Aug 1) admissions. The workflow also makes a cumulative version of the static figure (`..._cumulative.pdf` in the archive). RespiBot posts the weekly PNG, the cumulative PNG and the HTML to Slack. The code lives in `HRD_interactive_html.py`. To rebuild the page from the archived data without downloading anything or posting to Slack, run `python HRD_interactive_html.py [output.html] [--inline]` (`--inline` embeds plotly.js so the file also works offline).

3. To run `HRD_data_workflow.py` locally, use,

```bash
conda activate RESP-DATA-COLLATION
python HRD_data_workflow.py
```

Note this will trigger Respibot, to prevent this from happening, comment out the call to `respibot_post` or add a breakpoint to the code using,

```python
import sys
sys.exit()
```

## Using Delphi API

1. Install the anaconda environment by running `conda env create -f RESP-DATA-COLLATION-ENV.yml` and activate it with `conda activate RESP-DATA-COLLATION`. Pulling data needs a Delphi API key in the environment variable `DELPHI_EPIDATA_KEY`:
   - Locally: copy `.env.example` to `.env` and put your key in it (`.env` is git-ignored, never commit it), or `export DELPHI_EPIDATA_KEY=...` in your shell.
   - In the GitHub Action: the key is stored as the repository secret `DELPHI_EPIDATA_KEY` (Settings > Secrets and variables > Actions) and passed to the scripts as an environment variable.
2. Install `epidatpy` by Delphi Group per the [installation instructions](https://cmu-delphi.github.io/epidatpy/). For now, run the command `pip install -e "git+https://github.com/cmu-delphi/epidatpy.git#egg=epidatpy"` inside the `RESP-DATA-COLLATION` conda environment (installs `epidatpy` in the folder `src/epidatpy` in the working directory); installation through pyPI will be made available soon. 
3. An example pull of the NHSN dataset through the Delphi API is provided in `trout-delphi-api.py`.

## Using RespiBot

1. Install Slack SDK: `pip install slack-sdk`
2. RespiBot is a Slack app in the HopkinsIDD workspace (https://api.slack.com/apps) with the bot scopes `files:write` and `chat:write`, invited to the `#flepimop-production` channel.
3. The bot's token (`xoxb-...`) is stored as the GitHub Actions secret `RESPIBOT_TOKEN` (Settings > Secrets and variables > Actions) and passed to the script as an environment variable. Never commit the token. To post from a local run, set it in your shell first: `export RESPIBOT_TOKEN=...`. Without it, the script skips the Slack post.
