from datetime import datetime
import time

from config.settings import (
    RAW_DIR,
    OPTION_CHAIN_RAW_DIR,
    SYMBOL_DIR,
    WAIT_AFTER_SELECT,
    WAIT_BETWEEN_DOWNLOAD,
    RETRY_COUNT,
)

from utils.browser import Browser
from utils.helper import load_json
from utils.logger import logger


# ---------------------------------------
# Download Folder
# ---------------------------------------

TODAY = datetime.now().strftime("%Y-%m-%d")

DOWNLOAD_DIR = OPTION_CHAIN_RAW_DIR / TODAY
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
LEGACY_DOWNLOAD_DIR = RAW_DIR / TODAY


# ---------------------------------------
# Download Button
# ---------------------------------------

def click_download(page):

    for i in range(1, 5):

        button = page.locator(f"#download_csv{i}")

        if button.count() == 0:
            continue

        if not button.is_visible():
            continue

        with page.expect_download() as download_info:

            button.click()

        return download_info.value

    raise RuntimeError("Download button not found")


# ---------------------------------------
# Download One Symbol
# ---------------------------------------

def download_symbol(page, symbol, dropdown_type):

    output_file = DOWNLOAD_DIR / f"{symbol}.csv"
    legacy_file = LEGACY_DOWNLOAD_DIR / f"{symbol}.csv"

    if output_file.exists():
        logger.write(f"SKIP : {symbol}")
        return True

    if legacy_file.exists():
        logger.write(f"SKIP (legacy raw file exists) : {symbol}")
        return True

    logger.write(f"Downloading {symbol}")

    if dropdown_type == "index":
        page.locator("#equity_optionchain_select").select_option(symbol)
    else:
        page.locator("#select_symbol").select_option(symbol)

    page.wait_for_timeout(WAIT_AFTER_SELECT)

    download = click_download(page)

    download.save_as(output_file)

    time.sleep(WAIT_BETWEEN_DOWNLOAD)

    logger.write(f"Saved : {output_file.name}")

    return True

# ---------------------------------------
# Retry Wrapper
# ---------------------------------------

def retry_download(page, symbol, dropdown_type):

    for attempt in range(1, RETRY_COUNT + 1):

        try:

            download_symbol(
                page,
                symbol,
                dropdown_type
            )

            return True

        except Exception as exc:

            logger.write(
                f"{symbol} Attempt {attempt} Failed : {exc}"
            )
            if attempt < RETRY_COUNT:
                time.sleep(WAIT_BETWEEN_DOWNLOAD)

    return False


# ---------------------------------------
# Main
# ---------------------------------------

def main():

    logger.write("=" * 70)
    logger.write("OPTION CHAIN DOWNLOAD STARTED")
    logger.write("=" * 70)

    index_symbols = load_json(
        SYMBOL_DIR / "index_symbols.json"
    )

    equity_symbols = load_json(
        SYMBOL_DIR / "equity_symbols.json"
    )

    total = len(index_symbols) + len(equity_symbols)

    success = 0
    failed = []

    with Browser() as page:

        count = 1

        # -------------------------------
        # Index
        # -------------------------------

        for symbol in index_symbols:

            logger.write(f"[{count}/{total}] {symbol}")

            ok = retry_download(
                page,
                symbol,
                "index"
            )

            if ok:
                success += 1
            else:
                failed.append(symbol)

            count += 1

        # -------------------------------
        # Equity
        # -------------------------------

        for symbol in equity_symbols:

            logger.write(f"[{count}/{total}] {symbol}")

            ok = retry_download(
                page,
                symbol,
                "equity"
            )

            if ok:
                success += 1
            else:
                failed.append(symbol)

            count += 1

    logger.write("=" * 70)

    logger.write(f"Downloaded : {success}")

    logger.write(f"Failed     : {len(failed)}")

    if failed:

        logger.write("FAILED SYMBOLS")

        for s in failed:
            logger.write(s)

    logger.write("=" * 70)

    logger.write("DOWNLOAD COMPLETED")

    if failed:
        raise RuntimeError(
            f"Option Chain download failed for {len(failed)} symbols"
        )


if __name__ == "__main__":
    main()