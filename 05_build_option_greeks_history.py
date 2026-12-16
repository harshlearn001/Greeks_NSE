"""Import downloaded NSE Option Greeks table CSV files into Parquet history.

Find downloaded tables in data/raw/option_greeks/YYYY-MM-DD named
SYMBOL_EXPIRY_ASOF.csv, for example
NIFTY_15-Dec-2026_11-Dec-2026.csv, then run this script.
"""

import csv
from datetime import datetime

import pandas as pd

from config.settings import GREEKS_MASTER_DIR, GREEKS_RAW_DIR
from utils.logger import logger
from utils.storage import save_parquet_atomic


EXPECTED_HEADERS = [
    "iv",
    "vega",
    "theta",
    "gamma",
    "delta",
    "trade price",
    "strike",
    "trade price",
    "delta",
    "gamma",
    "theta",
    "vega",
    "iv",
]

OUTPUT_COLUMNS = [
    "Symbol",
    "ExpiryDate",
    "SnapshotDate",
    "OptionType",
    "Strike",
    "TradePrice",
    "Delta",
    "Gamma",
    "Theta",
    "Vega",
    "IV",
]


def parse_file_metadata(csv_file):
    try:
        symbol, expiry_text, snapshot_text = csv_file.stem.rsplit("_", 2)
        expiry_date = datetime.strptime(
            expiry_text.title(),
            "%d-%b-%Y",
        ).date()
        snapshot_date = datetime.strptime(
            snapshot_text.title(),
            "%d-%b-%Y",
        ).date()
    except ValueError as exc:
        raise ValueError(
            f"{csv_file.name}: expected filename "
            "SYMBOL_EXPIRY_ASOF.csv, with both dates in DD-MMM-YYYY format"
        ) from exc

    return (
        symbol.upper(),
        expiry_date.isoformat(),
        snapshot_date.isoformat(),
    )


def normalize_header(value):
    return str(value).replace("\ufeff", "").strip().lower()


def find_header_row(raw):
    for row_index, row in raw.iterrows():
        values = [normalize_header(value) for value in row.tolist()]
        non_empty = [
            index for index, value in enumerate(values) if value
        ]

        if not non_empty:
            continue

        first = non_empty[0]
        last = non_empty[-1]
        headers = values[first:last + 1]

        if headers == EXPECTED_HEADERS:
            return row_index, first, last

    raise ValueError(
        "CSV does not contain the expected 13-column Option Greeks header"
    )


def clean_dataframe(raw, symbol, expiry_date, snapshot_date):
    header_row, first_column, last_column = find_header_row(raw)
    rows = raw.iloc[
        header_row + 1:,
        first_column:last_column + 1,
    ].copy()

    if len(rows.columns) != len(EXPECTED_HEADERS):
        raise ValueError(
            f"Expected {len(EXPECTED_HEADERS)} data columns, "
            f"found {len(rows.columns)}"
        )

    rows.columns = [
        "CALL_IV",
        "CALL_VEGA",
        "CALL_THETA",
        "CALL_GAMMA",
        "CALL_DELTA",
        "CALL_TRADE_PRICE",
        "STRIKE",
        "PUT_TRADE_PRICE",
        "PUT_DELTA",
        "PUT_GAMMA",
        "PUT_THETA",
        "PUT_VEGA",
        "PUT_IV",
    ]

    numeric_columns = list(rows.columns)
    for column in numeric_columns:
        rows[column] = (
            rows[column]
            .astype(str)
            .str.strip()
            .str.replace(",", "", regex=False)
            .replace({"-": pd.NA, "": pd.NA})
        )
        rows[column] = pd.to_numeric(rows[column], errors="coerce")

    rows = rows.dropna(subset=["STRIKE"])
    if rows.empty:
        raise ValueError("CSV contains no rows with a valid strike price")

    calls = pd.DataFrame(
        {
            "OptionType": "CALL",
            "Strike": rows["STRIKE"],
            "TradePrice": rows["CALL_TRADE_PRICE"],
            "Delta": rows["CALL_DELTA"],
            "Gamma": rows["CALL_GAMMA"],
            "Theta": rows["CALL_THETA"],
            "Vega": rows["CALL_VEGA"],
            "IV": rows["CALL_IV"],
        }
    )
    puts = pd.DataFrame(
        {
            "OptionType": "PUT",
            "Strike": rows["STRIKE"],
            "TradePrice": rows["PUT_TRADE_PRICE"],
            "Delta": rows["PUT_DELTA"],
            "Gamma": rows["PUT_GAMMA"],
            "Theta": rows["PUT_THETA"],
            "Vega": rows["PUT_VEGA"],
            "IV": rows["PUT_IV"],
        }
    )

    result = pd.concat([calls, puts], ignore_index=True)
    result.insert(0, "Symbol", symbol)
    result.insert(1, "ExpiryDate", expiry_date)
    result.insert(2, "SnapshotDate", snapshot_date)
    return result[OUTPUT_COLUMNS]


def append_history(symbol, dataframe):
    output_file = GREEKS_MASTER_DIR / f"{symbol}.parquet"

    if output_file.exists():
        previous = pd.read_parquet(output_file)
        dataframe = pd.concat([previous, dataframe], ignore_index=True)

    dataframe = dataframe.drop_duplicates(
        subset=["SnapshotDate", "ExpiryDate", "OptionType", "Strike"],
        keep="last",
    )
    save_parquet_atomic(dataframe, output_file)


def read_csv_rows(csv_file):
    with csv_file.open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))

    if not rows:
        raise ValueError("CSV file is empty")

    width = max(len(row) for row in rows)
    padded_rows = [
        row + [""] * (width - len(row))
        for row in rows
    ]
    return pd.DataFrame(padded_rows, dtype=str)


def main():
    csv_files = sorted(GREEKS_RAW_DIR.rglob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(
            f"No Greeks CSV files found in {GREEKS_RAW_DIR}. "
            "Run 04_download_option_greeks_table.py first; expected filename "
            "SYMBOL_EXPIRY_ASOF.csv, using the expiry and As On dates."
        )

    failures = []

    logger.write("=" * 60)
    logger.write("OPTION GREEKS CSV IMPORT STARTED")
    logger.write(f"CSV Files : {len(csv_files)}")

    for csv_file in csv_files:
        try:
            symbol, expiry_date, snapshot_date = parse_file_metadata(csv_file)
            raw = read_csv_rows(csv_file)
            dataframe = clean_dataframe(
                raw,
                symbol,
                expiry_date,
                snapshot_date,
            )
            append_history(symbol, dataframe)
            logger.write(
                f"[OK] {csv_file.name} : {len(dataframe)} rows"
            )
        except Exception as exc:
            failures.append((csv_file.name, exc))
            logger.write(f"[FAILED] {csv_file.name} : {exc}")

    logger.write(f"Failed : {len(failures)}")
    logger.write("OPTION GREEKS CSV IMPORT FINISHED")
    logger.write("=" * 60)

    if failures:
        raise RuntimeError(
            f"Failed to import {len(failures)} of {len(csv_files)} CSV files"
        )


if __name__ == "__main__":
    main()
