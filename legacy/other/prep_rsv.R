# Clean environment
rm(list = ls())

# Library
library(dplyr)
library(gh)

## Function --------------------------------------------------------------------

agg_agegroup <- function(df, age_groups, new_age) {
  df_new_age <- dplyr::filter(df, age_group %in% age_groups) %>%
    dplyr::group_by(location, date, target) %>%
    dplyr::summarise(value = sum(value),
                     population = sum(population)) %>%
    dplyr::ungroup() %>%
    dplyr::mutate(age_group = new_age)
  df <- rbind(df, df_new_age)
}

## Download file ---------------------------------------------------------------
tree <- gh::gh(paste0("GET /repos/",
              "midas-network/rsv-scenario-modeling-hub/contents/target-data"))
file <- tree[grepl("rsvnet_hospitalization.csv", purrr::map(tree, "name"))][[1]]
download.file(file$download_url,
              "visualization/data-goldstandard/rsvnet_hospitalization.csv")

## Workflow --------------------------------------------------------------------

rsv_net <- read.csv("visualization/data-goldstandard/rsvnet_hospitalization.csv")

# Recreate required age group
## 0-0.99, 1-4 and 5-64
rsv <- agg_agegroup(rsv_net, c("0-0.49","0.5-0.99"), "0-0.99") %>%
  agg_agegroup(c("1-1.99", "2-4"), "1-4") %>%
  agg_agegroup(c("5-17", "18-49", "50-64"), "5-64")

## Write output
write.csv(rsv, "visualization/data-goldstandard/rsvnet_hospitalization.csv",
          row.names = FALSE)
