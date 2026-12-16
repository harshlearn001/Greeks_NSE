from pathlib import Path

# ===========================
# PROJECT PATHS
# ===========================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"

RAW_DIR = DATA_DIR / "raw"
MASTER_DIR = DATA_DIR / "master"
SYMBOL_DIR = DATA_DIR / "symbols"
OPTION_CHAIN_RAW_DIR = RAW_DIR / "option_chain"
OPTION_CHAIN_MASTER_DIR = MASTER_DIR / "option_chain"
GREEKS_RAW_DIR = RAW_DIR / "option_greeks"
GREEKS_MASTER_DIR = MASTER_DIR / "option_greeks"

LOG_DIR = PROJECT_ROOT / "logs"

RAW_DIR.mkdir(parents=True, exist_ok=True)
MASTER_DIR.mkdir(parents=True, exist_ok=True)
SYMBOL_DIR.mkdir(parents=True, exist_ok=True)
OPTION_CHAIN_RAW_DIR.mkdir(parents=True, exist_ok=True)
OPTION_CHAIN_MASTER_DIR.mkdir(parents=True, exist_ok=True)
GREEKS_RAW_DIR.mkdir(parents=True, exist_ok=True)
GREEKS_MASTER_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ===========================
# PLAYWRIGHT
# ===========================

HEADLESS = False

PAGE_TIMEOUT = 60000

WAIT_AFTER_SELECT = 4000

WAIT_BETWEEN_DOWNLOAD = 2

RETRY_COUNT = 3

# ===========================
# NSE URL
# ===========================

OPTION_CHAIN_URL = "https://www.nseindia.com/option-chain"
OPTION_GREEKS_URL = "https://www.nseindia.in/market-data/option-greek"