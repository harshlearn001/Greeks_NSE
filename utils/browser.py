from contextlib import ExitStack

from playwright.sync_api import sync_playwright

from config.settings import (
    HEADLESS,
    OPTION_CHAIN_URL,
    PAGE_TIMEOUT,
)


# Match the visible content area in the supplied 1794 × 978 browser screenshot.
PAGE_VIEWPORT = {"width": 1794, "height": 860}


class Browser:

    def __init__(self, url=OPTION_CHAIN_URL):
        self.url = url
        self._stack = ExitStack()

    def __enter__(self):
        self._stack = ExitStack()

        try:
            self.p = sync_playwright().start()
            self._stack.callback(self.p.stop)

            self.browser = self.p.chromium.launch(
                headless=HEADLESS
            )
            self._stack.callback(self.browser.close)

            self.context = self.browser.new_context(
                accept_downloads=True,
                viewport=PAGE_VIEWPORT,
            )
            self._stack.callback(self.context.close)

            self.page = self.context.new_page()
            self.page.set_default_timeout(PAGE_TIMEOUT)
            self.page.set_default_navigation_timeout(PAGE_TIMEOUT)

            self.page.goto(
                self.url,
                # NSE pages keep background requests active; waiting for full
                # network silence can time out even after the page is usable.
                wait_until="domcontentloaded",
            )
            self.page.wait_for_timeout(5000)

            return self.page
        except BaseException:
            self._stack.close()
            raise

    def __exit__(self, exc_type, exc, tb):
        return self._stack.__exit__(exc_type, exc, tb)
