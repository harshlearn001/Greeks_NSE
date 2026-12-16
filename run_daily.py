import argparse
import subprocess
import sys

from config.settings import OPTION_GREEKS_URL, PROJECT_ROOT


OPTION_CHAIN_SCRIPTS = [
    "01_discover_option_symbols.py",
    "02_download_option_chain.py",
    "03_build_option_chain_history.py"
]


def run(script, *args):
    print()
    print("=" * 70)
    print(script)
    print("=" * 70)

    try:
        subprocess.run(
            [sys.executable, str(PROJECT_ROOT / script), *args],
            cwd=PROJECT_ROOT,
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"{script} failed with exit code {exc.returncode}"
        ) from exc


def main():
    parser = argparse.ArgumentParser(
        description="Download and store NSE Option Greeks tables."
    )
    parser.add_argument(
        "--include-option-chain",
        action="store_true",
        help="Also run the legacy Option Chain workflow",
    )
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument(
        "--symbol",
        help="Download one NSE Greeks symbol",
    )
    scope.add_argument(
        "--all-symbols",
        action="store_true",
        help="Download every NSE index and equity derivative symbol (default)",
    )
    parser.add_argument(
        "--expiry",
        help="Greeks expiry, for example 15-Dec-2026",
    )
    args = parser.parse_args()
    if args.expiry and not args.symbol:
        parser.error(
            "--expiry requires --symbol; bulk mode uses each page default"
        )

    if args.include_option_chain:
        for script in OPTION_CHAIN_SCRIPTS:
            run(script)

    print(f"Source page: {OPTION_GREEKS_URL}")
    if args.symbol:
        greeks_args = ["--symbol", args.symbol]
    else:
        greeks_args = ["--all-symbols"]
    if args.expiry and args.symbol:
        greeks_args.extend(["--expiry", args.expiry])
    run("run_option_greeks.py", *greeks_args)

    print()
    print("=" * 70)
    print("NSE OPTION GREEKS WORKFLOW COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()