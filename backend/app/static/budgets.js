/* Sumptus — budgets mensuels par catégorie (appelé par app.js : utilise $, state, fmtEUR…) */
"use strict";

let budgetMonth = null; // null = mois en cours

/* "2026-12" décalé de n mois */
function shiftMonth(month, n) {
  const [y, m] = month.split("-").map(Number);
  const index = y * 12 + m - 1 + n;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
}

function currentMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function budgetRow(name, color, spent, budget, total = false) {
  const ratio = spent / budget;
  const left = Math.round((budget - spent) * 100) / 100;
  const level = left < 0 ? "over" : ratio >= 0.8 ? "near" : "ok";
  const text = left < 0 ? t("⚠️ dépassé de {amount}", { amount: fmtEUR(-left) }) : t("reste {amount}", { amount: fmtEUR(left) });
  return `
    <div class="budget-row ${level}${total ? " total" : ""}">
      <div class="budget-head"><span>${name}</span>
        <span><b>${fmtEUR(spent)}</b> <span class="muted">${t("sur {amount}", { amount: fmtEUR(budget) })}</span></span></div>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.min(ratio, 1) * 100}%;background:${color}"></div></div>
      <div class="budget-left">${text}</div>
    </div>`;
}

function renderBudgets() {
  const cats = state.categories.filter((c) => c.budget);
  $("#budget-panel").classList.toggle("hidden", !cats.length);
  if (!cats.length) return;
  const month = budgetMonth || currentMonth();
  const [y, m] = month.split("-").map(Number);
  $("#budget-month").textContent = LANGUAGES[lang].months
    ? `${LANGUAGES[lang].months[m - 1]} ${y}`
    : new Date(y, m - 1, 1).toLocaleDateString(locale, { month: "long", year: "numeric" });
  $("#budget-next").disabled = month >= currentMonth();

  const spent = new Map((state.stats.by_category_month || [])
    .filter((r) => r.month === month).map((r) => [r.cid, r.total]));
  const rows = cats.map((c) => ({ ...c, spent: spent.get(c.id) || 0 }))
    .sort((a, b) => b.spent / b.budget - a.spent / a.budget);
  const sum = (key) => rows.reduce((s, r) => s + r[key], 0);
  $("#budget-list").innerHTML =
    rows.map((c) => budgetRow(`${escapeHtml(c.icon)} ${escapeHtml(c.name)}`, escapeHtml(c.color), c.spent, c.budget)).join("") +
    (rows.length > 1 ? budgetRow(t("Ensemble des budgets"), "var(--accent)", sum("spent"), sum("budget"), true) : "");
}

function moveBudgetMonth(n) {
  const month = shiftMonth(budgetMonth || currentMonth(), n);
  budgetMonth = month >= currentMonth() ? null : month;
  renderBudgets();
}
