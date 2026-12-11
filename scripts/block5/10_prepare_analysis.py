
"""10_prepare_analysis.py

Prepare the joined MODIS, FLUXNET and ERA5-Land dataset
at the MODIS 16-day composite time step.

Environmental Monitoring and Data Analysis — Block 5
"""

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]

FLUXNET_DIR = ROOT / "data/external/fluxnet_daily"
ERA5_DIR = ROOT / "data/external/era5land"
MODIS_FILE = ROOT / "data/external/modis/modis_vi_my_sites.csv"

OUTPUT_DIR = ROOT / "data/processed"
OUTPUT_FILE = OUTPUT_DIR / "block5_joined_16day.csv"

# One matching calendar year per tower, based on the available
# ERA5-Land soil-moisture data.
SITE_YEARS = {
    "US-Bar": 2023,
    "JP-Khw": 2021,
    "CH-Aws": 2024,
    "SN-Nkr": 2024,
    "AU-ASM": 2025,
}

MIN_VALID_DAYS = 8


def load_fluxnet(site, year):
    """Read daily FLUXNET GPP for one tower and year."""
    matches = list(FLUXNET_DIR.glob(f"*{site}*FLUXMET_DD*.csv"))

    if len(matches) != 1:
        raise FileNotFoundError(
            f"Expected one daily FLUXNET file for {site}; found {len(matches)}"
        )

    df = pd.read_csv(
        matches[0],
        usecols=["TIMESTAMP", "GPP_NT_CUT_USTAR50"],
    )

    df["date"] = pd.to_datetime(
        df["TIMESTAMP"].astype(str),
        format="%Y%m%d",
        errors="coerce",
    )

    df["gpp"] = pd.to_numeric(
        df["GPP_NT_CUT_USTAR50"], errors="coerce"
    ).replace(-9999, float("nan"))

    return df.loc[
        df["date"].dt.year == year, ["date", "gpp"]
    ].copy()


def load_era5(site, year):
    """Read daily ERA5-Land soil moisture for one tower and year."""
    path = ERA5_DIR / f"{site}_era5land_daily.csv"

    if not path.exists():
        raise FileNotFoundError(f"Missing ERA5-Land file: {path}")

    df = pd.read_csv(path)

    if "swvl2" not in df.columns:
        raise ValueError(f"swvl2 column missing in {path.name}")

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["swvl2"] = pd.to_numeric(df["swvl2"], errors="coerce")
    df["swvl2"] = df["swvl2"].replace(-9999, float("nan"))

    return df.loc[
        df["date"].dt.year == year, ["date", "swvl2"]
    ].copy()


def aggregate_period(daily, start, end, variable):
    """Calculate a period mean if enough daily observations are valid."""
    period = daily.loc[
        daily["date"].between(start, end), variable
    ].dropna()

    if len(period) < MIN_VALID_DAYS:
        return float("nan"), len(period)

    return period.mean(), len(period)


def main():
    if not MODIS_FILE.exists():
        raise FileNotFoundError(f"Missing MODIS file: {MODIS_FILE}")

    modis = pd.read_csv(MODIS_FILE)
    modis["date"] = pd.to_datetime(modis["date"], errors="coerce")

    required = {"site_id", "date", "ndvi", "evi"}
    missing = required.difference(modis.columns)

    if missing:
        raise ValueError(f"Missing MODIS columns: {sorted(missing)}")

    results = []

    for site, year in SITE_YEARS.items():
        print(f"Processing {site} ({year})...")

        flux = load_fluxnet(site, year)
        era = load_era5(site, year)

        site_modis = modis.loc[
            (modis["site_id"] == site)
            & (modis["date"].dt.year == year)
        ].copy()

        site_modis = site_modis.sort_values("date")

        if site_modis.empty:
            print(f"  WARNING: no MODIS observations for {site} in {year}")
            continue

        for _, observation in site_modis.iterrows():
            start = observation["date"]
            end = min(
                start + pd.Timedelta(days=15),
                pd.Timestamp(year=year, month=12, day=31),
            )

            gpp_mean, gpp_n = aggregate_period(
                flux, start, end, "gpp"
            )
            swvl2_mean, swvl2_n = aggregate_period(
                era, start, end, "swvl2"
            )

            results.append({
                "site_id": site,
                "date": start,
                "period_end": end,
                "ndvi": observation["ndvi"],
                "evi": observation["evi"],
                "n_good_pixels": observation.get("n_good_pixels", float("nan")),
                "gpp_mean": gpp_mean,
                "gpp_n_days": gpp_n,
                "swvl2_mean": swvl2_mean,
                "swvl2_n_days": swvl2_n,
            })

    output = pd.DataFrame(results)

    if output.empty:
        raise ValueError("No matching MODIS observations were found.")

    output = output.sort_values(["site_id", "date"])
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output.to_csv(OUTPUT_FILE, index=False, na_rep="")

    print("\nSaved:", OUTPUT_FILE.relative_to(ROOT))
    print("Total composite rows:", len(output))
    print("\nRows and valid values by tower:")

    for site, group in output.groupby("site_id"):
        print(
            f"{site}: {len(group)} composites | "
            f"GPP valid: {group['gpp_mean'].notna().sum()} | "
            f"soil moisture valid: {group['swvl2_mean'].notna().sum()}"
        )


if __name__ == "__main__":
    main()
