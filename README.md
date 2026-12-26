# Commodity Price Tracker

A small Python + Streamlit dashboard for daily monitoring of two Investing.com instruments:

- Aluminium Price
- Polyvinyl Chloride Futures (DPVc1)

The dashboard displays the latest valid prices, separate price-history charts, the latest collection time, a collection history, and an Excel export.

## Instrument settings

Instrument metadata is stored in `settings.py`:

| Instrument | Currency | Unit |
|---|---:|---|
| Aluminium Price | USD | USD per tonne |
| PVC (DPVc1) | CNY | CNY per tonne |

The scraper does **not** detect currency by searching the whole webpage. That approach can incorrectly pick up unrelated currencies from other parts of Investing.com. Currency and unit are configured per instrument and validated by the dashboard.

## 1. Install and run locally

Use Python 3.10 or newer. Google Chrome must be installed for Selenium.

```bash
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\activate
```

macOS / Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Collect prices:

```bash
python scraper.py
```

Start the dashboard:

```bash
streamlit run app.py
```

## 2. Data storage

Every collection attempt is appended to `data/prices.csv`.

- `success` means Selenium found the instrument's dedicated price element.
- `error` means the page was blocked, the price element was missing, or collection failed.
- Old rows with an incorrect currency or unit are marked `Проверить данные` and excluded from price cards and charts.
- No historical rows are automatically deleted.

The dashboard shows up to the latest 100 observations in the page. The Excel file contains the full CSV history plus data-quality columns.

## 3. Daily automatic collection with GitHub Actions

The workflow in `.github/workflows/update_prices.yml` runs daily at 06:00 UTC (11:00 Tashkent time). It can also be started manually from the **Actions** tab on GitHub.

The workflow commits `data/prices.csv` after each run, including error records. If scraping fails, the workflow is marked as failed after attempting to save the error history.

## 4. Source URLs

- Aluminium: <https://www.investing.com/commodities/aluminum>
- PVC (DPVc1): <https://www.investing.com/commodities/pvc-com-futures>

Investing.com may change its page structure or block automated access. If collection fails, open the source URL in a browser and check whether the instrument page is accessible. Update the selectors in `scraper.py` only after inspecting the current page structure.

## 5. Optional URL overrides

PowerShell:

```powershell
$env:ALUMINIUM_URL="https://www.investing.com/commodities/aluminum"
$env:PVC_URL="https://www.investing.com/commodities/pvc-com-futures"
python scraper.py
```

The currency and unit are intentionally not configurable through the URL variables; edit `settings.py` only if the source instrument's quotation currency or unit changes.
