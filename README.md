# NSE Options Data

## Workflows

- Install dependencies with `python -m pip install -r requirements.txt`, then
  install the browser with `python -m playwright install chromium`.
- `python run_daily.py` downloads all index and equity derivative Greeks
  tables and updates their Parquet histories. Each symbol uses the expiry
  selected by the NSE page and includes all displayed strikes.
- Use `--symbol NIFTY --expiry 15-Dec-2026` to download one symbol/expiry,
  or `--all-symbols` to explicitly request the full derivative universe.
- Add `--include-option-chain` to also run the legacy Option Chain workflow.
- Run `python run_option_greeks.py` to download all Greeks tables and update
  history, or pass `--symbol NIFTY --expiry 15-Dec-2026` for one table.
- The individual downloader and history-builder scripts can also be run
  separately when needed.
- Run the local checks with `python -m unittest discover -s tests`.

The downloader saves a screenshot-shaped Calls/Strike/Puts CSV as
`SYMBOL_EXPIRY_ASOF.csv`, where both dates use `DD-MMM-YYYY`. For example:

```text
data/raw/option_greeks/2026-12-11/NIFTY_15-Dec-2026_11-Dec-2026.csv
```

`ASOF` is the date shown beside “As on” on the NSE page. The importer records
one CALL and one PUT row per strike, with trade price, IV, delta, gamma, theta,
and vega. In bulk mode, the downloader reads index and equity derivative
symbols listed by the NSE page, uses each symbol's selected expiry, and saves
each table separately. It does not add quantity fields because the Option
Greeks page does not provide them. OI, volume, and bid/ask quantities remain
in the separate Option Chain dataset.

The downloader opens `https://www.nseindia.in/market-data/option-greek` and
reads the rendered table after selecting the symbol and expiry.

The NSE page's terms restrict automated use and aggregation. Use the bulk
workflow only with explicit authorization or an applicable licensed feed.

## Storage layout

```text
data/
  raw/
    option_chain/YYYY-MM-DD/*.csv
    option_greeks/YYYY-MM-DD/*.csv
    YYYY-MM-DD/*.csv                 # legacy Option Chain input
    symbols/*.json
  master/
    option_chain/<SYMBOL>.parquet
    option_greeks/<SYMBOL>.parquet
    <SYMBOL>.parquet                 # legacy Option Chain history
```

New Option Chain files go into their dedicated folders. The history builder
continues reading legacy Option Chain files in place and does not move or
delete them.
