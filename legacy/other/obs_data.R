# System and library -----------------------------------------------------------

# import libraries
library(dplyr)
library(readr)
# library(covidcast)
library(lubridate)
library(httr)
library(jsonlite)
library(tidyr)
library(tidycensus)

# Functions --------------------------------------------------------------------


## This function is pulled from the CDC FluSight Github
##  source: "get_truth.R" on https://github.com/cdcepi/Flusight-forecast-data/tree/master/data-truth

# # source function and pull weekly hospitalizations from HHS
# source("https://raw.githubusercontent.com/cdcepi/Flusight-forecast-data/master/data-truth/get_truth.R")


#' Obtain influenza signal at daily or weekly scale
#'
#' @param as_of Date or string in format "YYYY-MM-DD" specifying the date which
#'   the data was available on or before. If `NULL`, the default returns the
#'   most recent available data.
#' @param locations optional list of FIPS or location abbreviations. Defaults to
#'   the US, the 50 states, DC, PR, and VI.
#' @param temporal_resolution "daily" or "weekly"
#' @param source either "covidcast" or "HealthData". HealthData only supports
#' `as_of` being `NULL` or the current date.
#' @param na.rm boolean indicating whether NA values should be dropped when
#'   aggregating state-level values and calculating weekly totals. Defaults to
#'   `FALSE`
#'
#' @return data frame of flu incidence with columns date, location,
#'   location_name, value
load_flu_hosp_data <- function(as_of = NULL,
                               locations = "*",
                               temporal_resolution = "daily",
                               source = "HealthData",
                               na.rm = FALSE) {

  # load location data
  location_data <- readr::read_csv(file = "data-locations/locations.csv",
                                   show_col_types = FALSE) %>%
    dplyr::mutate(geo_value = tolower(abbreviation)) %>%
    dplyr::select(-c("population", "abbreviation"))

  # validate function arguments
  if (!(source %in% c("covidcast", "HealthData"))) {
    stop("`source` must be either covidcast or HealthData")
  } else if (source == "HealthData" && !is.null(as_of)) {
    if (as_of != Sys.Date()) {
      stop("`as_of` must be either `NULL` or the current date if source is HealthData")
    }

  }

  valid_locations <- unique(c(
    "*",
    location_data$geo_value,
    tolower(location_data$location)
  ))
  locations <-
    match.arg(tolower(locations), valid_locations, several.ok = TRUE)
  temporal_resolution <- match.arg(temporal_resolution,
                                   c("daily", "weekly"),
                                   several.ok = FALSE)
  if (!is.logical(na.rm)) {
    stop("`na.rm` must be a logical value")
  }

  # get geo_value based on fips if fips are provided
  if (any(grepl("\\d", locations))) {
    locations <-
      location_data$geo_value[location_data$location %in% locations]
  } else {
    locations <- tolower(locations)
  }
  # if US is included, fetch all states
  if ("us" %in% locations) {
    locations_to_fetch <- "*"
  } else {
    locations_to_fetch <- locations
  }

  # pull daily state data
  if (source == "covidcast") {
    state_dat <- covidcast::covidcast_signal(
      as_of = as_of,
      geo_values = locations_to_fetch,
      data_source = "hhs",
      signal = "confirmed_admissions_influenza_1d",
      geo_type = "state"
    ) %>%
      dplyr::mutate(
        epiyear = lubridate::epiyear(time_value),
        epiweek = lubridate::epiweek(time_value)
      ) %>%
      dplyr::select(geo_value, epiyear, epiweek, time_value, value) %>%
      dplyr::rename(date = time_value)
  } else {
    temp <- httr::GET(
      "https://healthdata.gov/resource/qqte-vkut.json?$order=update_date%20desc",
      #"https://healthdata.gov/resource/qqte-vkut.json",
      config = httr::config(ssl_verifypeer = FALSE)
    ) %>%
      as.character() %>%
      jsonlite::fromJSON() %>%
      dplyr::arrange(update_date)
    csv_path <- tail(temp$archive_link$url, 1)
    data <- readr::read_csv(csv_path)
    state_dat <- data %>%
      dplyr::transmute(
        geo_value = tolower(state),
        date = date - 1,
        epiyear = lubridate::epiyear(date),
        epiweek = lubridate::epiweek(date),
        value = previous_day_admission_influenza_confirmed
      ) %>%
      dplyr::arrange(geo_value, date)
  }


  # creating US and bind to state-level data if US is specified or locations
  if (locations_to_fetch == "*") {
    us_dat <- state_dat %>%
      dplyr::group_by(epiyear, epiweek, date) %>%
      dplyr::summarize(value = sum(value, na.rm = na.rm), .groups = "drop") %>%
      dplyr::mutate(geo_value = "us") %>%
      dplyr::ungroup() %>%
      dplyr::select(geo_value, epiyear, epiweek, date, value)
    # bind to daily data
    if (locations != "*") {
      dat <- rbind(us_dat, state_dat) %>%
        dplyr::filter(geo_value %in% locations)
    } else {
      dat <- rbind(us_dat, state_dat)
    }
  } else {
    dat <- state_dat
  }

  # weekly aggregation
  if (temporal_resolution != "daily") {
    dat <- dat %>%
      dplyr::group_by(epiyear, epiweek, geo_value) %>%
      dplyr::summarize(
        date = max(date),
        num_days = n(),
        value = sum(value, na.rm = na.rm),
        .groups = "drop"
      ) %>%
      dplyr::filter(num_days == 7L) %>%
      dplyr::ungroup() %>%
      dplyr::select(-"num_days")
  }

  final_data <- dat %>%
    dplyr::left_join(location_data, by = "geo_value") %>%
    dplyr::select(date, location, location_name, value) %>%
    # drop data for locations retrieved from covidcast,
    # but not included in forecasting exercise -- mainly American Samoa
    dplyr::filter(!is.na(location))

  return(final_data)
}


calculate_cum <- function(df, location) {
  df$cum_value <- NA
  if (nrow(df) > 0) {
    cum_data_tot <- lapply(location, function(x) {
      df_cum <- dplyr::filter(df, geo_value_fullname == x)
      df_cum <- dplyr::arrange(df_cum, time_value)
      df_cum$cum_value[1] <- df_cum$value[1]
      if (nrow(df_cum) > 1) {
        for (i in (2:dim(df_cum)[1])) {
          df_cum$cum_value[i] <- df_cum$value[i] + df_cum$cum_value[i - 1]
        }
      }
      return(df_cum)
    }) %>% dplyr::bind_rows() %>%
      dplyr::select(time_value, fips, geo_value_fullname, value = cum_value)
  } else {
    cum_data_tot <- df  %>%
      dplyr::select(time_value, fips, geo_value_fullname, value = cum_value)
  }

  return(cum_data_tot)
}

# Prerequisite -----------------------------------------------------------------

end_date_groundtruth <- Sys.Date()
obs_path <- "visualization/data-goldstandard/"
locs <- read_csv("data-locations/locations.csv")


# PULL FLU HOSP DATA -----------------------------------------------------------

## Incidence ---

# Pull weekly hospitalizations
us_data <- load_flu_hosp_data(temporal_resolution = 'weekly', na.rm = TRUE)

# Filter to dates we care about for speed and space
end_date_ <- end_date_groundtruth
us_data <- us_data %>%
  dplyr::filter(date <= lubridate::as_date(end_date_)) %>%
  dplyr::rename(time_value = date, fips = location,
                geo_value_fullname = location_name)

write.csv(us_data, paste0(obs_path, "flu/inc_hosp.csv"), row.names = FALSE)


# Pull COVID INC HOSP ----------------------------------------------------------

# prerequisite
library(SMHvalidation)

# Workflow
covid_inc_hosp <- SMHvalidation::pull_gs_data()
covid_inc_hosp <- covid_inc_hosp$hospitalization

# write output
write.csv(covid_inc_hosp, paste0(obs_path, "covid-19/inc_hosp.csv"),
          row.names = FALSE)

# RSV Cumulative HOSP ----------------------------------------------------------

# Load incidence
rsv_inc <-
  read.csv("visualization/data-goldstandard/rsvnet_hospitalization.csv")
load("code/sysdata.rda")

lapply(unique(round_date), function(rnd) {
  round_wo <- unique(names(round_date[grep(rnd, round_date)]))
  round_end <- paste0(year(round_wo) + 1, "-08-01")
  rsv_cum <- dplyr::filter(rsv_inc, date >= round_wo, target == "inc hosp",
                           date <= round_end) %>%
    dplyr::select(-population) %>%
    dplyr::arrange(date) %>%
    dplyr::group_by(age_group, location, target) %>%
    dplyr::mutate(cum_value = cumsum(value),
                  target = "cum hosp") %>%
    dplyr::ungroup() %>%
    dplyr::select(location, date, age_group, target, value = cum_value)

  write.csv(rsv_cum, paste0(obs_path, "rsvnet_", rnd, "_cumhosp.csv"),
            row.names = FALSE)
})


# Clean environment ------------------------------------------------------------

rm(list = ls())
