# Block 5: Vegetation Greenness and Productivity Across Five FLUXNET Towers

**Author:** Ananya Jangandi  
**Course:** Environmental Monitoring and Data Analysis, University of Freiburg

## Research question

Does EVI or NDVI follow GPP through the seasons? Which tower fits best, and when does the relationship break?

## Datasets

- FLUXNET daily data from five towers: US-Bar, JP-Khw, CH-Aws, SN-Nkr and AU-ASM.
- MODIS MOD13Q1 Collection 6.1: NDVI and EVI (250 m, 16-day).
- ERA5-Land: soil moisture layer 2 (0.1-degree resolution).

## Input data

Download the five FLUXNET ZIP files using the FLUXNET Shuttle and place them in `data/raw/`.

Extract daily FLUXNET files:

    mkdir -p data/external/fluxnet_daily
    for f in data/raw/*FLUXNET*.zip; do
        unzip -o "$f" '*_FLUXMET_DD_*.csv' -d data/external/fluxnet_daily
    done

ERA5-Land downloads require CDS API credentials.

## Reproducing the analysis
Run from the project root, in this order:

1. Download ERA5-Land hourly and daily base data:
       python3 scripts/block5/01_era5land.py --student 10

2. Add ERA5-Land soil moisture:
       python3 scripts/block5/09_era5land_swvl2_main.py

   The original script may fail when requesting soil moisture separately through the time-series service. If that happens, the hourly and daily base files have already been created; run the helper script to retrieve and merge soil moisture.

3. Download MODIS data:
       python3 scripts/block5/08_modis_ndvi_evi.py --student 10

4. Join datasets:
       python3 scripts/block5/10_prepare_analysis.py

5. Analyse results and generate figures:
       python3 scripts/block5/11_analyze_results.py

6. Render the report:
       quarto render reports/block5_question.qmd

The HTML report is saved as reports/block5_question.html.

## Software

Python 3, Quarto, and the required Python packages are needed. ERA5-Land retrieval requires `cdsapi`, `xarray`, and `cfgrib`.

## Project files

- `scripts/block5/` — preparation and analysis scripts.
- `data/` — downloaded and processed data (excluded from Git).
- `outputs/figures/` — generated figures.
- `reports/block5_question.qmd` — report source.
- `reports/block5_question.html` — rendered report.
