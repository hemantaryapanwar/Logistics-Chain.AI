"""Load the Kaggle CSV into a legacy-style table (local SQL Server or Azure SQL)."""
import pandas as pd
from sqlalchemy import text

from db import DATABASE, IS_AZURE, PROJECT_ROOT, admin_engine

DATA_PATH = PROJECT_ROOT / "Data" / "Raw" / "dynamic_supply_chain_logistics_dataset.csv"
TABLE_NAME = "TBL_SC_FLEET_HIST_RAW"

# Clean column -> messy 2000s legacy enterprise column
LEGACY_MAPPING = {
    "timestamp": "TS_UTC",
    "vehicle_gps_latitude": "V_LAT",
    "vehicle_gps_longitude": "V_LON",
    "iot_temperature": "IOT_TEMP_VAL_C",
    "cargo_condition_status": "CGO_COND_CD",
    "risk_classification": "RISK_CLS_TXT",
    "delay_probability": "DELAY_PROB_DEC",
    "port_congestion_level": "PRT_CNG_LVL",
    "route_risk_level": "RT_RSK_IDX",
}


def main():
    # 1. Ensure the database exists (on Azure it is created in the portal, free offer applied)
    if not IS_AZURE:
        with admin_engine("master", autocommit=True).connect() as conn:
            conn.execute(text(f"IF DB_ID('{DATABASE}') IS NULL CREATE DATABASE [{DATABASE}]"))

    # 2. Load and reshape
    print(f"Loading CSV from {DATA_PATH}...")
    df = pd.read_csv(DATA_PATH, parse_dates=["timestamp"])
    df_legacy = df[list(LEGACY_MAPPING)].rename(columns=LEGACY_MAPPING)
    df_legacy["SYS_INGEST_FLAG"] = "Y"

    # 3. Ingest
    print(f"Ingesting {len(df_legacy):,} rows into {DATABASE}.dbo.{TABLE_NAME}...")
    df_legacy.to_sql(TABLE_NAME, admin_engine(), schema="dbo", if_exists="replace",
                     index=False, chunksize=2000)
    print("✅ Legacy data ingestion complete!")


if __name__ == "__main__":
    main()
