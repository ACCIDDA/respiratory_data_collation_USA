library(arrow)
library(tidyverse)
library(epidatr)

epidata <- pub_covidcast(
  source = "nhsn",
  signals = "*",
  geo_type = "hhs",
  time_type = "week",
  geo_value = "*"
)

epidata_filter <- epidata %>%
  filter(signal %in% c("confirmed_admissions_covid_ew_prelim",
                        "confirmed_admissions_flu_ew_prelim",
                        "confirmed_admissions_rsv_ew_prelim"),
         time_value > as.Date("2025-09-01")) %>%
  mutate(hhs_region = case_when(geo_value == 1 ~ "01 - Boston",
                               geo_value == 2 ~ "02 - New York",
                               geo_value == 3 ~ "03 - Philadelphia",
                               geo_value == 4 ~ "04 - Atlanta",
                               geo_value == 5 ~ "05 - Chicago",
                               geo_value == 6 ~ "06 - Dallas",
                               geo_value == 7 ~ "07 - Kansas City",
                               geo_value == 8 ~ "08 - Denver",
                               geo_value == 9 ~ "09 - San Francisco",
                               geo_value == 10 ~ "10 - Seattle"),
         target = case_when(signal == "confirmed_admissions_covid_ew_prelim" ~ "covid",
                            signal == "confirmed_admissions_flu_ew_prelim" ~ "flu",
                            signal == "confirmed_admissions_rsv_ew_prelim" ~ "rsv"))

ggplot(epidata_filter, aes(x = time_value, y = value, color = hhs_region)) +
  geom_line(linewidth = 1.5) +
  scale_x_date(name = "Date", date_labels = "%b %d", date_breaks = "2 weeks") +
  scale_y_continuous(name = "Total hospitalizations") +
  scale_color_manual(name = "HHS Region",
                     values = c("#85755E", "#A4486B", "#393D6C", "#CA4848", "#317789",
                                "#64780B", "#FCAE17", "#76518F", "#942A25", "#127AB5")) +
  theme_bw(base_size = 10) +
  theme(axis.text.x = element_text(angle = 45, hjust = 1)) +
  facet_wrap(~target, scales = "free_y")
ggsave("/Users/clifmckee/Documents/GitHub/respiratory_data_collation_USA/data/delphi_hhs_regions_2026-03-09.png",
       height = 5, width = 10, units = "in", dpi = 600, bg = "white")

archived_data <- read_parquet("/Users/clifmckee/Documents/GitHub/respiratory_data_collation_USA/data/raw/HRD_archive/ending-2026-02-28_gathered-2026-03-09-13-55-14/HRD_ending-2026-02-28_gathered-2026-03-09-13-55-14.parquet.gzip") %>%
  select(`Week Ending Date`, `Geographic aggregation`, `Total Patients Hospitalized with COVID-19`,
         `Total Patients Hospitalized with RSV`, `Total Patients Hospitalized with Influenza`) %>%
  rename(date = `Week Ending Date`,
         geo = `Geographic aggregation`,
         covid = `Total Patients Hospitalized with COVID-19`,
         rsv = `Total Patients Hospitalized with RSV`,
         flu = `Total Patients Hospitalized with Influenza`)

archived_data_under5_pc <- read_parquet("/Users/clifmckee/Documents/GitHub/respiratory_data_collation_USA/data/raw/HRD_archive/ending-2026-02-28_gathered-2026-03-09-13-55-14/HRD_ending-2026-02-28_gathered-2026-03-09-13-55-14.parquet.gzip") %>%
  select(`Week Ending Date`, `Geographic aggregation`,
         `Number of Pediatric COVID-19 Admissions, 0-4 years, per 100,000 population`,
         `Number of Pediatric RSV Admissions, 0-4 years, per 100,000 population`,
         `Number of Pediatric Influenza Admissions, 0-4 years, per 100,000 population`) %>%
  rename(date = `Week Ending Date`,
         geo = `Geographic aggregation`,
         covid = `Number of Pediatric COVID-19 Admissions, 0-4 years, per 100,000 population`,
         rsv = `Number of Pediatric RSV Admissions, 0-4 years, per 100,000 population`,
         flu = `Number of Pediatric Influenza Admissions, 0-4 years, per 100,000 population`)

us_data_filter <- archived_data %>%
  filter(geo == "USA",
         date > as.Date("2025-09-01")) %>%
  pivot_longer(cols = c(covid, rsv, flu), names_to = "target")

us_data_filter_alt <- archived_data %>%
  filter(!(geo %in% c("USA",
                      "Region 1", "Region 2", "Region 3", "Region 4", "Region 5",
                      "Region 6", "Region 7", "Region 8", "Region 9", "Region 10")),
         date > as.Date("2025-09-01")) %>%
  group_by(date) %>%
  summarize(covid = sum(covid, na.rm = TRUE),
            rsv = sum(rsv, na.rm = TRUE),
            flu = sum(flu, na.rm = TRUE)) %>%
  pivot_longer(cols = c(covid, rsv, flu), names_to = "target")

archived_data_filter <- archived_data %>%
  filter(str_detect(geo, "Region"),
         date > as.Date("2025-09-01")) %>%
  mutate(geo = case_when(geo == "Region 1" ~ "01 - Boston",
                         geo == "Region 2" ~ "02 - New York",
                         geo == "Region 3" ~ "03 - Philadelphia",
                         geo == "Region 4" ~ "04 - Atlanta",
                         geo == "Region 5" ~ "05 - Chicago",
                         geo == "Region 6" ~ "06 - Dallas",
                         geo == "Region 7" ~ "07 - Kansas City",
                         geo == "Region 8" ~ "08 - Denver",
                         geo == "Region 9" ~ "09 - San Francisco",
                         geo == "Region 10" ~ "10 - Seattle")) %>%
  pivot_longer(cols = c(covid, rsv, flu), names_to = "target")

archived_data_under5_pc_filter <- archived_data_under5_pc %>%
  filter(str_detect(geo, "Region"),
         date > as.Date("2025-09-01")) %>%
  mutate(geo = case_when(geo == "Region 1" ~ "01 - Boston",
                         geo == "Region 2" ~ "02 - New York",
                         geo == "Region 3" ~ "03 - Philadelphia",
                         geo == "Region 4" ~ "04 - Atlanta",
                         geo == "Region 5" ~ "05 - Chicago",
                         geo == "Region 6" ~ "06 - Dallas",
                         geo == "Region 7" ~ "07 - Kansas City",
                         geo == "Region 8" ~ "08 - Denver",
                         geo == "Region 9" ~ "09 - San Francisco",
                         geo == "Region 10" ~ "10 - Seattle")) %>%
  pivot_longer(cols = c(covid, rsv, flu), names_to = "target")

ggplot(archived_data_filter, aes(x = date, y = value, color = geo)) +
  geom_line(linewidth = 1.5) +
  scale_x_date(name = "Date", date_labels = "%b %d", date_breaks = "2 weeks") +
  scale_y_continuous(name = "Total hospitalizations") +
  scale_color_manual(name = "HHS Region",
                     values = c("#85755E", "#A4486B", "#393D6C", "#CA4848", "#317789",
                                "#64780B", "#FCAE17", "#76518F", "#942A25", "#127AB5")) +
  theme_bw(base_size = 10) +
  theme(axis.text.x = element_text(angle = 45, hjust = 1)) +
  facet_wrap(~target, scales = "free_y")
ggsave("/Users/clifmckee/Documents/GitHub/respiratory_data_collation_USA/data/hhs_regions_2026-03-09.png",
       height = 5, width = 10, units = "in", dpi = 600, bg = "white")

ggplot(archived_data_under5_pc_filter, aes(x = date, y = value, color = geo)) +
  geom_line(linewidth = 1.5) +
  scale_x_date(name = "Date", date_labels = "%b %d", date_breaks = "2 weeks") +
  scale_y_continuous(name = "Hospitalizations, 0-4 yrs, per 100,000") +
  scale_color_manual(name = "HHS Region",
                     values = c("#85755E", "#A4486B", "#393D6C", "#CA4848", "#317789",
                                "#64780B", "#FCAE17", "#76518F", "#942A25", "#127AB5")) +
  theme_bw(base_size = 10) +
  theme(axis.text.x = element_text(angle = 45, hjust = 1)) +
  facet_wrap(~target, scales = "free_y")
ggsave("/Users/clifmckee/Documents/GitHub/respiratory_data_collation_USA/data/under5_percapita_hhs_regions_2026-03-09.png",
       height = 5, width = 10, units = "in", dpi = 600, bg = "white")

ggplot(us_data_filter, aes(x = date, y = value)) +
  geom_line(linewidth = 1.5) +
  scale_x_date(name = "Date", date_labels = "%b %d", date_breaks = "2 weeks") +
  scale_y_continuous(name = "Total hospitalizations") +
  theme_bw(base_size = 10) +
  theme(axis.text.x = element_text(angle = 45, hjust = 1)) +
  facet_wrap(~target, scales = "free_y")

ggplot(us_data_filter_alt, aes(x = date, y = value)) +
  geom_line(linewidth = 1.5) +
  scale_x_date(name = "Date", date_labels = "%b %d", date_breaks = "2 weeks") +
  scale_y_continuous(name = "Total hospitalizations") +
  theme_bw(base_size = 10) +
  theme(axis.text.x = element_text(angle = 45, hjust = 1)) +
  facet_wrap(~target, scales = "free_y")
ggsave("/Users/clifmckee/Documents/GitHub/respiratory_data_collation_USA/data/us_aggregate_2026-02-24.pdf",
       height = 5, width = 10, units = "in")
