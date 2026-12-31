"use strict";

const chartKeyToElement = {
    top_products: "chart-top-products",
    product_revenue_share: "chart-product-revenue-share",
    product_units_revenue: "chart-product-units-revenue",
    category_revenue: "chart-category-revenue",
    category_contribution: "chart-category-contribution",
    category_monthly_trend: "chart-category-monthly-trend",
    stacked_category_products: "chart-stacked-category-products",
    revenue_trend: "chart-revenue-trend",
    month_over_month_growth: "chart-month-over-month-growth",
};

let lastSignature = null;
let selectedPeriod = "monthly";

function filterParams() {
    const params = new URLSearchParams();
    const values = {
        dataset: document.getElementById("dataset").value,
        start_date: document.getElementById("start-date").value,
        end_date: document.getElementById("end-date").value,
        category: document.getElementById("category").value,
        product: document.getElementById("product").value,
        region: document.getElementById("region").value,
        period: selectedPeriod,
    };
    Object.entries(values).forEach(([key, value]) => {
        if (value) params.set(key, value);
    });
    return params;
}

function formatCurrency(value) {
    return new Intl.NumberFormat(undefined, {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: 2,
    }).format(value);
}

async function refreshDashboard(force = false) {
    const loading = document.getElementById("chart-loading");
    loading.classList.remove("d-none");
    try {
        const params = filterParams();
        const response = await fetch(`/api/dashboard-data/?${params.toString()}`, {
            headers: {"X-Requested-With": "XMLHttpRequest"},
        });
        if (!response.ok) throw new Error(`Dashboard request failed: ${response.status}`);

        const payload = await response.json();
    const signature = [
        payload.row_count,
        payload.last_updated || "",
        params.toString(),
    ].join("|");

        if (!force && signature === lastSignature) return;
        lastSignature = signature;

    document.getElementById("kpi-total-revenue").textContent =
        formatCurrency(payload.kpis.total_revenue);
    document.getElementById("kpi-total-orders").textContent =
        payload.kpis.total_orders.toLocaleString();
    document.getElementById("kpi-total-units").textContent =
        payload.kpis.total_units.toLocaleString();
    document.getElementById("kpi-average-order-value").textContent =
        formatCurrency(payload.kpis.average_order_value);
    document.getElementById("kpi-top-product").textContent = payload.kpis.top_product;
    document.getElementById("kpi-top-category").textContent = payload.kpis.top_category;

    if (payload.last_updated) {
        const date = new Date(payload.last_updated);
        document.getElementById("last-updated").textContent =
            `Last updated ${date.toLocaleTimeString()}`;
    } else {
        document.getElementById("last-updated").textContent = "No uploaded data";
    }

        Object.entries(chartKeyToElement).forEach(([key, elementId]) => {
            const image = document.getElementById(elementId);
            if (payload.charts[key]) {
                image.src = `data:image/png;base64,${payload.charts[key]}`;
            }
        });
    } finally {
        loading.classList.add("d-none");
    }
}

document.querySelectorAll(".filter-control").forEach((control) => {
    control.addEventListener("change", () => {
        refreshDashboard(true).catch(console.error);
    });
});

document.querySelectorAll("#trend-toggle button").forEach((button) => {
    button.addEventListener("click", () => {
        document.querySelectorAll("#trend-toggle button").forEach((item) =>
            item.classList.remove("active")
        );
        button.classList.add("active");
        selectedPeriod = button.dataset.period;
        refreshDashboard(true).catch(console.error);
    });
});

refreshDashboard(true).catch(console.error);
setInterval(() => refreshDashboard(false).catch(console.error), 5000);
