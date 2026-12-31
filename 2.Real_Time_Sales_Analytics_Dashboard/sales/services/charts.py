"""Matplotlib chart builders for the sales dashboard."""

import base64
import io
from typing import Iterable

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

PALETTE = [
    "#4F46E5",
    "#06B6D4",
    "#10B981",
    "#F59E0B",
    "#EF4444",
    "#8B5CF6",
    "#EC4899",
    "#64748B",
]

SHARED_FIGSIZE = (8, 5)
TITLE_SIZE = 12
LABEL_SIZE = 9
TICK_SIZE = 8


def _empty_placeholder(title: str) -> str:
    """Return a base64 PNG containing an empty-state chart."""
    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    ax.text(0.5, 0.5, "No data available", ha="center", va="center", fontsize=LABEL_SIZE + 3)
    ax.set_title(title, fontsize=TITLE_SIZE, fontweight="bold")
    ax.set_axis_off()
    fig.tight_layout()
    return _encode(fig)


def _encode(fig) -> str:
    """Encode and close a matplotlib figure as a base64 PNG."""
    buffer = io.BytesIO()
    try:
        fig.savefig(buffer, format="png", dpi=120, bbox_inches="tight")
        buffer.seek(0)
        return base64.b64encode(buffer.getvalue()).decode("ascii")
    finally:
        plt.close(fig)
        buffer.close()


def _style_axis(ax, title: str, xlabel: str = "", ylabel: str = "") -> None:
    """Apply the dashboard's consistent chart styling."""
    ax.set_title(title, fontsize=TITLE_SIZE, fontweight="bold", pad=12)
    ax.set_xlabel(xlabel, fontsize=LABEL_SIZE)
    ax.set_ylabel(ylabel, fontsize=LABEL_SIZE)
    ax.tick_params(axis="both", labelsize=TICK_SIZE)
    ax.grid(axis="y", alpha=0.18)
    ax.tick_params(axis="x", labelrotation=45)


def top_products(dataframe: pd.DataFrame) -> str:
    """Create a horizontal bar chart of top products by revenue."""
    if dataframe.empty:
        return _empty_placeholder("Top 10 Products by Revenue")

    values = dataframe.groupby("product", as_index=True)["revenue"].sum().nlargest(10)
    values = values.sort_values()
    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    ax.barh(values.index, values.values, color=PALETTE[0])
    _style_axis(ax, "Top 10 Products by Revenue", ylabel="Product", xlabel="Revenue")
    ax.grid(axis="x", alpha=0.18)
    fig.tight_layout()
    return _encode(fig)


def product_revenue_share(dataframe: pd.DataFrame) -> str:
    """Create a donut chart with the top eight products and Others."""
    if dataframe.empty:
        return _empty_placeholder("Product Revenue Share")

    values = dataframe.groupby("product")["revenue"].sum().sort_values(ascending=False)
    top = values.head(8)
    others = values.iloc[8:].sum()
    if others > 0:
        top.loc["Others"] = others

    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    percentages = top / top.sum() * 100
    labels = [label if value >= 4 else "" for label, value in percentages.items()]
    ax.pie(
        top.values,
        labels=labels,
        autopct=lambda value: f"{value:.1f}%" if value >= 4 else "",
        startangle=90,
        colors=PALETTE,
        wedgeprops={"width": 0.42, "edgecolor": "white"},
        textprops={"fontsize": TICK_SIZE},
    )
    ax.legend(top.index, loc="center left", bbox_to_anchor=(1.02, 0.5), fontsize=TICK_SIZE)
    ax.set_title("Product Revenue Share", fontsize=TITLE_SIZE, fontweight="bold")
    ax.axis("equal")
    fig.tight_layout()
    return _encode(fig)


def product_units_revenue(dataframe: pd.DataFrame) -> str:
    """Create grouped bars for product units sold and revenue."""
    if dataframe.empty:
        return _empty_placeholder("Product Units vs Revenue")

    grouped = dataframe.groupby("product").agg(
        quantity=("quantity", "sum"),
        revenue=("revenue", "sum"),
    ).nlargest(10, "revenue")

    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    x = range(len(grouped))
    width = 0.38
    units = ax.bar(
        [position - width / 2 for position in x],
        grouped["quantity"],
        width,
        label="Units sold",
        color=PALETTE[1],
    )
    revenue_ax = ax.twinx()
    revenue = revenue_ax.bar(
        [position + width / 2 for position in x],
        grouped["revenue"],
        width,
        label="Revenue",
        color=PALETTE[0],
    )
    ax.set_xticks(list(x), grouped.index)
    ax.tick_params(axis="both", labelsize=TICK_SIZE)
    ax.set_xlabel("Product", fontsize=LABEL_SIZE)
    ax.set_ylabel("Units sold", fontsize=LABEL_SIZE, color=PALETTE[1])
    revenue_ax.set_ylabel("Revenue", fontsize=LABEL_SIZE, color=PALETTE[0])
    revenue_ax.tick_params(axis="y", labelsize=TICK_SIZE)
    ax.set_title("Product-wise Units vs Revenue", fontsize=TITLE_SIZE, fontweight="bold", pad=12)
    ax.grid(axis="y", alpha=0.18)
    ax.legend([units, revenue], ["Units sold", "Revenue"], loc="upper left")
    fig.tight_layout()
    return _encode(fig)


def category_revenue(dataframe: pd.DataFrame) -> str:
    """Create a revenue bar chart by category."""
    if dataframe.empty:
        return _empty_placeholder("Revenue by Category")

    values = dataframe.groupby("category")["revenue"].sum().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    ax.bar(values.index, values.values, color=PALETTE[2])
    _style_axis(ax, "Revenue by Category", xlabel="Category", ylabel="Revenue")
    fig.tight_layout()
    return _encode(fig)


def category_contribution(dataframe: pd.DataFrame) -> str:
    """Create a pie chart showing category contribution."""
    if dataframe.empty:
        return _empty_placeholder("Category Contribution")

    values = dataframe.groupby("category")["revenue"].sum().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    ax.pie(
        values.values,
        labels=values.index,
        autopct="%1.1f%%",
        startangle=90,
        colors=PALETTE,
        wedgeprops={"edgecolor": "white"},
    )
    ax.set_title("Category Contribution", fontsize=TITLE_SIZE, fontweight="bold")
    ax.axis("equal")
    fig.tight_layout()
    return _encode(fig)


def category_monthly_trend(dataframe: pd.DataFrame) -> str:
    """Create a multi-line chart of monthly category revenue."""
    if dataframe.empty:
        return _empty_placeholder("Category-wise Monthly Revenue")

    work = dataframe.copy()
    work["month"] = work["date"].dt.to_period("M").astype(str)
    grouped = work.groupby(["month", "category"])["revenue"].sum().unstack(fill_value=0)

    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    for index, category in enumerate(grouped.columns):
        ax.plot(
            grouped.index,
            grouped[category],
            marker="o",
            linewidth=2,
            color=PALETTE[index % len(PALETTE)],
            label=category,
        )
    ax.legend()
    _style_axis(ax, "Category-wise Monthly Revenue", xlabel="Month", ylabel="Revenue")
    fig.tight_layout()
    return _encode(fig)


def stacked_category_products(dataframe: pd.DataFrame) -> str:
    """Create a stacked bar chart of top products within each category."""
    if dataframe.empty:
        return _empty_placeholder("Top Products within Categories")

    category_totals = dataframe.groupby("category")["revenue"].sum()
    top_categories = category_totals.nlargest(6).index
    work = dataframe[dataframe["category"].isin(top_categories)]

    grouped = work.groupby(["category", "product"])["revenue"].sum()
    top_products = (
        grouped.groupby(level="product", group_keys=False)
        .sum()
        .nlargest(8)
        .index
    )
    work = work[work["product"].isin(top_products)]
    pivot = work.pivot_table(
        index="category",
        columns="product",
        values="revenue",
        aggfunc="sum",
        fill_value=0,
    )

    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    pivot.plot(kind="bar", stacked=True, ax=ax, color=PALETTE)
    ax.legend(title="Product", bbox_to_anchor=(1.02, 1), loc="upper left")
    _style_axis(ax, "Top Products within Categories", xlabel="Category", ylabel="Revenue")
    fig.tight_layout()
    return _encode(fig)


def revenue_trend(dataframe: pd.DataFrame, period: str = "monthly") -> str:
    """Create a daily, weekly, or monthly revenue trend line chart."""
    title_by_period = {
        "daily": "Daily Revenue Trend",
        "weekly": "Weekly Revenue Trend",
        "monthly": "Monthly Revenue Trend",
    }
    title = title_by_period.get(period, title_by_period["monthly"])
    if dataframe.empty:
        return _empty_placeholder(title)

    work = dataframe.copy()
    if period == "daily":
        work["period"] = work["date"].dt.to_period("D").astype(str)
    elif period == "weekly":
        work["period"] = work["date"].dt.to_period("W").astype(str)
    else:
        work["period"] = work["date"].dt.to_period("M").astype(str)

    values = work.groupby("period")["revenue"].sum()
    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    ax.plot(values.index, values.values, marker="o", linewidth=2.5, color=PALETTE[0])
    ax.fill_between(range(len(values)), values.values, alpha=0.12, color=PALETTE[0])
    ax.set_xticks(range(len(values)), values.index)
    _style_axis(ax, title, xlabel=period.capitalize(), ylabel="Revenue")
    fig.tight_layout()
    return _encode(fig)


def month_over_month_growth(dataframe: pd.DataFrame) -> str:
    """Create a month-over-month revenue growth percentage bar chart."""
    if dataframe.empty:
        return _empty_placeholder("Month-over-Month Growth")

    work = dataframe.copy()
    work["month"] = work["date"].dt.to_period("M").astype(str)
    monthly = work.groupby("month")["revenue"].sum().sort_index()
    growth = monthly.pct_change().fillna(0) * 100

    fig, ax = plt.subplots(figsize=SHARED_FIGSIZE)
    colors = [PALETTE[2] if value >= 0 else PALETTE[4] for value in growth]
    ax.bar(growth.index, growth.values, color=colors)
    ax.axhline(0, color="#334155", linewidth=1)
    _style_axis(ax, "Month-over-Month Growth", xlabel="Month", ylabel="Growth (%)")
    fig.tight_layout()
    return _encode(fig)
