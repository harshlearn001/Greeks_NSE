"""Download NSE Option Greeks tables as screenshot-shaped CSV files."""

import argparse
import csv
import re
import time
from datetime import datetime

from config.settings import (
    GREEKS_RAW_DIR,
    OPTION_GREEKS_URL,
    PAGE_TIMEOUT,
    RETRY_COUNT,
    WAIT_AFTER_SELECT,
    WAIT_BETWEEN_DOWNLOAD,
)
from utils.browser import Browser
from utils.logger import logger


TABLE_HEADERS = [
    "IV",
    "VEGA",
    "THETA",
    "GAMMA",
    "DELTA",
    "Trade Price",
    "Strike",
    "Trade Price",
    "DELTA",
    "GAMMA",
    "THETA",
    "VEGA",
    "IV",
]


def get_options(dropdown):
    return dropdown.locator("option").evaluate_all(
        """
        options => options
            .filter(option => option.value && !option.disabled)
            .map(option => ({
                value: option.value.trim(),
                text: option.textContent.trim()
            }))
        """
    )


def select_symbol(page, symbol):
    dropdowns = page.locator("select")
    if dropdowns.count() != 4:
        raise RuntimeError(
            f"Expected 4 Option Greeks filters, found {dropdowns.count()}"
        )

    for dropdown_index in (0, 1):
        dropdown = dropdowns.nth(dropdown_index)
        option = next(
            (
                option
                for option in get_options(dropdown)
                if option["value"].casefold() == symbol.casefold()
                or option["text"].casefold() == symbol.casefold()
            ),
            None,
        )
        if option is not None:
            if dropdown.input_value() != option["value"]:
                with page.expect_response(
                    lambda response: (
                        "getOptionGreekSymbolFilter" in response.url
                    ),
                    timeout=PAGE_TIMEOUT,
                ) as response_info:
                    dropdown.select_option(option["value"])
                response = response_info.value
                if not response.ok:
                    raise RuntimeError(
                        f"NSE symbol selection failed for {symbol}: "
                        f"HTTP {response.status}"
                    )
                page.wait_for_timeout(100)
            if dropdown.input_value() != option["value"]:
                raise RuntimeError(f"NSE did not select symbol {symbol}")
            return dropdown.input_value()

    raise ValueError(f"{symbol} is not available on the Option Greeks page")


def get_symbol_lists(page):
    dropdowns = page.locator("select")
    if dropdowns.count() != 4:
        raise RuntimeError(
            f"Expected 4 Option Greeks filters, found {dropdowns.count()}"
        )

    return (
        [option["value"] for option in get_options(dropdowns.nth(0))],
        [option["value"] for option in get_options(dropdowns.nth(1))],
    )


def combine_symbols(index_symbols, equity_symbols):
    return list(dict.fromkeys([*index_symbols, *equity_symbols]))


def select_expiry(page, requested_expiry):
    dropdown = page.locator("select").nth(2)
    options = get_options(dropdown)
    if not options:
        raise RuntimeError("No expiry dates are available for this symbol")

    selected_value = dropdown.input_value()
    if requested_expiry:
        requested = requested_expiry.strip().casefold()
        option = next(
            (
                option
                for option in options
                if requested in (
                    option["value"].casefold(),
                    option["text"].casefold(),
                )
            ),
            None,
        )
        if option is None:
            available = ", ".join(item["text"] for item in options[:10])
            raise ValueError(
                f"Expiry {requested_expiry!r} is unavailable. "
                f"Available expiries include: {available}"
            )
    else:
        option = next(
            (
                item for item in options
                if item["value"] == selected_value
            ),
            options[0],
        )

    if dropdown.input_value() != option["value"]:
        dropdown.select_option(option["value"])
    if dropdown.input_value() != option["value"]:
        raise RuntimeError(f"NSE did not select expiry {option['text']}")
    return option["text"]


def read_table_rows(page):
    table = page.locator("table")
    table.wait_for(state="visible")
    table_rows = table.locator("tbody tr").evaluate_all(
        """
        rows => rows.map(row =>
            Array.from(row.querySelectorAll("td"))
                .map(cell => cell.innerText.trim())
        )
        """
    )

    if not table_rows:
        raise ValueError("The Option Greeks page contains no table rows")

    for row in table_rows:
        if len(row) != len(TABLE_HEADERS):
            raise ValueError(
                f"Expected {len(TABLE_HEADERS)} cells in a Greeks row, "
                f"found {len(row)}"
            )
        try:
            float(row[6].replace(",", ""))
        except ValueError as exc:
            raise ValueError(
                f"Invalid strike value in rendered table: {row[6]!r}"
            ) from exc

    return table_rows


def read_asof_date(page):
    page_text = page.locator("main").inner_text()
    match = re.search(
        r"As on\s*:\s*(\d{2}-[A-Za-z]{3}-\d{4}(?:\s+\d{2}:\d{2}:\d{2})?)",
        page_text,
    )
    if match is None:
        raise ValueError("The Option Greeks page is missing its As on timestamp")
    return parse_nse_date(match.group(1))


def verify_displayed_symbol(page, symbol):
    page_text = page.locator("main").inner_text()
    match = re.search(
        r"Underlying (?:Index|Symbol)\s*:\s*([^\s]+)",
        page_text,
    )
    if match is None or match.group(1).casefold() != symbol.casefold():
        displayed = match.group(1) if match is not None else "unavailable"
        raise RuntimeError(
            f"Expected {symbol} table, but NSE displays {displayed}"
        )


def build_csv_rows(table_rows):
    rows = [
        ["Calls", "", "", "", "", "", "", "Puts", "", "", "", "", ""],
        TABLE_HEADERS,
    ]

    rows.extend([[cell.strip() for cell in row] for row in table_rows])

    return rows


def parse_nse_date(value):
    match = re.match(r"(\d{2}-[A-Za-z]{3}-\d{4})", value.strip())
    if match is None:
        raise ValueError(f"Unrecognized NSE date: {value!r}")
    return datetime.strptime(match.group(1).title(), "%d-%b-%Y").date()


def save_table_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.tmp")

    try:
        with temporary_path.open("w", encoding="utf-8", newline="") as file:
            csv.writer(file).writerows(rows)
        temporary_path.replace(path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def download_selected_table(page, symbol, requested_expiry=None):
    selected_symbol = select_symbol(page, symbol)
    expiry_label = select_expiry(page, requested_expiry)
    refresh_button = page.locator('button[title="Refresh Table Data"]')
    if refresh_button.count() != 1:
        raise RuntimeError("NSE Option Greeks refresh button was not found")
    with page.expect_response(
        lambda response: "functionName=getOptionGreekTableData"
        in response.url,
        timeout=PAGE_TIMEOUT,
    ) as response_info:
        refresh_button.click()
    response = response_info.value
    if not response.ok:
        raise RuntimeError(
            f"NSE table refresh failed for {selected_symbol}: "
            f"HTTP {response.status}"
        )
    page.wait_for_timeout(100)
    verify_displayed_symbol(page, selected_symbol)
    table_rows = read_table_rows(page)
    snapshot_date = read_asof_date(page)
    expiry_date = parse_nse_date(expiry_label)
    output_file = (
        GREEKS_RAW_DIR
        / snapshot_date.isoformat()
        / (
            f"{selected_symbol}_{expiry_date.strftime('%d-%b-%Y')}_"
            f"{snapshot_date.strftime('%d-%b-%Y')}.csv"
        )
    )
    rows = build_csv_rows(table_rows)
    save_table_csv(output_file, rows)

    logger.write(
        f"Saved {len(rows) - 2} strikes for {selected_symbol} "
        f"expiring {expiry_label}, as of {snapshot_date.isoformat()}"
    )
    logger.write(f"CSV : {output_file}")
    return output_file


def download_table(symbol, requested_expiry=None):
    with Browser(OPTION_GREEKS_URL) as page:
        return download_selected_table(page, symbol, requested_expiry)


def download_all_tables():
    with Browser(OPTION_GREEKS_URL) as page:
        index_symbols, equity_symbols = get_symbol_lists(page)
        symbols = combine_symbols(index_symbols, equity_symbols)
        if not symbols:
            raise RuntimeError(
                "The NSE Option Greeks page returned no derivative symbols"
            )

        logger.write(
            f"Found {len(index_symbols)} index and "
            f"{len(equity_symbols)} equity derivative symbols"
        )
        failed_symbols = []
        for position, symbol in enumerate(symbols, start=1):
            logger.write(f"[{position}/{len(symbols)}] Downloading {symbol}")
            for attempt in range(1, RETRY_COUNT + 1):
                try:
                    download_selected_table(page, symbol)
                    break
                except Exception as exc:
                    logger.write(
                        f"[WARN] {symbol} attempt {attempt}/{RETRY_COUNT} "
                        f"failed: {exc}"
                    )
                    if attempt == RETRY_COUNT:
                        failed_symbols.append(symbol)
                    else:
                        page.wait_for_timeout(WAIT_AFTER_SELECT)
            if position < len(symbols):
                time.sleep(WAIT_BETWEEN_DOWNLOAD)

    if failed_symbols:
        sample = ", ".join(failed_symbols[:10])
        remaining = len(failed_symbols) - min(len(failed_symbols), 10)
        suffix = f" and {remaining} more" if remaining else ""
        raise RuntimeError(
            f"Failed to download {len(failed_symbols)} of {len(symbols)} "
            f"symbols: {sample}{suffix}. Successful CSVs were retained."
        )

    logger.write(f"Downloaded all {len(symbols)} derivative symbols")


def main():
    parser = argparse.ArgumentParser(
        description="Download NSE Option Greeks tables."
    )
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument(
        "--symbol",
        help="Download one NSE index or equity symbol",
    )
    scope.add_argument(
        "--all-symbols",
        action="store_true",
        help="Download every index and equity derivative symbol (default)",
    )
    parser.add_argument(
        "--expiry",
        help="Expiry shown on NSE, for example 15-Dec-2026; "
        "defaults to the page's selected expiry",
    )
    args = parser.parse_args()
    if args.symbol:
        download_table(args.symbol.strip().upper(), args.expiry)
    elif args.expiry:
        parser.error(
            "--expiry requires --symbol; bulk mode uses each page default"
        )
    else:
        download_all_tables()


if __name__ == "__main__":
    main()
