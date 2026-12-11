
"""11_analyze_results.py

Analyse the joined MODIS, FLUXNET and ERA5-Land data.
Create the Block 5 figures and summary tables.

Environmental Monitoring and Data Analysis — Block 5
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "data/processed/block5_joined_16day.csv"
ERA5_DIR = ROOT / "data/external/era5land"
OUTPUT_DIR = ROOT / "outputs/figures"
TABLE_DIR = ROOT / "data/processed"

SITES = ["US-Bar", "JP-Khw", "CH-Aws", "SN-Nkr", "AU-ASM"]


def load_data():
    if not INPUT.exists():
        raise FileNotFoundError(f"Missing input: {INPUT}")

    df = pd.read_csv(INPUT)
    df["date"] = pd.to_datetime(df["date"])
    return df


def standardized(series):
    """Standardize a series for visual comparison."""
    sd = series.std()

    if pd.isna(sd) or sd == 0:
        return pd.Series(float("nan"), index=series.index)

    return (series - series.mean()) / sd


def make_seasonal_figure(df):
    """Plot standardized seasonal changes for each tower."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(
        nrows=5,
        ncols=1,
        figsize=(12, 17),
        sharex=False,
    )

    for ax, site in zip(axes, SITES):
        site_data = (
            df[df["site_id"] == site]
            .sort_values("date")
            .copy()
        )

        if site_data.empty:
            ax.set_title(f"{site}: no observations")
            continue

        for variable, label in [
            ("ndvi", "NDVI"),
            ("evi", "EVI"),
            ("gpp_mean", "GPP"),
            ("swvl2_mean", "Soil moisture (7–28 cm)"),
        ]:
            site_data[f"{variable}_z"] = standardized(
                site_data[variable]
            )

            ax.plot(
                site_data["date"],
                site_data[f"{variable}_z"],
                marker="o",
                markersize=3,
                linewidth=1.3,
                label=label,
            )

        ax.axhline(0, linewidth=0.7, linestyle="--")
        ax.set_title(site)
        ax.set_ylabel("Standardized anomaly\n(z-score; unitless)")
        ax.grid(True, alpha=0.25)
        ax.legend(loc="best", ncol=2)

    axes[-1].set_xlabel("Date")

    fig.suptitle(
        "Seasonal patterns of vegetation indices, GPP and soil moisture",
        fontsize=14,
    )
    fig.tight_layout()

    path = OUTPUT_DIR / "block5_seasonal_patterns.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)

    print("Saved figure:", path.relative_to(ROOT))


def make_correlation_table(df):
    """Calculate Spearman correlations and sample sizes by tower."""
    rows = []

    for site in SITES:
        group = df[df["site_id"] == site]

        for index in ["ndvi", "evi"]:
            paired = group[[index, "gpp_mean"]].dropna()
            n = len(paired)

            if n >= 3:
                correlation = paired[index].rank().corr(
                    paired["gpp_mean"].rank()
                )
            else:
                correlation = float("nan")

            rows.append({
                "site_id": site,
                "vegetation_index": index.upper(),
                "spearman_rho": correlation,
                "n": n,
            })

    result = pd.DataFrame(rows)

    path = TABLE_DIR / "block5_correlations.csv"
    result.to_csv(path, index=False)

    print("\nSPEARMAN CORRELATIONS")
    print(result.round(3).to_string(index=False))
    print("\nSaved table:", path.relative_to(ROOT))

    valid = result.dropna(subset=["spearman_rho"])

    if not valid.empty:
        best = valid.loc[valid["spearman_rho"].idxmax()]
        print(
            "\nHighest positive correlation:",
            f"{best['vegetation_index']} at {best['site_id']}",
            f"(rho={best['spearman_rho']:.3f}, n={int(best['n'])})",
        )

    return result


def make_dataset_summary(df):
    """Summarize MODIS and ERA5-Land coverage at every tower."""
    rows = []

    for site in SITES:
        group = df[df["site_id"] == site].copy()

        era_path = ERA5_DIR / f"{site}_era5land_daily.csv"
        era = pd.read_csv(era_path)
        era["date"] = pd.to_datetime(era["date"])

        valid_era = era[era["swvl2"].notna()]

        rows.append({
            "site_id": site,
            "MODIS_resolution": "250 m",
            "MODIS_time_step": "16 days",
            "MODIS_composites": len(group),
            "MODIS_first_date": group["date"].min().date(),
            "MODIS_last_date": group["date"].max().date(),
            "MODIS_mean_good_pixels": round(
                group["n_good_pixels"].mean(), 1
            ),
            "ERA5_Land_resolution": "0.1 degrees (~9 km)",
            "ERA5_time_step": "Daily (aggregated from hourly)",
            "ERA5_valid_daily_values": len(valid_era),
            "ERA5_first_date": valid_era["date"].min().date(),
            "ERA5_last_date": valid_era["date"].max().date(),
        })

    result = pd.DataFrame(rows)
    path = TABLE_DIR / "block5_dataset_summary.csv"
    result.to_csv(path, index=False)

    print("\nADDITIONAL DATASET SUMMARY")
    print(result.to_string(index=False))
    print("\nSaved table:", path.relative_to(ROOT))


def main():
    df = load_data()

    make_seasonal_figure(df)
    make_correlation_table(df)
    make_dataset_summary(df)

    print("\nAnalysis outputs created.")


if __name__ == "__main__":
    main()
