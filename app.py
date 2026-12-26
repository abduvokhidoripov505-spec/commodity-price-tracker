"""Streamlit dashboard for Aluminium and PVC price history."""

import io
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from settings import CSV_COLUMNS, INSTRUMENTS
from storage import load_history

st.set_page_config(
    page_title="Commodity Price Tracker",
    page_icon="📈",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.8rem; padding-bottom: 2rem;}
    [data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #e8edf3;
        padding: 16px 18px;
        border-radius: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📈 Commodity Price Tracker")
st.caption("Daily monitoring of Aluminium and Polyvinyl Chloride Futures (DPVc1)")

raw = load_history()
if raw.empty:
    st.info("История пока пуста. Сначала запустите сбор данных: `python scraper.py`.")
    st.stop()

# Keep the original fields and create separate normalized columns for analysis.
raw["price_num"] = pd.to_numeric(raw["price"], errors="coerce")
raw["fetched_at_dt"] = pd.to_datetime(raw["fetched_at"], errors="coerce", utc=True)
raw["symbol"] = raw["symbol"].fillna("").astype(str).str.strip()
raw["status"] = raw["status"].fillna("").astype(str).str.strip().str.lower()
raw["currency"] = raw["currency"].fillna("").astype(str).str.strip().str.upper()
raw["unit"] = raw["unit"].fillna("").astype(str).str.strip()
raw["quality_issue"] = ""

# Validate every successful record against the instrument's configured currency
# and unit. This also detects old CSV rows created by the previous buggy scraper.
for symbol, config in INSTRUMENTS.items():
    mask = (raw["symbol"] == symbol) & (raw["status"] == "success")
    for index in raw[mask].index:
        issues = []
        if pd.isna(raw.at[index, "price_num"]) or raw.at[index, "price_num"] <= 0:
            issues.append("Некорректная цена")
        if raw.at[index, "currency"] != config["currency"]:
            issues.append(
                f"Ожидается валюта {config['currency']}, "
                f"в записи указана {raw.at[index, 'currency'] or 'не указана'}"
            )
        if raw.at[index, "unit"] != config["unit"]:
            issues.append(
                f"Ожидается единица {config['unit']}, "
                f"в записи указана {raw.at[index, 'unit'] or 'не указана'}"
            )
        raw.at[index, "quality_issue"] = "; ".join(issues)

raw["is_valid"] = (
    (raw["status"] == "success")
    & raw["price_num"].notna()
    & (raw["price_num"] > 0)
    & (raw["quality_issue"] == "")
)

# Parse/sort timestamps once for cards, charts, tables, and Excel export.
raw = raw.sort_values("fetched_at_dt", na_position="first").copy()
valid = raw[raw["is_valid"]].copy()

st.subheader("Текущие цены")
columns = st.columns(2)
for column, (symbol, config) in zip(columns, INSTRUMENTS.items()):
    with column:
        symbol_rows = raw[raw["symbol"] == symbol].sort_values(
            "fetched_at_dt", na_position="first"
        )
        latest_attempt = symbol_rows.iloc[-1] if not symbol_rows.empty else None

        if latest_attempt is None:
            st.metric(config["name"], "Нет данных")
            st.caption("Для этого инструмента ещё нет записей.")
            continue

        latest_attempt_is_success = latest_attempt["status"] == "success"
        latest_attempt_has_issue = bool(latest_attempt["quality_issue"])

        if latest_attempt_is_success and latest_attempt_has_issue:
            st.metric(config["name"], "Нужна проверка")
            st.warning(latest_attempt["quality_issue"])
            continue

        good_rows = symbol_rows[symbol_rows["is_valid"]]
        if good_rows.empty:
            st.metric(config["name"], "Нет корректных данных")
            if latest_attempt["error"]:
                st.caption(str(latest_attempt["error"]))
            continue

        latest_good = good_rows.iloc[-1]
        value = f"{latest_good['price_num']:,.2f} {config['currency']}"
        st.metric(config["name"], value)
        st.caption(f"Единица измерения: {config['unit']}")
        st.caption(
            "Последняя успешная котировка: "
            + latest_good["fetched_at_dt"].strftime("%d.%m.%Y %H:%M:%S UTC")
        )

        if not latest_attempt_is_success:
            st.warning(
                "Последняя попытка сбора завершилась ошибкой. "
                "Показана последняя корректная котировка. "
                + (str(latest_attempt["error"]) if latest_attempt["error"] else "")
            )

if not valid.empty:
    latest_valid_time = valid["fetched_at_dt"].max()
    st.caption(
        "Последнее успешное получение корректных данных: "
        + latest_valid_time.strftime("%d.%m.%Y %H:%M:%S UTC")
    )
else:
    st.warning(
        "Пока нет корректных котировок. Проверьте ошибки сбора и валюты/единицы "
        "из старых записей в истории ниже."
    )

st.divider()
st.subheader("История цен")
st.caption(
    "Для каждого материала используется отдельный график, поскольку валюты "
    "и шкалы цен отличаются."
)

chart_columns = st.columns(2)
for chart_column, (symbol, config) in zip(chart_columns, INSTRUMENTS.items()):
    with chart_column:
        material_history = valid[valid["symbol"] == symbol].copy()
        st.markdown(f"**{config['name']}**")
        if material_history.empty:
            st.info("Нет корректных наблюдений для графика.")
            continue

        fig = px.line(
            material_history,
            x="fetched_at_dt",
            y="price_num",
            markers=True,
            labels={
                "fetched_at_dt": "Дата и время (UTC)",
                "price_num": f"Цена ({config['currency']})",
            },
        )
        fig.update_layout(
            template="plotly_white",
            showlegend=False,
            hovermode="x unified",
            margin=dict(l=10, r=10, t=20, b=10),
            yaxis_title=f"Цена, {config['currency']}",
            xaxis_title="Дата и время (UTC)",
        )
        st.plotly_chart(fig, use_container_width=True)

st.divider()
st.subheader("История наблюдений")

# Make the quality/status text explicit for all old and new records.
def display_status(row: pd.Series) -> str:
    if row["status"] == "error":
        return "Ошибка сбора"
    if row["quality_issue"]:
        return "Проверить данные"
    if row["is_valid"]:
        return "Корректно"
    return row["status"] or "Неизвестно"

history_table = raw.copy()
history_table["Дата получения (UTC)"] = history_table["fetched_at_dt"].dt.strftime(
    "%Y-%m-%d %H:%M:%S"
)
history_table["Материал"] = history_table["symbol"].map(
    {key: value["name"] for key, value in INSTRUMENTS.items()}
).fillna(history_table["symbol"])
history_table["Цена"] = history_table["price_num"]
history_table["Статус"] = history_table.apply(display_status, axis=1)
history_table["Проблема"] = history_table["quality_issue"]
history_table.loc[
    history_table["status"] == "error", "Проблема"
] = history_table.loc[history_table["status"] == "error", "error"]

visible_columns = [
    "Дата получения (UTC)",
    "Материал",
    "Цена",
    "currency",
    "unit",
    "Статус",
    "Проблема",
]
history_table = history_table[visible_columns].sort_values(
    "Дата получения (UTC)", ascending=False
).head(100)
history_table = history_table.rename(
    columns={"currency": "Валюта", "unit": "Единица измерения"}
)

# st.table renders a regular HTML table instead of the canvas-based data grid.
st.table(history_table)
st.caption("Показаны последние 100 записей. Полная история доступна в Excel.")


def make_excel_file(data: pd.DataFrame) -> bytes:
    export = data[
        CSV_COLUMNS + ["quality_issue", "is_valid"]
    ].copy()
    export["fetched_at"] = pd.to_datetime(
        export["fetched_at"], errors="coerce", utc=True
    ).dt.tz_localize(None)
    export = export.rename(
        columns={
            "fetched_at": "Fetched at (UTC)",
            "symbol": "Symbol",
            "price": "Price",
            "currency": "Currency",
            "unit": "Unit",
            "source_url": "Source URL",
            "status": "Scrape status",
            "error": "Scrape error",
            "quality_issue": "Data quality issue",
            "is_valid": "Valid record",
        }
    )

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        export.to_excel(writer, index=False, sheet_name="Price history")
        worksheet = writer.sheets["Price history"]
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        for cells in worksheet.columns:
            width = max(len(str(cell.value or "")) for cell in cells)
            worksheet.column_dimensions[cells[0].column_letter].width = min(
                width + 2, 60
            )
    return output.getvalue()


st.download_button(
    label="⬇️ Download as Excel",
    data=make_excel_file(raw),
    file_name=f"commodity_prices_{datetime.now().strftime('%Y%m%d')}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

st.caption(
    "Ошибочные попытки и записи с несовпадающей валютой/единицей сохраняются "
    "в истории, но не отображаются на карточках и графиках как корректные цены."
)
