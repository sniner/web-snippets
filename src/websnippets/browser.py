from __future__ import annotations

import os
import time
from typing import Any, Callable, Generator, Literal, Optional, Sequence
from contextlib import contextmanager

from selenium import webdriver
from selenium.webdriver.remote.webdriver import WebDriver as RemoteWebDriver
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from .utils import safe_int

VIEWPORT_WIDTH = safe_int(os.getenv("BROWSER_VIEWPORT_WIDTH"), default=1400)
VIEWPORT_HEIGHT = safe_int(os.getenv("BROWSER_VIEWPORT_HEIGHT"), default=2200)

DEFAULT_TIMEOUT: int = safe_int(os.getenv("BROWSER_TIMEOUT"), default=30)

FIREFOX_USER_AGENT: str = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:142.0) "
    "Gecko/20100101 Firefox/142.0"
)
CHROME_USER_AGENT: str = (
    "Mozilla/5.0 (X11; Linux x86_64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/139.0.0.0 Safari/537.36"
)

DEFAULT_LANGUAGES: Sequence[str] = ("de-DE", "de", "en-US", "en")


class BrowserFactory:
    def __init__(
        self,
        *,
        lang: Optional[Sequence[str]] = None,
        headless: bool = True,
        user_agent: Optional[str] = None,
    ):
        self.user_agent: Optional[str] = user_agent
        self.headless: bool = headless
        self.lang: Sequence[str] = lang or DEFAULT_LANGUAGES

    def _start_firefox(
        self,
        *,
        user_agent: Optional[str] = None,
    ) -> webdriver.Firefox:
        ua = user_agent or self.user_agent or FIREFOX_USER_AGENT
        opts = FirefoxOptions()
        if self.headless:
            opts.add_argument("--headless")
        opts.set_preference("layout.css.devPixelsPerPx", "1.0")
        opts.set_preference("intl.accept_languages", ",".join(self.lang))
        opts.set_preference("general.useragent.override", ua)
        ff = webdriver.Firefox(options=opts)
        try:
            ff.set_window_size(VIEWPORT_WIDTH, VIEWPORT_HEIGHT)
        except Exception:
            pass
        return ff

    def _run_browser(self, drv: RemoteWebDriver) -> Generator[Browser, None, None]:
        drv.set_page_load_timeout(DEFAULT_TIMEOUT)
        drv.set_script_timeout(10)
        try:
            yield Browser(drv)
        finally:
            try:
                drv.quit()
            except Exception:
                pass

    @contextmanager
    def firefox(self, *, user_agent: Optional[str] = None) -> Generator[Browser, None, None]:
        drv = self._start_firefox(user_agent=user_agent)
        yield from self._run_browser(drv)

    def _start_chrome(
        self,
        *,
        user_agent: Optional[str] = None,
    ) -> webdriver.Chrome:
        ua = user_agent or self.user_agent or CHROME_USER_AGENT
        opts = ChromeOptions()
        if self.headless:
            try:
                opts.add_argument("--headless=new")
            except Exception:
                opts.add_argument("--headless")
        opts.add_argument(f"--lang={self.lang[0]}")
        opts.add_experimental_option("prefs", {"intl.accept_languages": ",".join(self.lang)})
        opts.add_argument(f"--user-agent={ua}")
        opts.add_argument(f"--window-size={VIEWPORT_WIDTH},{VIEWPORT_HEIGHT}")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--no-sandbox")
        drv = webdriver.Chrome(options=opts)
        return drv

    @contextmanager
    def chrome(self, *, user_agent: Optional[str] = None) -> Generator[Browser, None, None]:
        drv = self._start_chrome(user_agent=user_agent)
        yield from self._run_browser(drv)

class Browser:
    def __init__(self, driver: RemoteWebDriver):
        self._driver = driver

    def _execute_script(self, script: str, *args) -> Any:
        return self._driver.execute_script(script, *args)

    def _click_safely(self, el) -> None:
        try:
            el.click()
        except Exception:
            # Fallback via JS (überdeckt Overlay-Fälle)
            self._driver.execute_script("arguments[0].click()", el)

    def _skip_consent_dialog(self) -> None:
        candidates = [
            ("button[aria-label='Akzeptieren']", By.CSS_SELECTOR),
            ("button[aria-label='Alle akzeptieren']", By.CSS_SELECTOR),
            ("//button[contains(., 'Alle akzeptieren') or contains(., 'Accept all') or contains(., 'Agree')]", By.XPATH),
            ("//button[contains(., 'Einverstanden') or contains(., 'Zustimmen')]", By.XPATH),
            ("//div[contains(@class,'onetrust') or contains(@id,'onetrust')]//button", By.XPATH),
            ("//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜ', 'abcdefghijklmnopqrstuvwxyzäöü'),'akzeptier')]", By.XPATH),
            ("//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜ', 'abcdefghijklmnopqrstuvwxyzäöü'),'alle akzept')]", By.XPATH),
            ("//div[@role='dialog']//button", By.XPATH),
        ]
        for sel, how in candidates:
            try:
                for el in self._driver.find_elements(how, sel):
                    if el.is_displayed() and el.is_enabled():
                        self._click_safely(el)
                        time.sleep(0.2)
                        return
            except Exception:
                pass

    def _wait_ready_state_complete(self, timeout: int) -> None:
        WebDriverWait(self._driver, timeout).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

    def _wait_for_selector(self, selector: str, timeout: int, *, visible: bool = False) -> None:
        cond = EC.visibility_of_element_located if visible else EC.presence_of_element_located
        WebDriverWait(self._driver, timeout).until(cond((By.CSS_SELECTOR, selector)))

    def _wait_for_js_predicate(self, js_condition: str, timeout: int) -> None:
        """
        js_condition muss JS sein, das true/false zurückgibt, z.B.:
        "return !!document.querySelector('#app-root') && window.appReady === true;"
        """
        WebDriverWait(self._driver, timeout).until(
            lambda d: bool(d.execute_script(js_condition))
        )

    def _scroll_stepwise(self, step_px: int = 900, idle_ms: int = 600, hard_timeout: int = 20):
        """
        Scrollt die Seite in festen Schritten (step_px) von oben nach unten.
        Nach jedem Schritt wird kurz gewartet. Beendet, wenn sich die Gesamtseitenhöhe
        (scrollHeight) für mindestens idle_ms Millisekunden nicht mehr ändert oder der
        hard_timeout (Sekunden) erreicht ist.

        Zweck:
          - Triggert Lazy-Loading, das an Viewport-Überschreitungen/Element-Sichtbarkeit hängt
            (IntersectionObserver, virtuelle Listen, Bildergalerien).
          - Geeignet für Feeds/Grids, bei denen Inhalte bereits "mittendrin" beim Durchscrollen
            nachgeladen werden – nicht erst am Seitenende.

        Hinweise:
          - step_px größer → schneller, aber evtl. weniger zuverlässig für kleine Trigger.
          - step_px kleiner → zuverlässiger, aber langsamer.
          - idle_ms bestimmt, wie lange keine Höhenänderung auftreten darf, um „stabil“ zu sein.
        """
        start = time.time()
        last_height = 0
        last_change = time.time()
        while True:
            self._execute_script("window.scrollBy(0, arguments[0]);", step_px)
            time.sleep(0.25)
            h = self._execute_script("return Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
            if h != last_height:
                last_height = h
                last_change = time.time()
            if (time.time() - last_change) * 1000 >= idle_ms: break
            if time.time() - start > hard_timeout: break

    def _scroll_to_end_until_stable(self, idle_ms: int, hard_timeout: int) -> None:
        """
        Springt wiederholt direkt an das (aktuelle) Seitenende und wartet,
        bis sich die Gesamtseitenhöhe (scrollHeight) für mindestens idle_ms
        Millisekunden nicht mehr ändert – oder bis hard_timeout (Sekunden) erreicht ist.

        Zweck:
            - Triggert Lazy-Load-Mechaniken, die *am Seitenende* feuern
            (klassisches „Infinite Scroll“/„Load more“ am unteren Rand).
        Eigenschaften:
            - Schnell (wenige Sprünge), aber löst keine Viewport-basierten
            Lazy-Loads aus, die *mittendrin* Sichtbarkeit benötigen.
        """
        start = time.time()
        last_height = -1
        last_change = time.time()

        while True:
            current_height = self._execute_script("return document.body.scrollHeight || document.documentElement.scrollHeight || 0;")
            if current_height != last_height:
                last_height = current_height
                last_change = time.time()
            # ein Stück scrollen
            self._execute_script("window.scrollTo(0, arguments[0]);", current_height)
            time.sleep(0.3)
            # idle?
            if (time.time() - last_change) * 1000 >= idle_ms:
                break
            if time.time() - start > hard_timeout:
                break
        # kurz nachziehen
        time.sleep(0.2)

    def _wait_resources_quiet(self, idle_ms: int, timeout: int) -> None:
        """
        Nutzt Performance-API: warte, bis Anzahl geladener Ressourcen stabil ist.
        """
        start = time.time()
        last_count = -1
        last_change = time.time()

        while True:
            try:
                count = self._execute_script("return performance.getEntriesByType('resource').length;")
            except Exception:
                # Manche Seiten verbieten das – dann einfach abbrechen
                return
            if count != last_count:
                last_count = count
                last_change = time.time()
            if (time.time() - last_change) * 1000 >= idle_ms:
                return
            if time.time() - start > timeout:
                return
            time.sleep(0.2)

    def get(
        self,
        url: str,
        *,
        ready_selector: Optional[str] = None,
        ready_js: Optional[str] = None,
        wait_timeout: Optional[int] = None,
        do_consent_skip: bool = True,
        do_scroll_lazyload: bool = True,
        scroll_strategy: Literal["end", "stepwise"] = "end",
        lazy_idle_ms: int = 800,
        quiet_idle_ms: int = 800,
        hard_scroll_timeout: int = 20,
        selector_visible: bool = True,
    ) -> str:
        """
        Lädt URL und gibt den gesamten HTML-Quelltext zurück.
        Wartelogik:
          - readyState 'complete'
          - optional: ready_selector ODER ready_js
          - optional: Scrollen bis Seitenhöhe stabil (Lazy Load)
          - Ressourcenanzahl stabil (Performance-API)
        """
        self._driver.get(url)

        if do_consent_skip:
            # Schnell nach sichtbaren Dialogen schauen
            self._skip_consent_dialog()

        timeout = wait_timeout or DEFAULT_TIMEOUT

        # Grundzustand: DOM geladen
        self._wait_ready_state_complete(timeout)

        # Optionaler „Fertig“-Trigger
        if ready_selector:
            self._wait_for_selector(ready_selector, timeout, visible=selector_visible)
        if ready_js:
            self._wait_for_js_predicate(ready_js, timeout)

        # Lazy-Load anschubsen
        if do_scroll_lazyload:
            if scroll_strategy == "end":
                self._scroll_to_end_until_stable(
                    idle_ms=lazy_idle_ms,
                    hard_timeout=hard_scroll_timeout
                )
            else:
                self._scroll_stepwise(
                    step_px=900,
                    idle_ms=lazy_idle_ms,
                    hard_timeout=hard_scroll_timeout
                )

        # Ressourcen zur Ruhe kommen lassen
        self._wait_resources_quiet(idle_ms=quiet_idle_ms, timeout=timeout)

        # Gesamtes HTML zurückgeben
        return self._driver.page_source

if __name__ == "__main__":
    with BrowserFactory().chrome() as b:
        html = b.get("https://ip.me")
        print(html)
