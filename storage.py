"""CSV storage helpers for commodity price observations."""

import csv
from pathlib import Path

import pandas as pd

from settings import CSV_COLUMNS

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "prices.csv"


def ensure_data_file() -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not DATA_FILE.exists() or DATA_FILE.stat().st_size == 0:
        with DATA_FILE.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
            writer.writeheader()


def append_record(record: dict) -> None:
    """Append one record while keeping the CSV schema stable."""
    ensure_data_file()
    row = {column: record.get(column, "") for column in CSV_COLUMNS}
    with DATA_FILE.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        writer.writerow(row)


def load_history() -> pd.DataFrame:
    """Load old and new CSV files, adding columns introduced in newer versions."""
    ensure_data_file()
    try:
        df = pd.read_csv(DATA_FILE, dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError:
        return pd.DataFrame(columns=CSV_COLUMNS)

    for column in CSV_COLUMNS:
        if column not in df.columns:
            df[column] = ""

    return df[CSV_COLUMNS].copy()
