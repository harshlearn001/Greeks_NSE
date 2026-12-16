import argparse
import subprocess
import sys

from config.settings import PROJECT_ROOT


def main():
    parser = argparse.ArgumentParser(
        description="Download and store NSE Option Greeks tables."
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
        help="Expiry shown on NSE, for example 15-Dec-2026",
    )
    args = parser.parse_args()
    if args.expiry and not args.symbol:
        parser.error(
            "--expiry requires --symbol; bulk mode uses each page default"
        )

    download_command = [
        sys.executable,
        str(PROJECT_ROOT / "04_download_option_greeks_table.py"),
    ]
    if args.symbol:
        download_command.extend(["--symbol", args.symbol])
    else:
        download_command.append("--all-symbols")
    if args.expiry:
        download_command.extend(["--expiry", args.expiry])

    download_result = subprocess.run(
        download_command,
        cwd=PROJECT_ROOT,
        check=False,
    )
    import_result = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "05_build_option_greeks_history.py"),
        ],
        cwd=PROJECT_ROOT,
        check=False,
    )
    if import_result.returncode:
        raise RuntimeError(
            "Option Greeks history import failed with exit code "
            f"{import_result.returncode}"
        )
    if download_result.returncode:
        raise RuntimeError(
            "Option Greeks download was incomplete; successful CSVs were "
            "imported into history. Review the downloader errors above."
        )


if __name__ == "__main__":
    main()
