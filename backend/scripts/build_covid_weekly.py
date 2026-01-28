import os
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IN_PATH = os.path.join(ROOT, "data", "standardized", "state_wise_daily.csv")
OUT_PATH = os.path.join(ROOT, "data", "standardized", "covid_weekly.csv")

def main():
    if not os.path.exists(IN_PATH):
        raise FileNotFoundError(f"Input not found: {IN_PATH}")

    df = pd.read_csv(IN_PATH)

    # Use Date_YMD because it's already ISO formatted
    df["Date_YMD"] = pd.to_datetime(df["Date_YMD"], errors="coerce")
    df = df.dropna(subset=["Date_YMD"])

    # Keep only Confirmed daily counts
    df["Status"] = df["Status"].astype(str)
    df = df[df["Status"].str.casefold() == "confirmed"].copy()

    # Melt state columns to long format
    id_vars = ["Date_YMD", "Status"]
    value_vars = [c for c in df.columns if c not in ["Date", "Date_YMD", "Status"]]
    long = df.melt(
        id_vars=["Date_YMD"],
        value_vars=value_vars,
        var_name="state",
        value_name="cases"
    )

    long["cases"] = pd.to_numeric(long["cases"], errors="coerce").fillna(0).astype(int)

    # week_start = Monday of that week
    long["week_start"] = long["Date_YMD"] - pd.to_timedelta(long["Date_YMD"].dt.weekday, unit="D")

    weekly = (
        long.groupby(["state", "week_start"], as_index=False)["cases"]
        .sum()
        .sort_values(["state", "week_start"])
        .reset_index(drop=True)
    )

    # Unified schema expected by backend
    weekly["disease"] = "covid"
    weekly["district"] = ""
    weekly = weekly[["disease", "state", "district", "week_start", "cases"]]
    weekly["week_start"] = weekly["week_start"].dt.date.astype(str)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    weekly.to_csv(OUT_PATH, index=False)

    print("OK")
    print("Wrote:", OUT_PATH)
    print("Rows:", len(weekly))
    print("States:", weekly["state"].nunique())
    print(weekly.head(10).to_string(index=False))

if __name__ == "__main__":
    main()
