"""Instrument settings shared by the scraper and the dashboard."""

import os

INSTRUMENTS = {
    "ALUMINIUM": {
        "name": "Aluminium Price",
        "short_name": "Aluminium",
        "url": os.getenv(
            "ALUMINIUM_URL",
            "https://www.investing.com/commodities/aluminum",
        ),
        "currency": "USD",
        "unit": "USD per tonne",
        "page_terms": ("aluminium", "aluminum"),
    },
    "PVC": {
        "name": "Polyvinyl Chloride Futures (DPVc1)",
        "short_name": "PVC (DPVc1)",
        "url": os.getenv(
            "PVC_URL",
            "https://www.investing.com/commodities/pvc-com-futures",
        ),
        "currency": "CNY",
        "unit": "CNY per tonne",
        "page_terms": ("pvc", "polyvinyl chloride"),
    },
}

CSV_COLUMNS = [
    "fetched_at",
    "symbol",
    "price",
    "currency",
    "unit",
    "source_url",
    "status",
    "error",
]
