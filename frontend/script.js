const API = "http://127.0.0.1:8000";

let token = sessionStorage.getItem("retail_token") || "";
let products = [];
let sales = [];
let purchases = [];
let expenses = [];
let saleCart = [];
let scannedInvoiceDraft = null;
let manualPurchaseProducts = [];
let manualPurchaseSuppliers = [];
let invoiceDraft = null;
let invoiceSuppliers = [];

const $ = (id) => document.getElementById(id);

function money(value) {
    return "₹" + Number(value || 0).toLocaleString("en-IN", {
        maximumFractionDigits: 2
    });
}

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#39;"
    })[char]);
}

async function api(path, options = {}) {
    const response = await fetch(API + path, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            ...options.headers
        }
    });

    const data = await response.json().catch(() => ({}));

    if (response.status === 401) {
        logout();
        throw new Error("Session expired. Please sign in again.");
    }

    if (!response.ok) {
        throw new Error(data.detail || "Request failed");
    }

    return data;
}

function showNotice(message) {
    $("notice").textContent = message;
    $("notice").classList.remove("hidden");
}

function hideNotice() {
    $("notice").classList.add("hidden");
}

function showDashboard() {
    $("login-screen").classList.add("hidden");
    $("dashboard").classList.remove("hidden");
    loadDashboard();
}

function logout() {
    token = "";
    sessionStorage.removeItem("retail_token");
    $("dashboard").classList.add("hidden");
    $("login-screen").classList.remove("hidden");
}

// LOGIN
$("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("login-error").textContent = "";

    const button = event.submitter;
    button.disabled = true;
    button.textContent = "Signing in...";

    try {
        const result = await fetch(API + "/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                business_id: Number($("business-id").value),
                email: $("email").value.trim(),
                password: $("password").value
            })
        });

        const data = await result.json();

        if (!result.ok) {
            throw new Error(data.detail || "Login failed");
        }

        token = data.access_token;
        sessionStorage.setItem("retail_token", token);
        $("password").value = "";
        showDashboard();

    } catch (error) {
        $("login-error").textContent = error.message;
    } finally {
        button.disabled = false;
        button.textContent = "Sign In";
    }
});

// REGISTER FORM TOGGLE
$("show-register").addEventListener("click", (event) => {
    event.preventDefault();

    $("login-form").classList.add("hidden");
    $("register-toggle").classList.add("hidden");
    $("register-section").classList.remove("hidden");
    $("login-error").textContent = "";
});

$("back-to-login").addEventListener("click", () => {
    $("register-section").classList.add("hidden");
    $("login-form").classList.remove("hidden");
    $("register-toggle").classList.remove("hidden");
    $("register-message").textContent = "";
});

// REGISTER NEW BUSINESS
$("register-form").addEventListener("submit", async (event) => {
    event.preventDefault();

    const button = event.submitter;
    const message = $("register-message");

    button.disabled = true;
    button.textContent = "Creating account...";
    message.textContent = "";

    try {
        const response = await fetch(API + "/auth/register", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                business_name: $("register-business-name").value.trim(),
                name: $("register-name").value.trim(),
                email: $("register-email").value.trim(),
                password: $("register-password").value
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Registration failed");
        }

        message.textContent =
            `Account created successfully! Your Business ID is: ${data.business_id}. Please save it and login.`;

        message.style.color = "green";

        $("business-id").value = data.business_id;
        $("email").value = data.email;

        $("register-form").reset();

    } catch (error) {
        message.textContent = error.message;
        message.style.color = "red";
    } finally {
        button.disabled = false;
        button.textContent = "Create Account";
    }
});



$("logout-btn").addEventListener("click", logout);

// NAVIGATION
function navigate(page) {
    document.querySelectorAll(".page").forEach(section => {
        section.classList.add("hidden");
    });

    const target = $("page-" + page);
    if (!target) return;

    target.classList.remove("hidden");

    document.querySelectorAll(".nav-link").forEach(link => {
        link.classList.toggle("active", link.dataset.page === page);
    });

    const titles = {
        overview: "Dashboard Overview",
        inventory: "Inventory Management",
        sales: "Sales Management",
        purchases: "Purchase Management",
        expenses: "Expense Management",
        assistant: "AI Business Assistant"
    };

    $("page-title").textContent = titles[page] || "Dashboard";
}

document.querySelectorAll(".nav-link").forEach(link => {
    link.addEventListener("click", event => {
        event.preventDefault();
        navigate(link.dataset.page);
    });
});

document.querySelectorAll("[data-goto]").forEach(button => {
    button.addEventListener("click", () => navigate(button.dataset.goto));
});

// LOAD DASHBOARD
async function loadDashboard() {
    hideNotice();

    try {
        const results = await Promise.allSettled([
            api("/products/"),
            api("/sales/"),
            api("/sales/summary"),
            api("/purchases/"),
            api("/expenses/"),
            api("/business/profit"),
            api("/analytics/sales-trends"),
            api("/analytics/best-sellers"),
            api("/analytics/reorder-suggestions"),
            api("/analytics/business-health"),
            api("/analytics/product-profitability")

        ]);

        const failed = [];

        function getResult(index, fallback, label) {
            if (results[index].status === "fulfilled") {
                return results[index].value;
            }
            failed.push(label);
            return fallback;
        }

        const productData = getResult(0, {}, "Products");
        const salesData = getResult(1, [], "Sales");
        const summary = getResult(2, {}, "Sales summary");
        const purchaseData = getResult(3, [], "Purchases");
        const expenseData = getResult(4, {}, "Expenses");
        const profitData = getResult(5, {}, "Profit");
        const trendsData = getResult(6, { trends: [] }, "Sales trends");
        const bestSellersData = getResult(7, { best_sellers: [] }, "Best sellers");
        const reorderData = getResult(8, { suggestions: [] }, "Reorder suggestions");
        const healthData = getResult(9, {}, "Business health");
        const profitabilityData = getResult(10, { products: [] }, "Product profitability");

        products = Array.isArray(productData)
            ? productData : productData.products || [];

        sales = Array.isArray(salesData)
            ? salesData : salesData.sales || [];

        purchases = Array.isArray(purchaseData)
            ? purchaseData : purchaseData.purchases || [];

        expenses = Array.isArray(expenseData)
            ? expenseData : expenseData.expenses || [];

        updateOverview(summary, profitData);
        renderSalesTrends(trendsData);
        renderBestSellers(bestSellersData);
        renderReorderSuggestions(reorderData);
        renderBusinessHealth(healthData);
        renderProductProfitability(profitabilityData);
        renderInventory(products);
        renderSales(summary);
        renderSaleForm();
        renderPurchases();
        renderExpenses(expenseData);

        if (failed.length) {
            showNotice("Some data could not load: " + failed.join(", ") +
                ". Check the corresponding API.");
        }

    } catch (error) {
        showNotice(error.message);
    }
}

function updateOverview(summary, profit) {
    const revenue = Number(summary.total_revenue || 0);
    const cost = Number(summary.total_cost || 0);
    const gross = Number(profit.gross_profit ?? summary.total_profit ?? 0);
    const expense = Number(profit.total_expenses || 0);
    const net = Number(profit.net_profit ?? gross - expense);

    $("stat-revenue").textContent = money(revenue);
    $("stat-profit").textContent = money(net);
    $("stat-sales").textContent = summary.total_sales ?? sales.length;
    $("stat-products").textContent = products.length;

    $("finance-revenue").textContent = money(revenue);
    $("finance-cost").textContent = money(cost);
    $("finance-gross").textContent = money(gross);
    $("finance-expenses").textContent = money(expense);
    $("finance-net").textContent = money(net);

    $("overview-products").innerHTML = productTable(products.slice(0, 5));
}
function renderBusinessHealth(data) {
    const hasData =
        data.health_score !== null &&
        data.health_score !== undefined;

    const score = hasData
        ? Math.max(0, Math.min(100, Number(data.health_score)))
        : null;

    $("health-score").textContent = hasData ? score : "--";
    $("health-status").textContent =
        data.health_status || "Unknown";

    $("health-margin").textContent = hasData
        ? `${Number(data.profit_margin_percent || 0).toFixed(1)}%`
        : "--";

    $("health-inventory").textContent = hasData
        ? `${Number(data.inventory_risk_percent || 0).toFixed(1)}%`
        : "--";

    $("health-expenses").textContent = hasData
        ? `${Number(data.expense_pressure_percent || 0).toFixed(1)}%`
        : "--";

    $("health-progress-bar").style.width =
        hasData ? `${score}%` : "0%";

    const recommendations = data.recommendations || [];

    $("health-recommendations").innerHTML = recommendations.length
        ? recommendations.map(item => `
            <div class="health-recommendation">
                <strong>${escapeHTML(item.title || "Recommendation")}</strong>
                <p>${escapeHTML(item.action || "")}</p>
            </div>
        `).join("")
        : '<p class="muted">No recommendations available.</p>';
}
function renderProductProfitability(data) {
    const products = data.products || [];
    const target = $("product-profitability-panel");

    if (!target) return;

    const soldProducts = products.filter(
        product => Number(product.units_sold || 0) > 0
    );

    const unsoldProducts = products.filter(
        product => Number(product.units_sold || 0) <= 0
    );

    if (!products.length) {
        target.innerHTML =
            '<p class="muted">No product data available yet.</p>';
        return;
    }

    target.innerHTML = `
        <h4>Top Performing Products</h4>

        ${soldProducts.length ? `
            <div class="profitability-list">
                ${soldProducts.map(product => `
                    <div class="profitability-item">
                        <div class="profitability-info">
                            <strong>${escapeHTML(product.product_name)}</strong>
                            <span>${Number(product.units_sold)} units sold</span>
                        </div>
                        <div class="profitability-numbers">
                            <strong>${money(Number(product.gross_profit || 0))}</strong>
                            <span>${Number(product.profit_margin_percent || 0).toFixed(1)}% margin</span>
                        </div>
                    </div>
                `).join("")}
            </div>
        ` : '<p class="muted">No sales recorded yet.</p>'}

        <h4 style="margin-top:20px;">Products With No Sales</h4>

        ${unsoldProducts.length ? `
            <div class="profitability-list">
                ${unsoldProducts.map(product => `
                    <div class="profitability-item">
                        <div class="profitability-info">
                            <strong>${escapeHTML(product.product_name)}</strong>
                            <span>${escapeHTML(product.sku || "-")}</span>
                        </div>
                        <div class="profitability-numbers">
                            <strong>₹0</strong>
                            <span>No sales yet</span>
                        </div>
                    </div>
                `).join("")}
            </div>
        ` : '<p class="muted">All products have recorded sales.</p>'}
    `;
}

function renderSalesTrends(data) {
    const rows = data.trends || [];
    const target = $("sales-trends-panel");

    if (!target) return;

    const existingChart = Chart.getChart("salesTrendsChart");
    if (existingChart) {
        existingChart.destroy();
    }

    if (!rows.length) {
        target.innerHTML = '<p class="muted">No sales recorded yet.</p>';
        return;
    }

    const labels = rows.map(row =>
        String(row.date || "-").replace(
            /&amp;#x([0-9a-f]+);/gi,
            (_, code) => String.fromCharCode(parseInt(code, 16))
        )
    );

    const revenue = rows.map(row => Number(row.revenue || 0));
    const profit = rows.map(row => Number(row.profit || 0));

    target.innerHTML = `
        <div style="position:relative; width:100%; height:280px;">
            <canvas id="salesTrendsChart"></canvas>
        </div>
    `;

    new Chart($("salesTrendsChart"), {
        data: {
            labels: labels,
            datasets: [
                {
                    type: "bar",
                    label: "Revenue",
                    data: revenue,
                    backgroundColor: "rgba(99, 91, 219, 0.75)",
                    borderRadius: 6,
                    order: 2
                },
                {
                    type: "line",
                    label: "Profit",
                    data: profit,
                    borderColor: "#16A085",
                    backgroundColor: "#16A085",
                    borderWidth: 3,
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    tension: 0.35,
                    fill: false,
                    order: 1
                }
            ]
        },

        options: {
            responsive: true,
            maintainAspectRatio: false,

            interaction: {
                mode: "index",
                intersect: false
            },

            plugins: {
                legend: {
                    position: "bottom"
                },

                tooltip: {
                    callbacks: {
                        label: function(context) {
                            return context.dataset.label + ": " +
                                money(context.parsed.y);
                        }
                    }
                }
            },

            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        callback: function(value) {
                            return "₹" + Number(value).toLocaleString("en-IN");
                        }
                    }
                },

                x: {
                    grid: {
                        display: false
                    }
                }
            }
        }
    });
}


function renderBestSellers(data) {
    const rows = data.best_sellers || [];
    const target = $("best-sellers-panel");

    if (!target) return;

    const existingChart = Chart.getChart("bestSellersChart");
    if (existingChart) {
        existingChart.destroy();
    }

    if (!rows.length) {
        target.innerHTML = '<p class="muted">No sales data available yet.</p>';
        return;
    }

    const topProducts = rows.slice(0, 5);

    const chartColors = [
        "#635BDB",
        "#16A085",
        "#F59E0B",
        "#EC4899",
        "#3B82F6"
    ];

    target.innerHTML = `
        <div style="
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 24px;
            flex-wrap: wrap;
            padding: 12px 0;
        ">
            <div style="
                position: relative;
                width: 220px;
                height: 220px;
            ">
                <canvas id="bestSellersChart"></canvas>
            </div>

            <div style="
                flex: 1;
                min-width: 180px;
            ">
                ${topProducts.map((row, index) => `
                    <div style="
                        display: flex;
                        align-items: center;
                        gap: 9px;
                        margin-bottom: 16px;
                    ">
                        <span style="
                            width: 11px;
                            height: 11px;
                            border-radius: 50%;
                            flex-shrink: 0;
                            background: ${chartColors[index]};
                        "></span>

                        <div style="flex: 1; min-width: 0;">
                            <strong style="
                                display: block;
                                font-size: 13px;
                            ">
                                ${escapeHTML(row.name || "-")}
                            </strong>

                            <small class="muted">
                                ${Number(row.units_sold || 0)} units sold
                            </small>
                        </div>

                        <strong style="font-size: 12px;">
                            ${money(row.revenue)}
                        </strong>
                    </div>
                `).join("")}
            </div>
        </div>
    `;

    new Chart($("bestSellersChart"), {
        type: "doughnut",

        data: {
            labels: topProducts.map(row => row.name || "Product"),

            datasets: [{
                data: topProducts.map(
                    row => Number(row.units_sold || 0)
                ),
                backgroundColor: chartColors.slice(0, topProducts.length),
                borderWidth: 3,
                borderColor: "#ffffff",
                hoverOffset: 8
            }]
        },

        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "68%",

            plugins: {
                legend: {
                    display: false
                },

                tooltip: {
                    callbacks: {
                        label: function(context) {
                            return context.label + ": " +
                                context.parsed + " units sold";
                        }
                    }
                }
            }
        }
    });
}
function renderReorderSuggestions(data) {
    const rows = data.suggestions || [];
    const target = $("reorder-panel");

    if (!rows.length) {
        target.innerHTML = '<p class="muted">All products are sufficiently stocked.</p>';
        return;
    }

    target.innerHTML = `
        <div class="reorder-list">
            ${rows.map(row => {
                const outOfStock = Number(row.current_stock || 0) <= 0;
                const quantity = Number(row.suggested_order_quantity || 0);

                const priority = outOfStock
                    ? "OUT OF STOCK"
                    : quantity > 0
                        ? "LOW STOCK"
                        : "AT THRESHOLD";

                return `
                    <div class="reorder-item">
                        <div class="reorder-info">
                            <strong>${escapeHTML(row.product_name || "-")}</strong>
                            <span>${Number(row.current_stock || 0)} ${escapeHTML(row.unit || "")} available</span>
                        </div>

                        <span class="reorder-badge ${outOfStock ? "critical" : quantity > 0 ? "warning" : "normal"}">
                            ${priority}
                        </span>

                        <div class="reorder-quantity">
                            ${quantity > 0
                                ? `Suggested order: <strong>${quantity} ${escapeHTML(row.unit || "")}</strong>`
                                : "No additional order required"}
                        </div>
                    </div>
                `;
            }).join("")}
        </div>
    `;
}
// INVENTORY
// INVENTORY
function productTable(items) {
    if (!items.length) return '<p class="muted">No products found.</p>';

    return `
        <table>
            <thead>
                <tr>
                    <th>Product</th>
                    <th>SKU</th>
                    <th>Stock</th>
                    <th>Price</th>
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
                ${items.map(p => `
                    <tr>
                        <td><strong>${escapeHTML(p.name)}</strong></td>
                        <td>${escapeHTML(p.sku || "-")}</td>
                        <td class="${Number(p.stock_quantity) <= Number(p.low_stock_limit) ? "stock-low" : "stock-ok"}">
                            ${escapeHTML(p.stock_quantity)} ${escapeHTML(p.unit || "")}
                        </td>
                        <td>${money(p.selling_price)}</td>
                        <td>
                            <button class="edit-product-btn secondary-btn" data-id="${p.id}">Edit</button>
                            <button class="delete-product-btn secondary-btn" data-id="${p.id}">Delete</button>
                        </td>
                    </tr>
                `).join("")}
            </tbody>
        </table>`;
}

function renderInventory(items) {
    const lowStockItems = items.filter(product =>
        Number(product.stock_quantity) <= Number(product.low_stock_limit)
    );

    let alertHTML = "";

    if (lowStockItems.length > 0) {
        alertHTML = `
            <div class="stat-card" style="margin-bottom: 20px;">
                <h3>⚠️ Low Stock Alerts (${lowStockItems.length})</h3>

                ${lowStockItems.map(product => {
                    const stock = Number(product.stock_quantity);
                    const outOfStock = stock <= 0;

                    return `
                        <p style="margin: 10px 0;">
                            <strong>${escapeHTML(product.name)}</strong>
                            — ${stock} ${escapeHTML(product.unit || "pcs")}
                            <span style="color: ${outOfStock ? '#dc2626' : '#d97706'};">
                                ${outOfStock ? "OUT OF STOCK" : "LOW STOCK"}
                            </span>
                            <small>
                                (Limit: ${product.low_stock_limit})
                            </small>
                        </p>
                    `;
                }).join("")}
            </div>
        `;
    }

    $("inventory-table").innerHTML =
        alertHTML + productTable(items);
}




$("product-search").addEventListener("input", event => {
    const query = event.target.value.toLowerCase();

    renderInventory(products.filter(p =>
        [p.name, p.sku, p.category].some(value =>
            String(value || "").toLowerCase().includes(query)
        )
    ));
});

// EDIT PRODUCT
$("inventory-table").addEventListener("click", async event => {
    const editBtn = event.target.closest(".edit-product-btn");
    const deleteBtn = event.target.closest(".delete-product-btn");

    if (editBtn) {
        const id = Number(editBtn.dataset.id);
        const product = products.find(p => Number(p.id) === id);

        if (!product) return;

        const name = prompt("Product name:", product.name);
        if (name === null) return;

        const selling = prompt("Selling price:", product.selling_price);
        if (selling === null) return;

        const purchase = prompt("Purchase price:", product.purchase_price);
        if (purchase === null) return;

        const stock = prompt("Stock quantity:", product.stock_quantity);
        if (stock === null) return;

        try {
            await api(`/products/${id}`, {
                method: "PUT",
                body: JSON.stringify({
                    ...product,
                    name: name.trim(),
                    selling_price: Number(selling),
                    purchase_price: Number(purchase),
                    stock_quantity: Number(stock)
                })
            });

            alert("Product updated successfully!");
            await loadDashboard();
        } catch (error) {
            alert(error.message);
        }
    }

    if (deleteBtn) {
        const id = Number(deleteBtn.dataset.id);
        const product = products.find(p => Number(p.id) === id);

        if (!product) return;

        if (!confirm(`Delete ${product.name}?`)) return;

        try {
            await api(`/products/${id}`, {
                method: "DELETE"
            });

            alert("Product deleted successfully!");
            await loadDashboard();
        } catch (error) {
            alert(error.message);
        }
    }
});

$("load-products").addEventListener("click", loadDashboard);
// ADD NEW PRODUCT
$("add-new-product-btn").addEventListener("click", async () => {
    const status = $("new-product-status");

    const product = {
        name: $("new-product-name").value.trim(),
        sku: $("new-product-sku").value.trim() || null,
        category: $("new-product-category").value.trim() || null,
        purchase_price: Number($("new-product-purchase").value),
        selling_price: Number($("new-product-selling").value),
        stock_quantity: Number($("new-product-stock").value),
        low_stock_limit: Number($("new-product-limit").value),
        unit: $("new-product-unit").value.trim() || "pcs"
    };

    if (!product.name) {
        status.textContent = "Product name is required.";
        return;
    }

    if (
        ["new-product-purchase", "new-product-selling", "new-product-stock", "new-product-limit"]
        .some(id => $(id).value.trim() === "")
    ) {
        status.textContent = "Please fill all price and stock fields.";
        return;
    }

    if (
        ![product.purchase_price, product.selling_price, product.stock_quantity, product.low_stock_limit]
        .every(value => Number.isFinite(value) && value >= 0)
    ) {
        status.textContent = "Enter valid non-negative numbers.";
        return;
    }

    try {
        await api("/products/", {
            method: "POST",
            body: JSON.stringify(product)
        });

        status.textContent = "Product added successfully!";

        [
            "new-product-name",
            "new-product-sku",
            "new-product-category",
            "new-product-purchase",
            "new-product-selling",
            "new-product-stock"
        ].forEach(id => $(id).value = "");

        $("new-product-limit").value = "5";
        $("new-product-unit").value = "pcs";

        await loadDashboard();

    } catch (error) {
        status.textContent = error.message;
    }
});
// BULK PRODUCT IMPORT (CSV / EXCEL)
$("import-products").addEventListener("click", async () => {
    const fileInput = $("product-import-file");
    const status = $("import-status");
    const button = $("import-products");

    const file = fileInput.files[0];

    if (!file) {
        status.textContent = "Please select a CSV or Excel file first.";
        return;
    }

    button.disabled = true;
    status.textContent = "Importing products...";

    try {
        const formData = new FormData();
        formData.append("file", file);

        const response = await fetch(API + "/products/import", {
            method: "POST",
            headers: {
                Authorization: `Bearer ${token}`
            },
            body: formData
        });

        const data = await response.json().catch(() => ({}));

        if (response.status === 401) {
            logout();
            throw new Error("Session expired. Please sign in again.");
        }

        if (!response.ok) {
            throw new Error(data.detail || "Import failed");
        }

        status.textContent =
            `Import complete! Imported: ${data.imported}, Skipped: ${data.skipped}.`;

        if (data.errors && data.errors.length) {
            status.textContent += " Check skipped rows for errors.";
            console.log("Import errors:", data.errors);
        }

        fileInput.value = "";
        await loadDashboard();

    } catch (error) {
        status.textContent = "Error: " + error.message;
    } finally {
        button.disabled = false;
    }
});

// SALES
function renderSales(summary) {
    $("sales-count").textContent = summary.total_sales ?? sales.length;
    $("sales-revenue").textContent = money(summary.total_revenue);
    $("sales-cost").textContent = money(summary.total_cost);
    $("sales-profit").textContent = money(summary.total_profit);

    if (!sales.length) {
        $("sales-table").innerHTML = '<p class="muted">No sales recorded yet.</p>';
        return;
    }

    $("sales-table").innerHTML = `
        <table>
            <thead><tr><th>Sale ID</th><th>Invoice</th><th>Amount</th><th>Date</th></tr></thead>
            <tbody>${sales.map(s => `
                <tr>
                    <td>#${escapeHTML(s.id)}</td>
                    <td>${escapeHTML(s.invoice_number || "-")}</td>
                    <td>${money(s.total_amount)}</td>
                    <td>${escapeHTML(s.sale_date || s.created_at || "-")}</td>
                </tr>
            `).join("")}</tbody>
        </table>`;
}
// NEW SALE
function renderSaleForm() {
    const select = $("sale-product");

    select.innerHTML = `
        <option value="">Select a product</option>
        ${products.map(product => `
            <option value="${product.id}"
                ${Number(product.stock_quantity) <= 0 ? "disabled" : ""}>
                ${escapeHTML(product.name)}
                (Stock: ${product.stock_quantity} ${escapeHTML(product.unit || "pcs")})
                - ${money(product.selling_price)}
            </option>
        `).join("")}
    `;

    renderSaleCart();
}

function renderSaleCart() {
    const container = $("sale-cart");
    let total = 0;

    if (!saleCart.length) {
        container.innerHTML = '<p class="muted">No products added yet.</p>';
    } else {
        container.innerHTML = saleCart.map(item => {
            const subtotal = item.price * item.quantity;
            total += subtotal;

            return `
                <div class="sale-cart-item">
                    <span>
                        <strong>${escapeHTML(item.name)}</strong>
                        <br>
                        ${item.quantity} × ${money(item.price)}
                        = ${money(subtotal)}
                    </span>
                    <button type="button"
                        class="secondary-btn remove-sale-item"
                        data-id="${item.product_id}">
                        Remove
                    </button>
                </div>
            `;
        }).join("");

        container.querySelectorAll(".remove-sale-item").forEach(button => {
            button.addEventListener("click", () => {
                saleCart = saleCart.filter(
                    item => item.product_id !== Number(button.dataset.id)
                );
                renderSaleCart();
            });
        });
    }

    $("sale-total").textContent = "Total: " + money(total);
}

$("add-sale-item").addEventListener("click", () => {
    const productId = Number($("sale-product").value);
    const quantity = Number($("sale-quantity").value);
    const status = $("sale-status");

    status.textContent = "";

    const product = products.find(p => p.id === productId);

    if (!product) {
        status.textContent = "Please select a product.";
        return;
    }

    if (!Number.isFinite(quantity) || quantity <= 0) {
        status.textContent = "Enter a valid quantity.";
        return;
    }

    const existing = saleCart.find(item => item.product_id === productId);
    const alreadyAdded = existing ? existing.quantity : 0;

    if (alreadyAdded + quantity > Number(product.stock_quantity)) {
        status.textContent = `Only ${product.stock_quantity} units available.`;
        return;
    }

    if (existing) {
        existing.quantity += quantity;
    } else {
        saleCart.push({
            product_id: product.id,
            name: product.name,
            price: Number(product.selling_price),
            quantity
        });
    }

    $("sale-quantity").value = 1;
    renderSaleCart();
});

$("create-sale-btn").addEventListener("click", async () => {
    const button = $("create-sale-btn");
    const status = $("sale-status");

    if (!saleCart.length) {
        status.textContent = "Add at least one product first.";
        return;
    }

    button.disabled = true;
    status.textContent = "Saving sale...";

    try {
        const result = await api("/sales/", {
            method: "POST",
            body: JSON.stringify({
                items: saleCart.map(item => ({
                    product_id: item.product_id,
                    quantity: item.quantity
                }))
            })
        });

        saleCart = [];
        renderSaleCart();

        status.textContent =
            `Sale saved! Invoice: ${result.invoice_number}`;

        await loadDashboard();

    } catch (error) {
        status.textContent = "Error: " + error.message;
    } finally {
        button.disabled = false;
    }
});

// PURCHASES

// PURCHASES
function renderPurchases() {
    ensureInvoiceScannerUI();

    if (!purchases.length) {
        $("purchases-table").innerHTML =
            '<p class="muted">No purchases recorded yet.</p>';
        return;
    }

    $("purchases-table").innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Purchase ID</th>
                    <th>Invoice</th>
                    <th>Supplier</th>
                    <th>Total</th>
                </tr>
            </thead>
            <tbody>
                ${purchases.map(p => `
                    <tr>
                        <td>#${escapeHTML(p.id)}</td>
                        <td>${escapeHTML(p.invoice_number || "-")}</td>
                        <td>${escapeHTML(p.supplier_name || "-")}</td>
                        <td>${money(p.total_amount)}</td>
                    </tr>
                `).join("")}
            </tbody>
        </table>`;
}


// INVOICE SCANNER UI

    

// INVOICE SCANNER + MANUAL PURCHASE UI
function ensureInvoiceScannerUI() {
    const table = $("purchases-table");

    if (!table || $("invoice-scanner-panel")) return;

    table.insertAdjacentHTML("beforebegin", `
        <div id="invoice-scanner-panel" class="panel">
            <h3>Supplier Invoice Scanner</h3>
            <p class="muted">
                Upload a supplier invoice PDF or image.
                Review extracted details before saving.
            </p>

            <input type="file" id="invoice-file"
                accept=".pdf,.jpg,.jpeg,.png,.webp">

            <button id="scan-invoice-btn" class="secondary-btn">
                Scan Invoice
            </button>

            <p id="invoice-scan-status" class="muted"></p>
            <div id="invoice-preview"></div>

            <button id="confirm-invoice-btn" disabled>
                Confirm Purchase
            </button>
        </div>

                <div id="manual-purchase-panel" class="panel">
            <h3>Manual Purchase Entry</h3>
            <p class="muted">
                Create a purchase manually when invoice scanning
                is unavailable.
            </p>

            <div class="purchase-form-grid">
                <div class="purchase-field">
                    <label for="manual-supplier">Existing Supplier (Optional)</label>
                    <select id="manual-supplier">
                        <option value="">No supplier selected</option>
                    </select>
                </div>

                <div class="purchase-field">
                    <label for="manual-supplier-name">Supplier Name (Optional)</label>
                    <input
                        id="manual-supplier-name"
                        type="text"
                        placeholder="Enter a new supplier name"
                    >
                </div>

                <div class="purchase-field">
                    <label for="manual-invoice-number">Invoice Number</label>
                    <input id="manual-invoice-number"
                        placeholder="Enter invoice number">
                </div>
            </div>

            <div id="manual-purchase-items"></div>

            <div class="purchase-actions">
                <button type="button" id="add-manual-item" class="secondary-btn">
                    + Add Product
                </button>

                <button type="button" id="save-manual-purchase">
                    Save Purchase
                </button>
            </div>

            <p id="manual-purchase-status" class="muted"></p>
        </div>
    `);

    $("confirm-invoice-btn").addEventListener(
        "click", confirmScannedInvoice
    );

    $("scan-invoice-btn").addEventListener(
        "click", scanSupplierInvoice
    );

    $("add-manual-item").addEventListener(
        "click", addManualPurchaseRow
    );

    $("save-manual-purchase").addEventListener(
        "click", saveManualPurchase
    );

    loadManualPurchaseOptions();
}

async function loadManualPurchaseOptions() {
    try {
        const [supplierData, productData] = await Promise.all([
            api("/purchases/suppliers/"),
            api("/products/")
        ]);

        manualPurchaseSuppliers = Array.isArray(supplierData)
    ? supplierData.filter((supplier, index, list) =>
        index === list.findIndex(item =>
            item.name.trim().toLowerCase() ===
            supplier.name.trim().toLowerCase()
        )
    )
    : [];

        manualPurchaseProducts = Array.isArray(productData)
            ? productData
            : (productData.products || []);

        $("manual-supplier").innerHTML =
            '<option value="">Select supplier</option>' +
            manualPurchaseSuppliers.map(s => `
                <option value="${s.id}">
                    ${escapeHTML(s.name)}
                </option>
            `).join("");

        if (!manualPurchaseProducts.length) {
            $("manual-purchase-status").textContent =
                "No products found in inventory.";
            return;
        }

        addManualPurchaseRow();

    } catch (error) {
        $("manual-purchase-status").textContent =
            "Could not load suppliers/products: " + error.message;
    }
}

function addManualPurchaseRow() {
    const container = $("manual-purchase-items");

    const row = document.createElement("div");
    row.className = "manual-purchase-row";

    row.innerHTML = `
        <select class="manual-product">
            <option value="">Select product</option>
            ${manualPurchaseProducts.map(p => `
                <option value="${p.id}">
                    ${escapeHTML(p.name)}
                </option>
            `).join("")}
        </select>

        <input class="manual-quantity"
            type="number" min="0.01" step="any"
            placeholder="Quantity">

        <input class="manual-price"
            type="number" min="0" step="any"
            placeholder="Unit purchase price">

        <button type="button" class="secondary-btn remove-manual-row">
            Remove
        </button>
    `;

    row.querySelector(".remove-manual-row").addEventListener(
        "click", () => row.remove()
    );

    container.appendChild(row);
}


async function saveManualPurchase() {
    const status = $("manual-purchase-status");
    const button = $("save-manual-purchase");

    let supplierId = Number($("manual-supplier").value) || null;
    const supplierName = $("manual-supplier-name").value.trim();

    const invoiceNumber =
        $("manual-invoice-number").value.trim();

    const rows = [
        ...$("manual-purchase-items").querySelectorAll(
            ".manual-purchase-row"
        )
    ];

    const items = rows.map(row => ({
        product_id: Number(row.querySelector(".manual-product").value),
        quantity: Number(row.querySelector(".manual-quantity").value),
        purchase_price: Number(row.querySelector(".manual-price").value)
    }));

    if (!items.length || items.some(item =>
        !item.product_id ||
        !Number.isFinite(item.quantity) ||
        item.quantity <= 0 ||
        !Number.isFinite(item.purchase_price) ||
        item.purchase_price < 0
    )) {
        status.textContent =
            "Please select products and enter valid quantities and prices.";
        return;
    }

    button.disabled = true;

    try {
        // Add new supplier only when a name is entered
        if (supplierName) {
            const existingSupplier = manualPurchaseSuppliers.find(
                s => s.name.trim().toLowerCase() === supplierName.toLowerCase()
            );

            if (existingSupplier) {
                supplierId = existingSupplier.id;
            } else {
                const newSupplier = await api("/purchases/suppliers/", {
                    method: "POST",
                    body: JSON.stringify({
                        name: supplierName,
                        phone: null,
                        email: null
                    })
                });

                supplierId = newSupplier.supplier_id;
            }
        }

        const result = await api("/purchases/", {
            method: "POST",
            body: JSON.stringify({
                supplier_id: supplierId,
                invoice_number: invoiceNumber || null,
                items
            })
        });

        status.textContent =
            `Purchase #${result.purchase_id} created successfully!`;

        $("manual-supplier").value = "";
        $("manual-supplier-name").value = "";
        $("manual-invoice-number").value = "";
        $("manual-purchase-items").innerHTML = "";

        addManualPurchaseRow();

        await loadDashboard();

    } catch (error) {
        status.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}




// SCAN SUPPLIER INVOICE
async function scanSupplierInvoice() {
    const file = $("invoice-file").files[0];
    const status = $("invoice-scan-status");
    const preview = $("invoice-preview");
    const button = $("scan-invoice-btn");

    scannedInvoiceDraft = null;
    $("confirm-invoice-btn").disabled = true;
    preview.innerHTML = "";

    if (!file) {
        status.textContent = "Please select an invoice file.";
        return;
    }

    if (file.size > 10 * 1024 * 1024) {
        status.textContent = "File size must be below 10 MB.";
        return;
    }

    button.disabled = true;
    status.textContent = "Scanning invoice...";

    try {
        const formData = new FormData();
        formData.append("file", file);

        const response = await fetch(API + "/purchases/scan-invoice", {
            method: "POST",
            headers: {
                Authorization: `Bearer ${token}`
            },
            body: formData
        });

        const data = await response.json();

        if (response.status === 401) {
            logout();
            throw new Error("Session expired. Please sign in again.");
        }

        if (!response.ok) {
            throw new Error(data.detail || "Invoice scanning failed.");
        }

        scannedInvoiceDraft = data;

        const supplierMatched = Boolean(data.matched_supplier?.id);
        const allProductsMatched =
            Array.isArray(data.items) &&
            data.items.length > 0 &&
            data.items.every(item => item.matched_product?.id);

        preview.innerHTML = `
            <h4>Extracted Invoice Details</h4>
            <p><strong>Invoice:</strong>
                ${escapeHTML(data.invoice_number || "Not detected")}
            </p>
            <p><strong>Supplier:</strong>
                ${escapeHTML(data.supplier_name || "Not detected")}
            </p>
            <p><strong>Matched supplier:</strong>
                <span id="matched-supplier-name">
                    ${escapeHTML(data.matched_supplier?.name || "Not matched")}
                </span>
            </p>
            ${!supplierMatched ? `
                <div class="purchase-field">
                    <label for="invoice-new-supplier-name">Add Supplier (Optional)</label>
                    <input id="invoice-new-supplier-name"
                        type="text"
                        value="${escapeHTML(data.supplier_name || "")}"
                        placeholder="Enter supplier name">
                    <button type="button" id="add-invoice-supplier-btn">
                        Add Supplier
                    </button>
                </div>
            ` : ""}

            <table>
                <thead>
                    <tr>
                        <th>Product</th>
                        <th>Quantity</th>
                        <th>Price</th>
                        <th>Match</th>
                    </tr>
                </thead>
                <tbody>
                    ${(data.items || []).map(item => `
                        <tr>
                            <td>${escapeHTML(item.product_name)}</td>
                            <td>${escapeHTML(item.quantity)}</td>
                            <td>${money(item.purchase_price)}</td>
                            <td>${escapeHTML(item.matched_product?.name || "Not matched")}</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        `;
                const addSupplierButton = $("add-invoice-supplier-btn");

        if (addSupplierButton) {
            addSupplierButton.addEventListener("click", async () => {
                const input = $("invoice-new-supplier-name");
                const supplierName = input.value.trim();

                if (!supplierName) {
                    status.textContent = "Please enter supplier name.";
                    return;
                }

                addSupplierButton.disabled = true;

                try {
                    const result = await api("/purchases/suppliers/", {
                        method: "POST",
                        body: JSON.stringify({
                            name: supplierName
                        })
                    });

                    scannedInvoiceDraft.matched_supplier = {
                        id: result.supplier_id,
                        name: supplierName
                    };

                    $("matched-supplier-name").textContent = supplierName;
                    input.disabled = true;
                    addSupplierButton.textContent = "Supplier Added";

                    status.textContent = "Supplier added successfully.";

                } catch (error) {
                    status.textContent = error.message;
                    addSupplierButton.disabled = false;
                }
            });
        }
        if (allProductsMatched) {
            $("confirm-invoice-btn").disabled = false;
            status.textContent = "Scan complete. Supplier is optional. Review before confirming.";
        } else {
            status.textContent =
                "Some supplier or products could not be matched. Add or match them before creating this purchase.";
        }

    } catch (error) {
        status.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}


// CONFIRM SCANNED PURCHASE
async function confirmScannedInvoice() {
    if (!scannedInvoiceDraft) return;

    const data = scannedInvoiceDraft;
    const button = $("confirm-invoice-btn");

   if (
    !data.items?.length ||
    !data.items.every(item => item.matched_product?.id)
) {
    $("invoice-scan-status").textContent =
        "All products must be matched before confirming.";
    return;
}

    button.disabled = true;

    try {
        const result = await api("/purchases/", {
            method: "POST",
            body: JSON.stringify({
                supplier_id: data.matched_supplier.id|| null,
                invoice_number: data.invoice_number || null,
                items: data.items.map(item => ({
                    product_id: item.matched_product.id,
                    quantity: Number(item.quantity),
                    purchase_price: Number(item.purchase_price)
                }))
            })
        });

        $("invoice-scan-status").textContent =
            `Purchase #${result.purchase_id} created successfully!`;

        scannedInvoiceDraft = null;
        $("invoice-preview").innerHTML = "";
        $("invoice-file").value = "";

        await loadDashboard();

    } catch (error) {
        $("invoice-scan-status").textContent = error.message;
    } finally {
        button.disabled = false;
    }
}


// EXPENSES
function renderExpenses(data) {
    const total = expenses.reduce((sum, expense) => sum + Number(expense.amount || 0), 0);

    $("expense-summary").innerHTML = `
        <article class="stat-card">
            <p>Total Expenses</p>
            <h2>${money(total)}</h2>
        </article>
        <article class="stat-card">
            <p>Expense Records</p>
            <h2>${expenses.length}</h2>
        </article>`;

    if (!expenses.length) {
        $("expenses-table").innerHTML =
            '<p class="muted">No expenses recorded yet.</p>';
        return;
    }

    $("expenses-table").innerHTML = `
        <table>
            <thead>
                <tr><th>Title</th><th>Category</th><th>Amount</th><th>Date</th></tr>
            </thead>
            <tbody>${expenses.map(e => `
                <tr>
                    <td>${escapeHTML(e.title)}</td>
                    <td>${escapeHTML(e.category)}</td>
                    <td>${money(e.amount)}</td>
                    <td>${escapeHTML(e.expense_date || "-")}</td>
                </tr>
            `).join("")}</tbody>
        </table>`;
}

$("load-expenses").addEventListener("click", loadDashboard);
$("refresh-btn").addEventListener("click", loadDashboard);
// ADD NEW EXPENSE
$("add-expense-btn").addEventListener("click", async () => {
    const title = $("expense-title").value.trim();
    const category = $("expense-category").value;
    const amount = Number($("expense-amount").value);
    const description = $("expense-description").value.trim();

    const status = $("expense-status");
    const button = $("add-expense-btn");

    status.textContent = "";

    if (!title || !category || !Number.isFinite(amount) || amount <= 0) {
        status.textContent = "Please enter valid expense details.";
        return;
    }

    button.disabled = true;
    status.textContent = "Saving expense...";

    try {
        const result = await api("/expenses/", {
            method: "POST",
            body: JSON.stringify({
                title,
                category,
                amount,
                description: description || null
            })
        });

        $("expense-title").value = "";
        $("expense-category").value = "";
        $("expense-amount").value = "";
        $("expense-description").value = "";

        status.textContent = result.message || "Expense saved successfully!";

        await loadDashboard();

    } catch (error) {
        status.textContent = "Error: " + error.message;
    } finally {
        button.disabled = false;
    }
});

// GEMINI CHATBOT
function addMessage(message, type) {
    const box = $("chat-box");
    const element = document.createElement("div");

    element.className = type === "user" ? "user-message" : "bot-message";
    element.textContent = message;

    box.appendChild(element);
    box.scrollTop = box.scrollHeight;

    return element;
}

function getChatSession() {
    let id = localStorage.getItem("sessionId");

    if (!id) {
        id = crypto.randomUUID();
        localStorage.setItem("sessionId", id);
    }

    return id;
}

function restoreChat() {
    const history = JSON.parse(localStorage.getItem("chatHistory") || "[]");
    history.forEach(item => addMessage(item.message, item.type));
}

$("chat-form").addEventListener("submit", async event => {
    event.preventDefault();

    const message = $("message").value.trim();
    if (!message) return;

    $("message").value = "";
    addMessage(message, "user");

    const history = JSON.parse(localStorage.getItem("chatHistory") || "[]");
    history.push({ message, type: "user" });
    localStorage.setItem("chatHistory", JSON.stringify(history));

    const loading = addMessage("Thinking...", "bot");

    try {
        const response = await fetch(API + "/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Authorization: `Bearer ${token}`
            },
            body: JSON.stringify({
                message,
                session_id: getChatSession()
            })
        });

        const data = await response.json();

        if (response.status === 401) {
            logout();
            throw new Error("Session expired. Please sign in again.");
        }

        if (!response.ok) {
            throw new Error(data.detail || "Chat failed");
        }

        loading.textContent = data.reply;

        history.push({ message: data.reply, type: "bot" });
        localStorage.setItem("chatHistory", JSON.stringify(history));

    } catch (error) {
        loading.textContent = "Error: " + error.message;
    }
});

$("reset-chat").addEventListener("click", async () => {
    try {
        const response = await fetch(API + "/reset", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Authorization: `Bearer ${token}`
            },
            body: JSON.stringify({
                session_id: getChatSession()
            })
        });

        if (!response.ok) {
            throw new Error("Could not reset conversation");
        }

        localStorage.removeItem("chatHistory");
        localStorage.removeItem("sessionId");

        $("chat-box").innerHTML = "";
        addMessage("Conversation reset. How can I help?", "bot");

    } catch (error) {
        console.error(error);
        showNotice(error.message);
    }
});

// RESTORE SESSION
if (token) {
    showDashboard();
}

restoreChat();

ensureInvoiceScannerUI();