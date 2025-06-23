library(arrow)
library(tidyverse)
library(janitor)
library(here)
library(patchwork)

fips <- read_csv("/Users/clifmckee/Documents/GitHub/respiratory_data_collation_USA/data/raw/fips/fips_names_mappings.csv")

fips_states <- fips %>% 
  select(-fips_county, -name_county) %>% 
  distinct()

format_raw_HRD_data <- function(dataset) {
  form_dat <- dataset %>% 
    clean_names() %>% 
    select(week_ending_date,
           geographic_aggregation,
           total_covid_19_admissions,
           total_influenza_admissions,
           total_rsv_admissions) %>% 
    rename(date = week_ending_date,
           state = geographic_aggregation,
           covid_incidence = total_covid_19_admissions,
           influenza_incidence = total_influenza_admissions,
           rsv_incidence = total_rsv_admissions) %>% 
    mutate(year = year(date),
           epiweek = epiweek(date))
  merge_dat <- inner_join(x = form_dat,
                          y = fips_states,
                          by = c("state" = "abbreviation_state")) %>% 
    select(date, year, epiweek,
           state, fips_state, name_state,
           region_name, region_mapping, state_mapping,
           covid_incidence, influenza_incidence, rsv_incidence) %>% 
    arrange(date, fips_state)
  return(merge_dat)
}

archived_data <- function(files) {
  arch_dat <- list()
  for(i in 1:length(files)) {
    read_dat <- read_parquet(files[i]) %>% 
      format_raw_HRD_data()
    max_date <- as.Date(max(read_dat$date))
    arch_dat[[i]] <- read_dat %>% 
      aggregate_data(arch_date) %>% 
      mutate(version = max_date)
  }
  arch_tb <- do.call(rbind, arch_dat)
  return(arch_tb)
}

get_current_respiratory_season <- function(date, switch_month) {
  year = year(date)
  if(date < make_date(year, switch_month, 1)) {
    start = make_date(year - 1, switch_month, 1)
    end = make_date(year, switch_month, 1)
  } else {
    start = make_date(year, switch_month, 1)
    end = make_date(year + 1, switch_month, 1)
  }
  return(tibble(start, end))
}
arch_date <- get_current_respiratory_season(Sys.Date(), 9)

aggregate_data <- function(dataset, dates) {
  agg_dat <- dataset %>% 
    filter(date >= dates$start &
             date <= dates$end) %>% 
    group_by(date) %>% 
    summarize(covid = sum(covid_incidence, na.rm = TRUE),
              flu = sum(influenza_incidence, na.rm = TRUE),
              rsv = sum(rsv_incidence, na.rm = TRUE)) %>% 
    pivot_longer(covid:rsv)
}

last_x_days <- function(dataset, interval) {
  filt_dat <- dataset %>% 
    filter(date >= max(as.Date(date)) - interval &
             date <= max(as.Date(date)))
  return(filt_dat)
}

file_list <- c("data/raw/HRD_archive/ending-2025-06-14_gathered-2025-06-23-12-48-03/HRD_ending-2025-06-14_gathered-2025-06-23-12-48-03.parquet.gzip",
               "data/raw/HRD_archive/ending-2025-06-07_gathered-2025-06-16-12-47-52/HRD_ending-2025-06-07_gathered-2025-06-16-12-47-52.parquet.gzip",
               "data/raw/HRD_archive/ending-2025-05-31_gathered-2025-06-09-12-47-53/HRD_ending-2025-05-31_gathered-2025-06-09-12-47-53.parquet.gzip",
               "data/raw/HRD_archive/ending-2025-05-24_gathered-2025-06-02-12-47-38/HRD_ending-2025-05-24_gathered-2025-06-02-12-47-38.parquet.gzip",
               "data/raw/HRD_archive/ending-2025-05-17_gathered-2025-05-26-12-47-34/HRD_ending-2025-05-17_gathered-2025-05-26-12-47-34.parquet.gzip",
               "data/raw/HRD_archive/ending-2025-05-10_gathered-2025-05-19-12-47-53/HRD_ending-2025-05-10_gathered-2025-05-19-12-47-53.parquet.gzip",
               "data/raw/HRD_archive/ending-2025-05-03_gathered-2025-05-12-12-47-53/HRD_ending-2025-05-03_gathered-2025-05-12-12-47-53.parquet.gzip",
               "data/raw/HRD_archive/ending-2025-04-26_gathered-2025-05-05-12-47-39/HRD_ending-2025-04-26_gathered-2025-05-05-12-47-39.parquet.gzip")
test <- archived_data(file_list)


panelA <- ggplot(test, aes(x = date, y = value, color = factor(version))) +
  geom_line(alpha = 0.6) +
  scale_x_datetime(name = "Date", date_breaks = "1 month", date_labels = "%b") +
  scale_y_continuous(name = "Hospital admissions") +
  scale_color_viridis_d(name = "Version", option = "H") +
  facet_wrap(~name, ncol = 3, scales = "free_y") +
  theme_bw() +
  theme(axis.text.x = element_text(angle = 45, hjust = 1))

panelB <- ggplot(test, aes(x = date, y = value, color = factor(version))) +
  geom_line(alpha = 0.6) +
  scale_x_datetime(name = "Date", date_breaks = "1 month", date_labels = "%b") +
  scale_y_log10(name = "Log10 hospital admissions") +
  scale_color_viridis_d(name = "Version", option = "H") +
  facet_wrap(~name, ncol = 3, scales = "free_y") +
  theme_bw() +
  theme(axis.text.x = element_text(angle = 45, hjust = 1))

panelC <- ggplot() +
  geom_line(data = last_x_days(test, 60),
            aes(x = date, y = value, color = factor(version)),
            alpha = 0.6) +
  scale_x_datetime(name = "Date", date_breaks = "1 week") +
  scale_y_continuous(name = "Hospital admissions") +
  scale_color_viridis_d(name = "Version", option = "H") +
  facet_wrap(~name, ncol = 3, scales = "free_y") +
  theme_bw() +
  theme(axis.text.x = element_text(angle = 45, hjust = 1))

panelA + panelB + panelC +
  plot_layout(nrow = 3)
ggsave("data/versioned_NHSN_data_2023-06-23.pdf", height = 9, width = 9)
