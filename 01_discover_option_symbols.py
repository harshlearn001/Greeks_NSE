from config.settings import SYMBOL_DIR
from utils.browser import Browser
from utils.helper import save_json
from utils.logger import logger


def get_dropdown_values(dropdown):

    options = dropdown.locator("option").evaluate_all(
        """
        opts => opts.map(o => ({
            text: o.textContent.trim(),
            value: o.value
        }))
        """
    )

    symbols = []

    for item in options:

        value = item["value"].strip()

        if value == "":
            continue

        if value.upper() == "SELECT":
            continue

        symbols.append(value)

    return sorted(set(symbols))


def main():

    logger.write("=" * 60)
    logger.write("OPTION SYMBOL DISCOVERY STARTED")
    logger.write("=" * 60)

    with Browser() as page:

        logger.write("Reading Index Symbols...")

        index_dropdown = page.locator("#equity_optionchain_select")

        index_symbols = get_dropdown_values(index_dropdown)

        logger.write(f"Found {len(index_symbols)} Index Symbols")

        logger.write("Reading Equity Symbols...")

        equity_dropdown = page.locator("#select_symbol")

        equity_symbols = get_dropdown_values(equity_dropdown)

        logger.write(f"Found {len(equity_symbols)} Equity Symbols")

    if not index_symbols or not equity_symbols:
        raise RuntimeError(
            "Symbol discovery returned an empty index or equity list; "
            "existing symbol files were left unchanged"
        )

    save_json(
        SYMBOL_DIR / "index_symbols.json",
        index_symbols
    )

    save_json(
        SYMBOL_DIR / "equity_symbols.json",
        equity_symbols
    )

    logger.write("Saved index_symbols.json")

    logger.write("Saved equity_symbols.json")

    logger.write(f"Indices : {len(index_symbols)}")

    logger.write(f"Equities: {len(equity_symbols)}")

    logger.write("OPTION SYMBOL DISCOVERY COMPLETED")


if __name__ == "__main__":
    main()