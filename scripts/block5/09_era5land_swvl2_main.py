"""Download ERA5-Land layer-2 soil moisture for the five Block 5 towers.

Uses the main reanalysis-era5-land dataset rather than the experimental
time-series service. Downloads the final year for each tower, extracts
the nearest 0.1-degree grid cell, and merges swvl2 into existing files.
"""

import calendar
import zipfile
from pathlib import Path

import cdsapi
import numpy as np
import pandas as pd
import xarray as xr


BASE = Path("data/external/era5land")
GRIB_DIR = BASE / "swvl2_main_grib"
GRIB_DIR.mkdir(parents=True, exist_ok=True)

# Final available year in each tower's existing ERA5-Land record.
SITES = {
    "US-Bar": {
        "year": 2023,
        "lat": 44.06460,
        "lon": -71.288100,
        "area": [44.2, -71.4, 44.0, -71.2],
    },
    "JP-Khw": {
        "year": 2021,
        "lat": 33.13658,
        "lon": 130.708340,
        "area": [33.2, 130.6, 33.0, 130.8],
    },
    "CH-Aws": {
        "year": 2024,
        "lat": 46.58311,
        "lon": 9.790639,
        "area": [46.7, 9.7, 46.5, 9.9],
    },
    "SN-Nkr": {
        "year": 2024,
        "lat": 14.49581,
        "lon": -16.453570,
        "area": [14.6, -16.6, 14.4, -16.3],
    },
    "AU-ASM": {
        "year": 2025,
        "lat": -22.28300,
        "lon": 133.249000,
        "area": [-22.1, 133.1, -22.4, 133.4],
    },
}


def download_month(client, site_id, info, month):
    year = info["year"]
    target = GRIB_DIR / f"{site_id}_swvl2_{year}_{month:02d}.grib"

    if target.exists() and target.stat().st_size > 0:
        print(f"  Already downloaded: {target.name}")
        return target

    days = [
        f"{day:02d}"
        for day in range(1, calendar.monthrange(year, month)[1] + 1)
    ]

    request = {
        "variable": ["volumetric_soil_water_layer_2"],
        "year": [str(year)],
        "month": [f"{month:02d}"],
        "day": days,
        "time": [f"{hour:02d}:00" for hour in range(24)],
        "area": info["area"],
        "data_format": "grib",
        "download_format": "unarchived",
    }

    print(f"  Downloading {year}-{month:02d} ...")
    client.retrieve("reanalysis-era5-land", request, str(target))

    if not target.exists() or target.stat().st_size == 0:
        raise RuntimeError(f"Download produced no file: {target}")

    print(f"  Saved {target.name} ({target.stat().st_size:,} bytes)")
    return target


def extract_site(site_id, info):
    frames = []

    for month in range(1, 13):
        grib_path = GRIB_DIR / (
            f"{site_id}_swvl2_{info['year']}_{month:02d}.grib"
        )

        if not grib_path.exists():
            raise FileNotFoundError(
                f"Missing monthly GRIB file: {grib_path}"
            )

        ds = xr.open_dataset(grib_path, engine="cfgrib")

        try:
            if "swvl2" not in ds.data_vars:
                raise ValueError(f"swvl2 not found in {grib_path}")

            point = ds["swvl2"].sel(
                latitude=info["lat"],
                longitude=info["lon"],
                method="nearest",
            )

            frame = pd.DataFrame({
                "valid_time": pd.to_datetime(point["valid_time"].values),
                "swvl2": np.asarray(point.values).reshape(-1),
            })

            frames.append(frame)

            print(
                f"  {grib_path.name}: grid cell "
                f"{float(point.latitude):.1f}, "
                f"{float(point.longitude):.1f}; "
                f"{len(frame)} hours"
            )
        finally:
            ds.close()

    soil = pd.concat(frames, ignore_index=True)
    soil = soil.drop_duplicates(subset="valid_time")
    soil = soil.sort_values("valid_time")

    soil["swvl2"] = soil["swvl2"].replace(-9999, np.nan)

    expected = 365 * 24 + (
        24 if calendar.isleap(info["year"]) else 0
    )

    if len(soil) != expected:
        raise ValueError(
            f"{site_id}: expected {expected} hourly values, "
            f"but extracted {len(soil)}."
        )

    output = BASE / f"{site_id}_swvl2_main_hourly.csv"
    soil.to_csv(output, index=False)

    print(
        f"  Extracted {len(soil)} hours; "
        f"{soil['swvl2'].notna().sum()} valid values."
    )
    return soil


def merge_site(site_id, info, soil):
    hourly_path = BASE / f"{site_id}_era5land_hourly.csv"
    daily_path = BASE / f"{site_id}_era5land_daily.csv"

    if not hourly_path.exists() or not daily_path.exists():
        raise FileNotFoundError(
            f"Existing ERA5-Land files missing for {site_id}."
        )

    hourly = pd.read_csv(hourly_path)
    hourly["valid_time"] = pd.to_datetime(
        hourly["valid_time"], errors="coerce"
    )

    # Replace any earlier test swvl2 column with the consistent main-dataset
    # values for the requested year.
    hourly = hourly.drop(columns=["swvl2"], errors="ignore")
    hourly = hourly.merge(soil, on="valid_time", how="left")

    hourly.to_csv(hourly_path, index=False)

    # Daily mean from the extracted hourly soil-moisture values.
    daily_soil = soil.copy()
    daily_soil["date"] = daily_soil["valid_time"].dt.strftime("%Y-%m-%d")
    daily_soil = (
        daily_soil.groupby("date", as_index=False)["swvl2"]
        .mean()
    )

    daily = pd.read_csv(daily_path)
    daily["date"] = pd.to_datetime(
        daily["date"], errors="coerce"
    ).dt.strftime("%Y-%m-%d")

    daily = daily.drop(columns=["swvl2"], errors="ignore")
    daily = daily.merge(daily_soil, on="date", how="left")
    daily.to_csv(daily_path, index=False)

    valid_hourly = int(hourly["swvl2"].notna().sum())
    valid_daily = int(daily["swvl2"].notna().sum())

    print(f"  Updated {hourly_path.name}")
    print(f"  Updated {daily_path.name}")
    print(f"  Valid swvl2 values: {valid_hourly} hourly, "
          f"{valid_daily} daily")


def main():
    client = cdsapi.Client()

    for site_id, info in SITES.items():
        print(f"\n========== {site_id} ({info['year']}) ==========")

        for month in range(1, 13):
            download_month(client, site_id, info, month)

        soil = extract_site(site_id, info)
        merge_site(site_id, info, soil)

    print("\nAll five towers processed successfully.")


if __name__ == "__main__":
    main()
