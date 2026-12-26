"""Collect the latest prices from Investing.com using Selenium.

Currency and unit are configured per instrument in settings.py. They are not
inferred by searching the whole page, because unrelated page text can contain
other currencies and produce incorrect labels.
"""

import logging
import re
import time
from datetime import datetime, timezone

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from settings import INSTRUMENTS
from storage import append_record

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

PRICE_SELECTORS = [
    (By.CSS_SELECTOR, '[data-test="instrument-price-last"]'),
    (By.CSS_SELECTOR, '[data-test="instrument-price-last"] span'),
    (By.CSS_SELECTOR, 'div[class*="instrument-price_last"]'),
]

PRICE_META_SELECTORS = [
    {"property": "product:price:amount"},
    {"property": "og:price:amount"},
    {"itemprop": "price"},
    {"name": "price"},
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_driver() -> webdriver.Chrome:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--lang=en-US")
    options.add_argument(
        "--user-agent=Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
    # Selenium Manager automatically resolves a compatible ChromeDriver.
    return webdriver.Chrome(options=options)


def parse_price(raw: str | None) -> float | None:
    """Parse values such as 4,809.00, 4.809,00, or 4809."""
    if raw is None:
        return None

    value = re.sub(r"[^0-9,.-]", "", str(raw).strip())
    if not value or value in {"-", ".", ","}:
        return None

    if "," in value and "." in value:
        # The rightmost separator is treated as the decimal separator.
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        decimal_part = value.rsplit(",", 1)[-1]
        if len(decimal_part) in (1, 2):
            value = value.replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "." in value:
        decimal_part = value.rsplit(".", 1)[-1]
        if len(decimal_part) == 3:
            value = value.replace(".", "")

    try:
        number = float(value)
    except ValueError:
        return None

    return number if number > 0 else None


def check_page_identity(driver: webdriver.Chrome, symbol: str, config: dict) -> None:
    """Fail rather than silently collecting a price from an unexpected page."""
    title = (driver.title or "").lower()
    current_url = (driver.current_url or "").lower()
    identity_text = f"{title} {current_url}"

    if not any(term in identity_text for term in config["page_terms"]):
        raise ValueError(
            f"Unexpected page for {symbol}. Title: {driver.title!r}; "
            f"URL: {driver.current_url!r}"
        )

    try:
        visible_text = driver.find_element(By.TAG_NAME, "body").text.lower()[:20_000]
    except WebDriverException:
        visible_text = title

    blocked_markers = (
        "access denied",
        "verify you are human",
        "unusual traffic",
        "captcha",
        "403 forbidden",
    )
    if any(marker in visible_text for marker in blocked_markers):
        raise RuntimeError(
            "Investing.com blocked the automated request or displayed a CAPTCHA. "
            "No price was saved."
        )


def find_price_in_dom(driver: webdriver.Chrome) -> float | None:
    for by, selector in PRICE_SELECTORS:
        try:
            elements = driver.find_elements(by, selector)
        except WebDriverException:
            continue

        for element in elements:
            raw = element.text.strip() or (element.get_attribute("textContent") or "").strip()
            price = parse_price(raw)
            if price is not None:
                return price

    return None


def extract_price(driver: webdriver.Chrome) -> float:
    """Read the instrument's price from its dedicated price element."""
    try:
        WebDriverWait(driver, 20).until(
            lambda current_driver: find_price_in_dom(current_driver) is not None
        )
        price = find_price_in_dom(driver)
        if price is not None:
            return price
    except TimeoutException:
        pass

    # Use only explicit price metadata as a fallback. Never search arbitrary
    # numbers in the page text: dates and unrelated market values can be matched.
    soup = BeautifulSoup(driver.page_source, "html.parser")
    for attrs in PRICE_META_SELECTORS:
        tag = soup.find("meta", attrs=attrs)
        if tag:
            price = parse_price(tag.get("content"))
            if price is not None:
                return price

    raise ValueError(
        "Price element was not found. Check the URL, Investing.com access, "
        "and the current page selectors."
    )


def make_error_record(symbol: str, config: dict, error: Exception) -> dict:
    return {
        "fetched_at": utc_now(),
        "symbol": symbol,
        "price": "",
        "currency": config["currency"],
        "unit": config["unit"],
        "source_url": config["url"],
        "status": "error",
        "error": str(error)[:500],
    }


def scrape_one(driver: webdriver.Chrome, symbol: str, config: dict) -> dict:
    logging.info("Loading %s: %s", symbol, config["url"])
    driver.get(config["url"])

    try:
        WebDriverWait(driver, 20).until(
            lambda current_driver: current_driver.execute_script(
                "return document.readyState"
            ) == "complete"
        )
    except TimeoutException:
        logging.warning("Page load timed out; checking whether the price is available")

    time.sleep(2)
    check_page_identity(driver, symbol, config)
    price = extract_price(driver)

    return {
        "fetched_at": utc_now(),
        "symbol": symbol,
        "price": price,
        "currency": config["currency"],
        "unit": config["unit"],
        "source_url": config["url"],
        "status": "success",
        "error": "",
    }


def main() -> int:
    errors: list[str] = []
    driver = None

    try:
        driver = create_driver()
    except Exception as exc:
        logging.exception("Could not start Chrome / ChromeDriver")
        for symbol, config in INSTRUMENTS.items():
            append_record(make_error_record(symbol, config, exc))
            errors.append(symbol)
        return 1

    try:
        for symbol, config in INSTRUMENTS.items():
            try:
                record = scrape_one(driver, symbol, config)
                append_record(record)
                logging.info(
                    "%s: %s %s", symbol, record["price"], record["currency"]
                )
            except Exception as exc:
                logging.exception("Scraping failed for %s", symbol)
                append_record(make_error_record(symbol, config, exc))
                errors.append(symbol)
    finally:
        if driver is not None:
            driver.quit()

    if errors:
        logging.error("Failed instruments: %s", ", ".join(errors))
        return 1

    logging.info("All instrument prices were collected successfully")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
