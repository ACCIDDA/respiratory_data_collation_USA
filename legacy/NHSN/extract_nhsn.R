
cdc_nhsn_standardize <- function(raw, sel_col,
                                 pathogen = c("COVID", "Influenza", "RSV"),
                                 age_group = FALSE) {
  df <- dplyr::select(raw, dplyr::all_of(c(sel_col, "Week.Ending.Date",
                                           "Geographic.aggregation")))
  df <- tidyr::pivot_longer(df, cols = dplyr::contains("Admissions"),
                            names_to = "disease", values_to = "observation")
  df <- dplyr::mutate(df,
                      pathogen = stringr::str_extract(disease,
                                                      paste(pathogen,
                                                            collapse = "|")))
  out_col <- c("pathogen", "observation")
  if (age_group) {
    df <- tidyr::separate(df, disease, into = c("disease", "age_group"),
                          sep = "\\.\\.")
    df <- dplyr::mutate(df,
                        age_group = gsub("plus", "130",
                                         gsub("-$", "",
                                              gsub("\\.", "-",
                                                   gsub("years|age", "",
                                                        age_group)))))
    out_col <- c(out_col, "age_group")
  }
  df <- dplyr::select(df, date = `Week.Ending.Date`,
                      state_abbr = `Geographic.aggregation`,
                      dplyr::all_of(out_col))
  return(df)
}

column_selection <- function(raw, pathogen = c("COVID", "Influenza", "RSV"),
                             hosp_report = TRUE, hosp_report_unit = "percent",
                             age_group = TRUE) {
  # Select Admissions data
  sel_col <- grep("\\.Admissions", colnames(raw), value = TRUE)
  sel_col <- grep("Change", sel_col, value = TRUE, invert = TRUE)
  # Select only pathogen of interest
  sel_col <- grep(paste(pathogen, collapse = "|"), sel_col, value = TRUE,
                  ignore.case = TRUE)
  # Keep or not reporting information
  sel_col_report <- NULL
  if (hosp_report) {
    sel_col_report <- grep("reporting", sel_col, value = TRUE,
                           ignore.case = TRUE)
    sel_col_report <- grep(hosp_report_unit, sel_col_report, value = TRUE,
                           ignore.case = TRUE)
    sel_col_report <- grep("pediatric|adult", sel_col_report, value = TRUE,
                           ignore.case = TRUE, invert = TRUE)
  }

  sel_col <- grep("reporting", sel_col, value = TRUE, ignore.case = TRUE,
                  invert = TRUE)
  # Keep or not demographic data
  sel_col_demo <- NULL
  if (age_group)
    sel_col_demo <- grep("year|age|75.plus", sel_col, value = TRUE,
                         ignore.case = TRUE)
  sel_col <- grep("year|age|75.plus", sel_col, value = TRUE, ignore.case = TRUE,
                  invert = TRUE)
  # Remove percent data & (adult, pediatric) data
  sel_col <- grep("percent|pediatric|adult", sel_col, value = TRUE,
                  ignore.case = TRUE, invert = TRUE)
  # Output list of selection columns
  col_list <- list(sel_col = sel_col, sel_col_demo = sel_col_demo,
                   sel_col_report = sel_col_report)
  return(col_list)
}

extract_nhsn <- function(cdc_data_ref = "ua7e-t2fy",
                         pathogen = c("COVID", "Influenza", "RSV"),
                         hosp_report = TRUE, hosp_report_unit = "percent",
                         age_group = TRUE) {
  # Load data
  down_link <- paste0("https://data.cdc.gov/api/views/", cdc_data_ref,
                      "/rows.csv?&accessType=DOWNLOAD")
  raw <- read.csv(down_link)

  # Column selection
  list_col <- column_selection(raw, pathogen = pathogen, age_group = age_group,
                               hosp_report = hosp_report)

  # Filter and standardize data
  df <- cdc_nhsn_standardize(raw, list_col$sel_col)
  if (!is.null(list_col$sel_col_demo)) {
    df_demo <- cdc_nhsn_standardize(raw, list_col$sel_col_demo,
                                    pathogen = pathogen, age_group = TRUE)
    df$age_group <- "0-130"
    df <- rbind(df, df_demo)
  }
  if (!is.null(list_col$sel_col_report)) {
    df_report <- cdc_nhsn_standardize(raw, list_col$sel_col_report,
                                      pathogen = pathogen)
    df_report <- dplyr::rename(df_report, report = observation)
    if (!is.null(list_col$sel_col_demo))
      df_report$age_group <- "0-130"
    df <- dplyr::left_join(df, df_report)
  }

  # Output
  return(df)
}
