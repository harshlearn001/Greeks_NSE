import contextlib
import io
import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_project_module(module_name, file_name):
    module_path = PROJECT_ROOT / file_name
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load {module_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class QuietLogger:
    def __init__(self):
        self.messages = []

    def write(self, message):
        self.messages.append(message)


class OptionChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chain = load_project_module(
            "option_chain_history",
            "03_build_option_chain_history.py",
        )

    def test_clean_dataframe_maps_chain_fields(self):
        values = [
            "10", "-1", "100", "13.44", "343.10", "-2", "10",
            "342.50", "343.00", "12", "100", "13", "0.10", "0.20",
            "14", "1", "41.10", "13.39", "80", "2", "20",
        ]
        columns = ["Unnamed: 0"]
        columns.extend(f"column_{index}" for index in range(21))
        columns.append("Unnamed: 22")
        raw = pd.DataFrame([["", *values, ""]], columns=columns)

        cleaned = self.chain.clean_dataframe(raw, "NIFTY")
        numeric = self.chain.convert_numeric_columns(cleaned)

        self.assertEqual(numeric.loc[0, "CALL_OI"], 10)
        self.assertEqual(numeric.loc[0, "STRIKE"], 100)
        self.assertEqual(numeric.loc[0, "PUT_LTP"], 41.10)

    def test_history_imports_legacy_and_replaces_same_snapshot(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            legacy_dir = root / "legacy"
            organized_dir = root / "organized"
            legacy_dir.mkdir()
            organized_dir.mkdir()
            self.chain.MASTER_DIR = legacy_dir
            self.chain.OPTION_CHAIN_MASTER_DIR = organized_dir

            old = pd.DataFrame(
                {
                    "Symbol": ["NIFTY"],
                    "SnapshotDate": ["2026-12-11"],
                    "STRIKE": [100],
                    "CALL_LTP": [1.0],
                }
            )
            old.to_parquet(legacy_dir / "NIFTY.parquet", index=False)
            update = pd.DataFrame(
                {
                    "Symbol": ["NIFTY", "NIFTY"],
                    "SnapshotDate": ["2026-12-11", "2026-12-11"],
                    "STRIKE": [100, 110],
                    "CALL_LTP": [2.0, 3.0],
                }
            )

            self.chain.append_history("NIFTY", update)
            saved = pd.read_parquet(organized_dir / "NIFTY.parquet")

            self.assertEqual(len(saved), 2)
            self.assertEqual(
                saved.loc[saved["STRIKE"] == 100, "CALL_LTP"].iloc[0],
                2.0,
            )
            self.assertTrue((legacy_dir / "NIFTY.parquet").exists())

    def test_history_builder_reads_legacy_raw_folder(self):
        values = [
            "10", "-1", "100", "13.44", "343.10", "-2", "10",
            "342.50", "343.00", "12", "100", "13", "0.10", "0.20",
            "14", "1", "41.10", "13.39", "80", "2", "20",
        ]
        columns = ["Unnamed: 0"]
        columns.extend(f"column_{index}" for index in range(21))
        columns.append("Unnamed: 22")

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            legacy_raw = root / "raw" / "2026-12-11"
            legacy_raw.mkdir(parents=True)
            with (legacy_raw / "NIFTY.csv").open(
                "w",
                encoding="utf-8",
                newline="",
            ) as file:
                writer = csv.writer(file)
                writer.writerow(["CALLS", *([""] * 21), "PUTS"])
                writer.writerow(columns)
                writer.writerow(["", *values, ""])

            self.chain.TODAY = "2026-12-11"
            self.chain.RAW_FOLDERS = [
                root / "raw" / "option_chain" / "2026-12-11",
                legacy_raw,
            ]
            self.chain.MASTER_DIR = root / "master"
            self.chain.OPTION_CHAIN_MASTER_DIR = root / "organized_master"
            self.chain.OPTION_CHAIN_MASTER_DIR.mkdir()
            self.chain.logger = QuietLogger()

            self.chain.main()
            saved = pd.read_parquet(
                self.chain.OPTION_CHAIN_MASTER_DIR / "NIFTY.parquet"
            )

            self.assertEqual(len(saved), 1)
            self.assertEqual(saved.loc[0, "CALL_OI"], 10)
            self.assertTrue((legacy_raw / "NIFTY.csv").exists())


class OptionGreeksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.greeks = load_project_module(
            "option_greeks_history",
            "05_build_option_greeks_history.py",
        )
        cls.downloader = load_project_module(
            "option_greeks_downloader",
            "04_download_option_greeks_table.py",
        )
        cls.greeks.logger = QuietLogger()

    def test_nested_export_is_normalized_and_idempotent(self):
        csv_content = (
            "Calls,,,,,,Puts\n"
            "IV,VEGA,THETA,GAMMA,DELTA,Trade Price,Strike,"
            "Trade Price,DELTA,GAMMA,THETA,VEGA,IV\n"
            '13.44,7.63,-12.82,0.00077,0.7989,343.10,"25,650.00",'
            "41.10,-0.2008,0.00077,-12.76,7.63,13.39\n"
            '-,-,-,-,-,-,"25,700.00",-,-,-,-,-,-\n'
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            raw_dir = root / "raw"
            snapshot_dir = raw_dir / "2026-12-11"
            snapshot_dir.mkdir(parents=True)
            source = snapshot_dir / "NIFTY_15-Dec-2026_11-Dec-2026.csv"
            source.write_text(csv_content, encoding="utf-8")
            self.greeks.GREEKS_RAW_DIR = raw_dir
            self.greeks.GREEKS_MASTER_DIR = root / "master"
            self.greeks.GREEKS_MASTER_DIR.mkdir()

            self.greeks.main()
            self.greeks.main()
            saved = pd.read_parquet(
                self.greeks.GREEKS_MASTER_DIR / "NIFTY.parquet"
            )

            self.assertEqual(len(saved), 4)
            self.assertEqual(set(saved["OptionType"]), {"CALL", "PUT"})
            self.assertEqual(set(saved["SnapshotDate"]), {"2026-12-11"})
            self.assertEqual(
                saved.loc[
                    (saved["Strike"] == 25650)
                    & (saved["OptionType"] == "CALL"),
                    "TradePrice",
                ].iloc[0],
                343.10,
            )
            self.assertTrue(
                pd.isna(
                    saved.loc[
                        (saved["Strike"] == 25700)
                        & (saved["OptionType"] == "PUT"),
                        "IV",
                    ].iloc[0]
                )
            )

    def test_downloader_csv_matches_display_and_importer_schema(self):
        table_rows = [
            [
                "13.44",
                "7.63",
                "-12.82",
                "0.00077",
                "0.7989",
                "343.10",
                "25,650.00",
                "41.10",
                "-0.2008",
                "0.00077",
                "-12.76",
                "7.63",
                "13.39",
            ]
        ]
        csv_rows = self.downloader.build_csv_rows(table_rows)
        with tempfile.TemporaryDirectory() as temporary_directory:
            csv_file = Path(temporary_directory) / (
                "NIFTY_15-Dec-2026_11-Dec-2026.csv"
            )
            self.downloader.save_table_csv(csv_file, csv_rows)
            raw = self.greeks.read_csv_rows(csv_file)
            normalized = self.greeks.clean_dataframe(
                raw,
                "NIFTY",
                "2026-12-15",
                "2026-12-11",
            )

        self.assertEqual(csv_rows[1], self.downloader.TABLE_HEADERS)
        self.assertEqual(len(csv_rows[2]), 13)
        self.assertEqual(len(normalized), 2)
        self.assertEqual(normalized.iloc[0]["TradePrice"], 343.10)
        self.assertEqual(normalized.iloc[1]["Delta"], -0.2008)
        self.assertEqual(
            self.downloader.parse_nse_date("11-Dec-2026 15:44:47").isoformat(),
            "2026-12-11",
        )

    def test_bulk_symbol_list_includes_indices_and_deduplicates(self):
        class FakeDropdowns:
            def count(self):
                return 4

            def nth(self, index):
                return index

        class FakePage:
            def locator(self, selector):
                self.asserted_selector = selector
                return FakeDropdowns()

        page = FakePage()
        with patch.object(
            self.downloader,
            "get_options",
            side_effect=[
                [{"value": "NIFTY"}, {"value": "FINNIFTY"}],
                [{"value": "ABC"}, {"value": "NIFTY"}],
            ],
        ):
            index_symbols, equity_symbols = self.downloader.get_symbol_lists(
                page
            )

        self.assertEqual(index_symbols, ["NIFTY", "FINNIFTY"])
        self.assertEqual(equity_symbols, ["ABC", "NIFTY"])
        self.assertEqual(
            self.downloader.combine_symbols(index_symbols, equity_symbols),
            ["NIFTY", "FINNIFTY", "ABC"],
        )

    def test_downloader_verifies_index_and_equity_table_symbols(self):
        class FakeMain:
            def __init__(self, text):
                self.text = text

            def inner_text(self):
                return self.text

        class FakePage:
            def __init__(self, text):
                self.main = FakeMain(text)

            def locator(self, selector):
                if selector != "main":
                    raise AssertionError(f"Unexpected selector: {selector}")
                return self.main

        self.downloader.verify_displayed_symbol(
            FakePage("Underlying Index : NIFTY 25,000.00"),
            "NIFTY",
        )
        self.downloader.verify_displayed_symbol(
            FakePage("Underlying Symbol : 360ONE 1,260.00"),
            "360ONE",
        )
        with self.assertRaisesRegex(RuntimeError, "Expected NIFTY"):
            self.downloader.verify_displayed_symbol(
                FakePage("Underlying Symbol : 360ONE 1,260.00"),
                "NIFTY",
            )


class DailyRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = load_project_module("daily_runner", "run_daily.py")

    def test_runner_defaults_to_all_greeks_symbols(self):
        arguments = [
            "run_daily.py",
        ]
        with patch("sys.argv", arguments), patch.object(
            self.runner, "run"
        ) as run_mock, contextlib.redirect_stdout(io.StringIO()):
            self.runner.main()

        run_mock.assert_has_calls(
            [
                call("run_option_greeks.py", "--all-symbols")
            ]
        )
        self.assertEqual(run_mock.call_count, 1)

    def test_runner_can_select_one_symbol_and_expiry(self):
        arguments = [
            "run_daily.py",
            "--symbol",
            "NIFTY",
            "--expiry",
            "15-Dec-2026",
        ]
        with patch("sys.argv", arguments), patch.object(
            self.runner, "run"
        ) as run_mock, contextlib.redirect_stdout(io.StringIO()):
            self.runner.main()

        run_mock.assert_called_once_with(
            "run_option_greeks.py",
            "--symbol",
            "NIFTY",
            "--expiry",
            "15-Dec-2026",
        )

    def test_option_chain_requires_explicit_opt_in(self):
        arguments = [
            "run_daily.py",
            "--include-option-chain",
            "--symbol",
            "NIFTY",
        ]
        with patch("sys.argv", arguments), patch.object(
            self.runner, "run"
        ) as run_mock, contextlib.redirect_stdout(io.StringIO()):
            self.runner.main()

        self.assertEqual(
            run_mock.call_args_list,
            [
                call(script)
                for script in self.runner.OPTION_CHAIN_SCRIPTS
            ] + [
                call("run_option_greeks.py", "--symbol", "NIFTY")
            ],
        )


if __name__ == "__main__":
    unittest.main()
