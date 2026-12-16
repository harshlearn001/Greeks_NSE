from datetime import datetime

import pandas as pd

from config.settings import (
    MASTER_DIR,
    OPTION_CHAIN_MASTER_DIR,
    OPTION_CHAIN_RAW_DIR,
    RAW_DIR,
)
from utils.logger import logger
from utils.storage import save_parquet_atomic


# --------------------------------------------------
# Today's Folder
# --------------------------------------------------

TODAY = datetime.now().strftime("%Y-%m-%d")
RAW_FOLDERS = [
    OPTION_CHAIN_RAW_DIR / TODAY,
    RAW_DIR / TODAY,
]


# --------------------------------------------------
# Clean DataFrame
# --------------------------------------------------

def clean_dataframe(df, symbol):

    # Remove empty first and last columns
    df = df.drop(
        columns=["Unnamed: 0", "Unnamed: 22"],
        errors="ignore"
    )

    # Validate schema
    if len(df.columns) != 21:
        raise ValueError(
            f"{symbol}: Expected 21 columns, got {len(df.columns)}"
        )

    # Rename columns
    df.columns = [
        "CALL_OI",
        "CALL_CHNG_OI",
        "CALL_VOLUME",
        "CALL_IV",
        "CALL_LTP",
        "CALL_CHNG",
        "CALL_BID_QTY",
        "CALL_BID",
        "CALL_ASK",
        "CALL_ASK_QTY",
        "STRIKE",
        "PUT_BID_QTY",
        "PUT_BID",
        "PUT_ASK",
        "PUT_ASK_QTY",
        "PUT_CHNG",
        "PUT_LTP",
        "PUT_IV",
        "PUT_VOLUME",
        "PUT_CHNG_OI",
        "PUT_OI",
    ]

    # Strip whitespace
    df.columns = [c.strip() for c in df.columns]

    # Metadata
    df["Symbol"] = symbol
    df["SnapshotDate"] = TODAY

    return df


# --------------------------------------------------
# Convert Numeric Columns
# --------------------------------------------------

def convert_numeric_columns(df):

    int_columns = [
        "CALL_OI",
        "CALL_CHNG_OI",
        "CALL_VOLUME",
        "CALL_BID_QTY",
        "CALL_ASK_QTY",
        "PUT_BID_QTY",
        "PUT_ASK_QTY",
        "PUT_VOLUME",
        "PUT_CHNG_OI",
        "PUT_OI",
    ]

    float_columns = [
        "CALL_IV",
        "CALL_LTP",
        "CALL_CHNG",
        "CALL_BID",
        "CALL_ASK",
        "STRIKE",
        "PUT_BID",
        "PUT_ASK",
        "PUT_CHNG",
        "PUT_LTP",
        "PUT_IV",
    ]

    numeric_columns = int_columns + float_columns

    # Remove commas and convert "-" to NaN
    for col in numeric_columns:

        df[col] = (
            df[col]
            .astype(str)
            .str.replace(",", "", regex=False)
            .replace("-", pd.NA)
            .replace("", pd.NA)
        )

    # Integer columns
    for col in int_columns:

        df[col] = (
            pd.to_numeric(
                df[col],
                errors="coerce"
            )
            .astype("Int64")
        )

    # Float columns
    for col in float_columns:

        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    return df


# --------------------------------------------------
# Append History
# --------------------------------------------------

def append_history(symbol, df):

    outfile = OPTION_CHAIN_MASTER_DIR / f"{symbol}.parquet"
    legacy_outfile = MASTER_DIR / f"{symbol}.parquet"
    previous_file = outfile if outfile.exists() else legacy_outfile

    if previous_file.exists():
        old = pd.read_parquet(previous_file)
        df = pd.concat(
            [old, df],
            ignore_index=True
        )

    df = df.drop_duplicates(
        subset=["Symbol", "SnapshotDate", "STRIKE"],
        keep="last",
    )

    save_parquet_atomic(df, outfile)


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():

    logger.write("=" * 60)
    logger.write("OPTION CHAIN HISTORY BUILD STARTED")
    logger.write("=" * 60)

    files_by_name = {}
    for folder in RAW_FOLDERS:
        for csv_file in folder.glob("*.csv"):
            files_by_name.setdefault(csv_file.name, csv_file)
    files = sorted(files_by_name.values())

    logger.write(f"CSV Files : {len(files)}")

    if not files:
        raise FileNotFoundError(
            f"No Option Chain CSV files found for {TODAY} in "
            f"{', '.join(str(folder) for folder in RAW_FOLDERS)}"
        )

    success = 0
    failed = 0

    for csv_file in files:

        try:

            symbol = csv_file.stem

            logger.write(f"Processing {symbol}")

            # Skip NSE banner row:
            # CALLS,,PUTS
            df = pd.read_csv(
                csv_file,
                skiprows=1
            )

            df = clean_dataframe(
                df,
                symbol
            )

            df = convert_numeric_columns(df)

            append_history(
                symbol,
                df
            )

            success += 1

            logger.write(f"[OK] {symbol}")

        except Exception as exc:

            failed += 1

            logger.write(
                f"[FAILED] {symbol} : {exc}"
            )

    logger.write("=" * 60)
    logger.write(f"Processed : {success}")
    logger.write(f"Failed    : {failed}")
    logger.write("OPTION CHAIN HISTORY UPDATED")
    logger.write("=" * 60)

    if failed:
        raise RuntimeError(
            f"Option Chain history build failed for {failed} files"
        )


if __name__ == "__main__":
    main()