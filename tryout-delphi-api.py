import matplotlib.pyplot as plt

from epidatpy import EpiDataContext, EpiRange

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

fig,ax=plt.subplots()
data.plot(ax=ax)
plt.show()
plt.close()
