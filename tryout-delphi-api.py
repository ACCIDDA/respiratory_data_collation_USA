import os
from datetime import datetime
import matplotlib.pyplot as plt
from epidatpy import EpiDataContext, EpiRange
from dotenv import load_dotenv

# Before running: Install `epidatpy` by Delphi Group per the [installation instructions](https://cmu-delphi.github.io/epidatpy/).
# For now, run the command `pip install -e "git+https://github.com/cmu-delphi/epidatpy.git#egg=epidatpy"` inside the `RESP-DATA-COLLATION` conda environment
# (installs `epidatpy` in the folder `src/epidatpy` in the working 

# load API key
load_dotenv()

# get epidata through the Delphi API
epidata = EpiDataContext()
apicall = epidata.pub_covidcast(
    data_source="nhsn",
    signals="confirmed_admissions_flu_ew_prelim",
    geo_type="nation",
    time_type="week",
    geo_values="*",
    time_values=EpiRange(202401, 202506),
)
data = apicall.df()[['time_value', 'value']]


# Save a copy in the data/raw/collection/collected_<collection_time> folder
abs_dir = os.path.dirname(__file__)
raw_data_path = 'data/raw/HRD_archive/'
## Make folder
desired_path = os.path.join(abs_dir, raw_data_path,f'test-automated-pull')
if not os.path.exists(desired_path):
    os.makedirs(desired_path)
## Dump a copy of the raw data
data.to_parquet(os.path.join(desired_path,f'test.parquet.gzip'), compression='gzip', index=False)

fig,ax=plt.subplots()
data.plot(ax=ax)
#plt.show()
plt.close()
