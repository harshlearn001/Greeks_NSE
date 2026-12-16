from datetime import datetime

from config.settings import LOG_DIR


class Logger:

    def __init__(self):

        today = datetime.now().strftime("%Y-%m-%d")

        self.file = LOG_DIR / f"{today}.log"

    def write(self, message):

        ts = datetime.now().strftime("%H:%M:%S")

        line = f"[{ts}] {message}"

        print(line)

        with open(self.file, "a", encoding="utf8") as f:
            f.write(line + "\n")


logger = Logger()