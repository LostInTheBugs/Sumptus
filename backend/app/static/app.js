/* Sumptus — logique front */
"use strict";

const $ = (sel) => document.querySelector(sel);

translatePage(); // i18n.js : avant tout affichage
setupLanguageChoice();

const state = {
  members: [],
  accounts: [],
  categories: [],
  expenses: [],
  recurring: [],
  balance: null,
  stats: null,
  settings: { default_split_mode: "equal", default_shares: [] },
  labelCategories: {},
  filterMonth: null,
  editingExpense: null,
  labels: [],
  dashView: "years",
  dashLabelFilter: "",
  catEvoCat: null,
  catEvoView: "months",
  sort: { col: "date", dir: "desc" },
  filters: {
    category: { on: false, ids: new Set() },
    paidBy: { on: false, ids: new Set() },
    amount: { on: false, min: "", max: "" },
    date: { on: false, from: "", to: "" },
  },
};

const fmtEUR = (v) => {
  if (document.body.classList.contains("discreet")) return "•••";
  return new Intl.NumberFormat(locale, { style: "currency", currency: "EUR" }).format(v || 0);
};

const fmtDate = (iso) => {
  const [y, m, d] = iso.split("-");
  return new Date(y, m - 1, d).toLocaleDateString(locale, { day: "2-digit", month: "2-digit", year: "numeric" });
};

/* Couleurs des séries annuelles + mois abrégés (partagés par les graphiques) */
const YEAR_PALETTE = ["#4f8ef7", "#35c07a", "#f7b731", "#ef5b6d", "#a55eea", "#fd9644", "#20bf6b", "#45aaf2"];
const MONTHS = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Aoû", "Sep", "Oct", "Nov", "Déc"].map((m) => t(m));

/* Montant pour les infobulles/axes des graphiques (indépendant du mode discret, les graphiques sont floutés) */
const fmtChartEUR = (v) => new Intl.NumberFormat(locale, { style: "currency", currency: "EUR", maximumFractionDigits: 2 }).format(v || 0);
const fmtAxisEUR = (v) => new Intl.NumberFormat(locale, { style: "currency", currency: "EUR", minimumFractionDigits: 0 }).format(v);

async function api(path, opts = {}) {
  const res = await fetch("/api" + path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    if (res.status === 401 && typeof showLogin === "function") showLogin(); // auth.js
    let msg = res.statusText;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") msg = tServer(data.detail);
      else if (Array.isArray(data.detail)) {
        msg = data.detail.map((d) => `${(d.loc || []).slice(1).join(".")} : ${d.msg}`).join(" · ");
      } else if (data.detail) msg = JSON.stringify(data.detail);
    } catch (e) {}
    throw new Error(msg);
  }
  return res.status === 204 ? null : res.json();
}

/* ---------- Navigation ---------- */
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tabpage").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $("#tab-" + btn.dataset.tab).classList.add("active");
    if (btn.dataset.tab === "charts") renderCharts();
    if (btn.dataset.tab === "details") renderDetails();
  });
});

/* ---------- Mode discret ---------- */
const DISCREET_KEY = "sumptus_discreet";

function isDiscreet() {
  return document.body.classList.contains("discreet");
}

function applyDiscreetState() {
  const on = localStorage.getItem(DISCREET_KEY) === "1";
  document.body.classList.toggle("discreet", on);
  const btn = $("#discreet-toggle");
  btn.classList.toggle("active", on);
  btn.textContent = on ? t("👁️ Discret") : t("🙈 Mode discret");
  return on;
}

function setDiscreet(on) {
  localStorage.setItem(DISCREET_KEY, on ? "1" : "0");
  applyDiscreetState();
  renderAll();
}

$("#discreet-toggle").addEventListener("click", () => setDiscreet(!isDiscreet()));

/* ---------- Chargement global ---------- */
async function loadAll() {
  const [members, accounts, categories, expenses, balance, stats, settings, labels, labelCats, recurring] = await Promise.all([
    api("/members"), api("/accounts"), api("/categories"), api("/expenses"),
    api("/balance"), api("/stats"), api("/settings"), api("/stats/labels"), api("/label-categories"),
    api("/recurring"),
  ]);
  state.members = members;
  state.accounts = accounts;
  state.categories = categories;
  state.expenses = expenses;
  state.balance = balance;
  state.stats = stats;
  state.settings = settings;
  state.recurring = recurring;
  state.labels = labels;
  state.labelCategories = labelCats.mapping || {};
  renderAll();
}

function renderAll() {
  renderDashboard();
  renderBudgets();
  renderDetails();
  renderExpenses();
  renderRecurring();
  renderSettings();
  $("#footer-status").textContent = tn(state.expenses.length, "{n} dépense", "{n} dépenses")
    + " · " + tn(state.members.length, "{n} membre", "{n} membres");
}

/* ---------- Dashboard ---------- */
function renderDashboard() {
  const s = state.stats;
  const cards = $("#dash-cards");
  const month = new Date().toISOString().slice(0, 7);
  const cur = (s.by_month || []).find((m) => m.month === month);
  const total = s.totals?.total || 0;
  const avg = (s.by_month?.length || 0) > 0 ? total / s.by_month.length : 0;
  cards.innerHTML = `
    <div class="card"><div class="label">${t("Total dépensé")}</div><div class="value">${fmtEUR(total)}</div>
      <div class="sub">${tn(s.totals?.count ?? 0, "{n} dépense", "{n} dépenses")}</div></div>
    <div class="card"><div class="label">${t("Ce mois-ci")}</div><div class="value">${fmtEUR(cur?.total || 0)}</div>
      <div class="sub">${tn(cur?.n ?? 0, "{n} dépense", "{n} dépenses")}</div></div>
    <div class="card"><div class="label">${t("Moyenne / mois")}</div><div class="value">${fmtEUR(avg)}</div></div>
  `;

  // Balance
  const bal = state.balance;
  const el = $("#dash-balance");
  if (!bal.members.length) {
    el.innerHTML = `<p class="muted">${t("Ajoute des membres et des dépenses pour voir la balance.")}</p>`;
  } else {
    el.innerHTML = `
      <table>
        <thead><tr><th>${t("Membre")}</th><th class="num">${t("A payé")}</th><th class="num">${t("Devait")}</th><th class="num">${t("Solde")}</th></tr></thead>
        <tbody>
          ${bal.members.map((m) => `
            <tr>
              <td><span class="dot" style="background:${m.color}"></span>${escapeHtml(m.name)}</td>
              <td class="num">${fmtEUR(m.paid)}</td>
              <td class="num">${fmtEUR(m.owed)}</td>
              <td class="num ${m.balance >= 0 ? "debt-ok" : "debt-bad"}">${isDiscreet() ? fmtEUR(m.balance) : `${m.balance >= 0 ? "+" : ""}${fmtEUR(m.balance)}`}</td>
            </tr>`).join("")}
        </tbody>
      </table>
      ${bal.debts.length ? `<h3 style="font-size:13px;margin:12px 0 6px;color:var(--muted)">${t("Remboursements")}</h3><table>
        <tbody>${bal.debts.map((d) => `
          <tr><td>${escapeHtml(d.from_name)}</td><td class="num">→</td><td>${escapeHtml(d.to_name)}</td>
          <td class="num"><b>${fmtEUR(d.amount)}</b></td></tr>`).join("")}
        </tbody></table>` : `<p class="muted" style="margin-top:8px">${t("✅ Tout est équilibré !")}</p>`}`;
  }

}

/* ---------- Détails : par catégorie / par mois / par libellé ---------- */
function renderDetails() {
  const s = state.stats;
  // Catégories
  const curCats = s.detail ? s.detail.by_category : s.by_category;
  const curTotal = s.detail ? s.detail.total : (s.totals?.total || 0);
  $("#dash-cat-period").textContent = s.detail ? `(${s.detail.month})` : t("(tout)");
  const catEl = $("#dash-categories");
  if (!curCats.length) {
    catEl.innerHTML = `<p class="muted">${t("Aucune dépense.")}</p>`;
  } else {
    catEl.innerHTML = curCats.map((c) => `
      <div class="bar-row">
        <span class="bar-label">${c.icon} ${escapeHtml(c.name)}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${curTotal ? (c.total / curTotal) * 100 : 0}%;background:${c.color}"></div></div>
        <span class="bar-val">${fmtEUR(c.total)}</span>
      </div>`).join("");
  }

  // Par mois : 2 vues au choix (année par ligne / barres groupées par année)
  renderDashMonths(s);
  renderDashLabels();
  renderCatEvo();
}

/* ---------- Détails : Par mois (années / mois) ---------- */
let dashMonthlyChart = null;

function renderDashMonths(s) {
  const months = s.by_month || [];
  const byYear = {};
  months.forEach((m) => {
    const y = m.month.slice(0, 4);
    (byYear[y] = byYear[y] || { total: 0, n: 0 }).total += m.total;
    byYear[y].n += m.n;
  });
  const years = Object.keys(byYear).sort();
  const view = state.dashView;
  $("#dash-years").classList.toggle("hidden", view !== "years");
  $("#dash-month-chart").classList.toggle("hidden", view !== "months");

  // Vue 1 : 1 ligne = 1 an
  const yearsEl = $("#dash-years");
  if (!years.length) {
    yearsEl.innerHTML = `<p class="muted">${t("Aucune donnée.")}</p>`;
  } else {
    yearsEl.innerHTML = `<table>
      <thead><tr><th>${t("Année")}</th><th class="num">${t("Dépensé")}</th><th class="num">${t("Nb")}</th><th class="num">${t("Évolution")}</th></tr></thead>
      <tbody>${years.map((y, i) => {
        const d = byYear[y];
        const prev = i > 0 ? byYear[years[i - 1]].total : null;
        const evol = prev ? ((d.total - prev) / prev) * 100 : null;
        return `<tr>
          <td><b>${y}</b></td>
          <td class="num">${fmtEUR(d.total)}</td>
          <td class="num">${d.n}</td>
          <td class="num">${evol === null ? '<span class="muted">—</span>'
            : `<span class="${evol >= 0 ? "debt-bad" : "debt-ok"}">${t("{n} %", { n: (evol >= 0 ? "+" : "") + evol.toLocaleString(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) })}</span>`}</td>
        </tr>`;
      }).join("")}</tbody></table>`;
  }

  // Vue 2 : barres groupées — 12 mois en abscisse, une barre par année
  if (view === "months") {
    const palette = YEAR_PALETTE;
    const byMonth = {};
    months.forEach((m) => { byMonth[m.month] = m.total; });
    dashMonthlyChart?.destroy();
    dashMonthlyChart = null;
    // ne crée le graphique que si le panneau est visible (sinon canvas 0x0)
    if (getComputedStyle($("#chart-dash-monthly")).display !== "none") {
      dashMonthlyChart = new Chart($("#chart-dash-monthly"), {
      type: "bar",
      data: {
        labels: MONTHS,
        datasets: years.map((yr, i) => ({
          label: yr,
          data: MONTHS.map((_, mi) => byMonth[`${yr}-${String(mi + 1).padStart(2, "0")}`] ?? 0),
          backgroundColor: palette[i % palette.length], borderRadius: 4, maxBarThickness: 34,
        })),
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: "#8fa3bf", font: { size: 12 } } },
          tooltip: { backgroundColor: "#1d2a40", titleColor: "#e8eef7", bodyColor: "#e8eef7",
                     borderColor: "#2c3e60", borderWidth: 1,
                     callbacks: { label: (ctx) => ` ${fmtChartEUR(ctx.parsed.y)}` } },
        },
        scales: {
          x: { ticks: { color: "#8fa3bf" }, grid: { color: "#1d2a40" } },
          y: { ticks: { color: "#8fa3bf", callback: fmtAxisEUR }, grid: { color: "#1d2a40" } },
        },
      },
    });
    }
  }
}

/* ---------- Détails : Par libellé ---------- */
function renderDashLabels() {
  const el = $("#dash-labels");
  const labels = state.labels || [];
  if (!labels.length) {
    el.innerHTML = `<p class="muted">${t("Aucune dépense.")}</p>`;
    return;
  }
  const years = [...new Set(labels.flatMap((l) => Object.keys(l.years)))].sort();
  const q = (state.dashLabelFilter || "").toLowerCase();
  const rows = labels.filter((l) => !q || l.label.toLowerCase().includes(q));
  el.innerHTML = `<div class="label-scroll"><table>
    <thead><tr><th>${t("Libellé")}</th><th class="num">${t("Nb")}</th><th class="num">${t("Total")}</th>
      ${years.map((y) => `<th class="num">${y}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((l) => `<tr>
      <td>${escapeHtml(l.label)}</td>
      <td class="num">${l.count}</td>
      <td class="num"><b>${fmtEUR(l.total)}</b></td>
      ${years.map((y) => `<td class="num">${l.years[y] ? fmtEUR(l.years[y]) : '<span class="muted">—</span>'}</td>`).join("")}
    </tr>`).join("")}</tbody></table></div>`;
}

/* ---------- Détails : évolution d'une catégorie (choix de la catégorie, mois ou années) ---------- */
let catEvoChart = null;

function renderCatEvo() {
  const s = state.stats || {};
  const sel = $("#catevo-cat");
  if (!sel) return;
  const empty = $("#catevo-empty");
  const box = $("#chart-catevo").closest(".chart-box");

  // Catégories triées par total dépensé décroissant (celles sans dépense ensuite, par nom)
  const spent = new Map((s.by_category || []).map((c) => [String(c.id), c.total]));
  const cats = [...(state.categories || [])].sort((a, b) =>
    ((spent.get(String(b.id)) ?? -1) - (spent.get(String(a.id)) ?? -1))
    || String(a.name).localeCompare(String(b.name), lang));

  // Reconstruit la liste en conservant la catégorie choisie (sinon la première)
  const wanted = state.catEvoCat != null ? String(state.catEvoCat) : "";
  sel.innerHTML = cats.map((c) => `<option value="${c.id}">${c.icon ? c.icon + " " : ""}${escapeHtml(c.name)}</option>`).join("");
  if (wanted && cats.some((c) => String(c.id) === wanted)) sel.value = wanted;
  else sel.value = cats.length ? String(cats[0].id) : "";
  state.catEvoCat = sel.value || null;

  catEvoChart?.destroy();
  catEvoChart = null;

  // Regroupe les dépenses de la catégorie par année : 12 mois + total et nb annuels
  const rows = (s.by_category_month || []).filter((r) => String(r.cid) === sel.value);
  const byYear = {};
  rows.forEach((r) => {
    const [y, mo] = String(r.month).split("-");
    const e = byYear[y] || (byYear[y] = { months: Array(12).fill(0), counts: Array(12).fill(0), total: 0, n: 0 });
    e.months[Number(mo) - 1] += r.total;
    e.counts[Number(mo) - 1] += r.n;
    e.total += r.total;
    e.n += r.n;
  });
  const years = Object.keys(byYear).sort();

  const hasData = years.length > 0;
  empty.textContent = cats.length ? t("Aucune dépense pour cette catégorie.") : t("Aucune catégorie.");
  empty.classList.toggle("hidden", hasData);
  box.classList.toggle("hidden", !hasData);
  if (!hasData) return;

  const chartTooltip = {
    backgroundColor: "#1d2a40", titleColor: "#e8eef7", bodyColor: "#e8eef7",
    borderColor: "#2c3e60", borderWidth: 1,
  };
  const scales = {
    x: { ticks: { color: "#8fa3bf" }, grid: { color: "#1d2a40" } },
    y: { ticks: { color: "#8fa3bf", callback: (v) => fmtChartEUR(v) }, grid: { color: "#1d2a40" } },
  };

  if (state.catEvoView === "years") {
    // Vue années : une barre par année (couleur de la catégorie)
    const cat = (state.categories || []).find((c) => String(c.id) === sel.value);
    catEvoChart = new Chart($("#chart-catevo"), {
      type: "bar",
      data: {
        labels: years,
        datasets: [{
          label: cat ? cat.name : "Total",
          data: years.map((y) => byYear[y].total),
          backgroundColor: cat?.color || "#4f8ef7",
          borderRadius: 8, maxBarThickness: 90,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: { ...chartTooltip, callbacks: {
            label: (ctx) => ` ${fmtChartEUR(ctx.parsed.y)} · ${tn(byYear[ctx.label].n, "{n} dépense", "{n} dépenses")}` } },
        },
        scales,
      },
    });
  } else {
    // Vue mois : 12 mois en abscisse, une barre par année
    catEvoChart = new Chart($("#chart-catevo"), {
      type: "bar",
      data: {
        labels: MONTHS,
        datasets: years.map((y, i) => ({
          label: y, data: byYear[y].months,
          backgroundColor: YEAR_PALETTE[i % YEAR_PALETTE.length], borderRadius: 4, maxBarThickness: 34,
        })),
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: "#8fa3bf", font: { size: 12 } } },
          tooltip: { ...chartTooltip, callbacks: {
            label: (ctx) => ` ${fmtChartEUR(ctx.parsed.y)} · ${tn(byYear[ctx.dataset.label].counts[ctx.dataIndex], "{n} dépense", "{n} dépenses")}` } },
        },
        scales,
      },
    });
  }
}

/* ---------- Graphiques ---------- */
let charts = {};

function chartDefaults() {
  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { labels: { color: "#8fa3bf", font: { size: 12 } } },
      tooltip: {
        backgroundColor: "#1d2a40", titleColor: "#e8eef7", bodyColor: "#e8eef7",
        borderColor: "#2c3e60", borderWidth: 1,
        callbacks: { label: (ctx) => ` ${fmtChartEUR(ctx.parsed.y ?? ctx.parsed)}` },
      },
    },
    scales: {
      x: { ticks: { color: "#8fa3bf" }, grid: { color: "#1d2a40" } },
      y: { ticks: { color: "#8fa3bf", callback: fmtAxisEUR }, grid: { color: "#1d2a40" } },
    },
  };
}

async function renderCharts() {
  const a = await api("/stats/analytics");
  for (const c of [...a.by_category, ...a.by_category_year]) {
    if (c.cid === null) c.name = t("Autres"); // dépenses sans catégorie
  }
  Object.values(charts).forEach((c) => c?.destroy());
  charts = {};

  // 1. Dépenses par année
  const years = a.by_year.map((y) => y.year);
  charts.years = new Chart($("#chart-years"), {
    type: "bar",
    data: {
      labels: years,
      datasets: [{
        label: t("Total (€)"), data: a.by_year.map((y) => y.total),
        backgroundColor: "#4f8ef7", borderRadius: 8, maxBarThickness: 90,
      }],
    },
    options: { ...chartDefaults(), plugins: { ...chartDefaults().plugins, legend: { display: false } } },
  });

  // 2. Répartition par catégorie (donut)
  charts.categories = new Chart($("#chart-categories"), {
    type: "doughnut",
    data: {
      labels: a.by_category.map((c) => `${c.icon} ${c.name}`),
      datasets: [{
        data: a.by_category.map((c) => c.total),
        backgroundColor: a.by_category.map((c) => c.color),
        borderColor: "#172030", borderWidth: 3,
      }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { position: "right", labels: { color: "#8fa3bf", font: { size: 12 }, boxWidth: 14 } },
        tooltip: { backgroundColor: "#1d2a40", titleColor: "#e8eef7", bodyColor: "#e8eef7",
                   borderColor: "#2c3e60", borderWidth: 1,
                   callbacks: { label: (ctx) => ` ${fmtChartEUR(ctx.parsed)}` } },
      },
    },
  });

  // 3. Évolution mensuelle (une ligne par année)
  const yearsList = [...new Set(a.by_month.map((m) => m.month.slice(0, 4)))].sort();
  const months = [...new Set(a.by_month.map((m) => m.month))].sort();
  const palette = YEAR_PALETTE;
  charts.monthly = new Chart($("#chart-monthly"), {
    type: "line",
    data: {
      labels: months.map((m) => { const [y, mo] = m.split("-"); return `${mo}/${y.slice(2)}`; }),
      datasets: yearsList.map((yr, i) => ({
        label: yr,
        data: months.map((m) => (m.startsWith(yr) ? (a.by_month.find((x) => x.month === m)?.total ?? 0) : null)),
        borderColor: palette[i % palette.length], backgroundColor: palette[i % palette.length] + "33",
        tension: 0.35, fill: true, pointRadius: 3, spanGaps: false,
      })),
    },
    options: { ...chartDefaults(), scales: { ...chartDefaults().scales, x: { ticks: { color: "#8fa3bf", maxRotation: 45 } } } },
  });

  // 4. Par catégorie, par année (barres empilées)
  const catNames = [...new Set(a.by_category_year.map((c) => c.name))];
  const catColors = Object.fromEntries(a.by_category_year.map((c) => [c.name, c.color]));
  charts.catYear = new Chart($("#chart-cat-year"), {
    type: "bar",
    data: {
      labels: years,
      datasets: catNames.map((cn) => ({
        label: cn, data: years.map((yr) => a.by_category_year.find((x) => x.year === yr && x.name === cn)?.total ?? 0),
        backgroundColor: catColors[cn], borderRadius: 3,
      })),
    },
    options: {
      ...chartDefaults(),
      scales: {
        x: { stacked: true, ticks: { color: "#8fa3bf" }, grid: { color: "#1d2a40" } },
        y: { stacked: true, ticks: { color: "#8fa3bf", callback: fmtAxisEUR }, grid: { color: "#1d2a40" } },
      },
    },
  });
}

/* ---------- Formulaire dépense ---------- */
function renderExpenses() {
  // Populate selects (sans écraser la sélection)
  const keep = (sel) => { const v = sel.value; sel.innerHTML = ""; return v; };
  const catSel = $("#exp-category");
  const catVal = keep(catSel);
  catSel.innerHTML = `<option value="">${t("— aucune —")}</option>` +
    state.categories.map((c) => `<option value="${c.id}">${c.icon} ${escapeHtml(c.name)}</option>`).join("");
  catSel.value = catVal;

  const paySel = $("#exp-paidby");
  const payVal = keep(paySel);
  paySel.innerHTML = state.members.map((m) => `<option value="${m.id}">${escapeHtml(m.name)}</option>`).join("");
  paySel.value = payVal;
  if (!paySel.value && paySel.options.length) paySel.selectedIndex = 0; // défaut : premier membre (sinon submit sans payeur → 422)

  renderSplitInputs();

  // Filtre mois
  const fm = $("#exp-filter-month");
  fm.value = state.filterMonth || "";

  closeFilterPopover();
  renderExpenseTable();
}

/* ---------- Liste : tri + filtres par colonne ---------- */
const FILTERABLE_COLS = { date: t("Date"), category: t("Catégorie"), paidBy: t("Payé par"), amount: t("Montant") };

function isAnyColumnFilterActive() {
  const f = state.filters;
  return f.category.on || f.paidBy.on || f.amount.on || f.date.on;
}

function applyColumnFilters(list) {
  const f = state.filters;
  if (f.category.on) {
    list = list.filter((e) => f.category.ids.has(e.category_id) ||
      (f.category.ids.has("__none__") && e.category_id === null));
  }
  if (f.paidBy.on) {
    list = list.filter((e) => f.paidBy.ids.has(e.paid_by));
  }
  if (f.amount.on) {
    const min = parseFloat(f.amount.min);
    const max = parseFloat(f.amount.max);
    list = list.filter((e) => (isNaN(min) || e.amount >= min) && (isNaN(max) || e.amount <= max));
  }
  if (f.date.on) {
    list = list.filter((e) =>
      !(f.date.from && e.date < f.date.from) && !(f.date.to && e.date > f.date.to));
  }
  return list;
}

function applySort(list) {
  const { col, dir } = state.sort;
  return [...list].sort((a, b) => {
    let va, vb;
    if (col === "date") { va = a.date; vb = b.date; }
    else if (col === "label") { va = (a.label || "").toLowerCase(); vb = (b.label || "").toLowerCase(); }
    else if (col === "category") { va = (a.category_name || "").toLowerCase(); vb = (b.category_name || "").toLowerCase(); }
    else if (col === "paidBy") { va = (a.paid_by_name || "").toLowerCase(); vb = (b.paid_by_name || "").toLowerCase(); }
    else { va = a.amount; vb = b.amount; }
    const r = va < vb ? -1 : va > vb ? 1 : 0;
    return dir === "asc" ? r : -r;
  });
}

function colHeader(col, title, filterable) {
  const { col: sc, dir } = state.sort;
  const filtered = state.filters[col]?.on;
  return `<th data-col="${col}">
    <span class="th-label${filtered ? " filtered" : ""}" ${filterable ? `data-filter-col="${col}" title="${t("Filtrer")}"` : ""}>${title}</span>
    <span class="sort-btns">
      <button class="sort-btn${sc === col && dir === "asc" ? " active" : ""}" data-sort="${col}" data-dir="asc" title="${t("Tri croissant")}">▲</button>
      <button class="sort-btn${sc === col && dir === "desc" ? " active" : ""}" data-sort="${col}" data-dir="desc" title="${t("Tri décroissant")}">▼</button>
    </span>
  </th>`;
}

function renderExpenseTable() {
  $("#exp-filter-reset").classList.toggle("hidden", !isAnyColumnFilterActive());

  let list = state.expenses;
  if (state.filterMonth) list = list.filter((e) => e.date.slice(0, 7) === state.filterMonth);
  list = applyColumnFilters(list);
  list = applySort(list);

  const el = $("#expense-list");
  const emptyMsg = `<p class="empty">${isAnyColumnFilterActive()
    ? (state.filterMonth ? t("Aucune dépense ce mois-ci correspondant aux filtres.") : t("Aucune dépense correspondant aux filtres."))
    : (state.filterMonth ? t("Aucune dépense ce mois-ci.") : t("Aucune dépense."))}</p>`;
  el.innerHTML = `<table>
    <thead><tr>
      ${colHeader("date", t("Date"), true)}
      ${colHeader("label", t("Libellé"), false)}
      ${colHeader("category", t("Catégorie"), true)}
      ${colHeader("paidBy", t("Payé par"), true)}
      ${colHeader("amount", t("Montant"), true)}
      <th></th>
    </tr></thead>
    <tbody>${list.length ? list.map((e) => `
      <tr>
        <td>${fmtDate(e.date)}</td>
        <td>${escapeHtml(e.label)}${e.recurring_id ? ` <span title="${t("Dépense récurrente")}">🔁</span>` : ""}${e.account_name ? `<br><span class="muted" style="font-size:11px">${escapeHtml(e.account_name)}</span>` : ""}</td>
        <td>${e.category_name ? `${e.category_icon} ${escapeHtml(e.category_name)}` : '<span class="muted">—</span>'}</td>
        <td>${escapeHtml(e.paid_by_name)}</td>
        <td class="num"><b>${fmtEUR(e.amount)}</b></td>
        <td class="row-actions">
          <button class="small" data-edit="${e.id}" title="${t("Modifier")}">✏️</button>
          <button class="danger" data-del="${e.id}" title="${t("Supprimer")}">✕</button>
        </td>
      </tr>`).join("") : `<tr><td colspan="6">${emptyMsg}</td></tr>`}</tbody>
  </table>`;
  el.querySelectorAll("[data-del]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm(t("Supprimer cette dépense ?"))) return;
      await api("/expenses/" + btn.dataset.del, { method: "DELETE" });
      await loadAll();
    });
  });
  el.querySelectorAll("[data-edit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const e = state.expenses.find((x) => x.id === parseInt(btn.dataset.edit));
      if (e) startEditExpense(e);
    });
  });
  el.querySelectorAll("[data-sort]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      state.sort = { col: btn.dataset.sort, dir: btn.dataset.dir };
      renderExpenseTable();
    });
  });
  el.querySelectorAll("[data-filter-col]").forEach((span) => {
    span.addEventListener("click", (ev) => {
      ev.stopPropagation();
      openFilterPopover(span.dataset.filterCol, span);
    });
  });
}

/* ---------- Popover de filtre par colonne ---------- */
let activeFilterCol = null;

function closeFilterPopover() {
  activeFilterCol = null;
  const pop = $("#filter-popover");
  pop.classList.add("hidden");
  pop.innerHTML = "";
}

function openFilterPopover(col, anchor) {
  closeFilterPopover();
  activeFilterCol = col;
  const pop = $("#filter-popover");
  pop.innerHTML = filterPopoverContent(col);
  bindFilterPopover(col, pop);
  const r = anchor.getBoundingClientRect();
  const popW = 250;
  pop.style.top = (r.bottom + 6) + "px";
  pop.style.left = Math.max(8, Math.min(r.left, window.innerWidth - popW - 8)) + "px";
  pop.classList.remove("hidden");
}

function filterPopoverContent(col) {
  const f = state.filters;
  const head = `<div class="pop-head"><b>${FILTERABLE_COLS[col]}</b><button type="button" class="small" data-f-close title="${t("Fermer")}">✕</button></div>`;
  if (col === "category" || col === "paidBy") {
    const items = col === "category"
      ? state.categories.map((c) => ({ id: c.id, label: `${c.icon} ${escapeHtml(c.name)}` }))
      : state.members.map((m) => ({ id: m.id, label: escapeHtml(m.name) }));
    const sel = f[col].ids;
    const hasUncat = col === "category" && state.expenses.some((e) => e.category_id === null);
    return head + `
      <div class="pop-actions">
        <button type="button" class="small" data-f-all>${t("Tout")}</button>
        <button type="button" class="small" data-f-none>${t("Rien")}</button>
      </div>
      <div class="pop-list">
        ${items.map((it) => `
          <label><input type="checkbox" value="${it.id}" ${sel.has(it.id) ? "checked" : ""}> <span>${it.label}</span></label>`).join("")}
        ${hasUncat ? `<label><input type="checkbox" value="__none__" ${sel.has("__none__") ? "checked" : ""}> <span class="muted">${t("— sans catégorie —")}</span></label>` : ""}
      </div>`;
  }
  if (col === "amount") {
    return head + `
      <label>Min (€) <input type="number" id="f-amount-min" step="0.01" min="0" placeholder="${t("0,00")}" value="${escapeHtml(f.amount.min)}"></label>
      <label>Max (€) <input type="number" id="f-amount-max" step="0.01" min="0" placeholder="∞" value="${escapeHtml(f.amount.max)}"></label>
      <div class="pop-actions" style="margin-top:8px;margin-bottom:0"><button type="button" class="small" data-f-clear>${t("Effacer")}</button></div>`;
  }
  return head + `
    <label>${t("Du")} <input type="date" id="f-date-from" value="${escapeHtml(f.date.from)}"></label>
    <label>${t("Au")} <input type="date" id="f-date-to" value="${escapeHtml(f.date.to)}"></label>
    <div class="pop-actions" style="margin-top:8px;margin-bottom:0"><button type="button" class="small" data-f-clear>${t("Effacer")}</button></div>`;
}

function bindFilterPopover(col, pop) {
  const f = state.filters;
  pop.querySelectorAll("[data-f-close]").forEach((b) => b.addEventListener("click", closeFilterPopover));
  if (col === "category" || col === "paidBy") {
    pop.querySelector("[data-f-all]").addEventListener("click", () => {
      f[col].on = false;
      f[col].ids.clear();
      closeFilterPopover();
      renderExpenseTable();
    });
    pop.querySelector("[data-f-none]").addEventListener("click", () => {
      f[col].on = true;
      f[col].ids.clear();
      renderExpenseTable();
    });
    pop.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
      cb.addEventListener("change", () => {
        f[col].on = true;
        const v = cb.value === "__none__" ? "__none__" : parseInt(cb.value);
        if (cb.checked) f[col].ids.add(v);
        else f[col].ids.delete(v);
        renderExpenseTable();
      });
    });
  } else if (col === "amount") {
    const apply = () => {
      f.amount.min = $("#f-amount-min").value;
      f.amount.max = $("#f-amount-max").value;
      f.amount.on = f.amount.min !== "" || f.amount.max !== "";
      renderExpenseTable();
    };
    pop.querySelectorAll("input").forEach((i) => i.addEventListener("input", apply));
  } else {
    const apply = () => {
      f.date.from = $("#f-date-from").value;
      f.date.to = $("#f-date-to").value;
      f.date.on = f.date.from !== "" || f.date.to !== "";
      renderExpenseTable();
    };
    pop.querySelectorAll("input").forEach((i) => i.addEventListener("change", apply));
  }
  pop.querySelectorAll("[data-f-clear]").forEach((b) => b.addEventListener("click", () => {
    f[col].on = false;
    if (col === "amount") { f.amount.min = ""; f.amount.max = ""; }
    else { f.date.from = ""; f.date.to = ""; }
    closeFilterPopover();
    renderExpenseTable();
  }));
}

document.addEventListener("click", (ev) => {
  if (activeFilterCol && !ev.target.closest("#filter-popover") && !ev.target.closest("[data-filter-col]")) {
    closeFilterPopover();
  }
});
document.addEventListener("scroll", closeFilterPopover, true);

/* ---------- Édition d'une dépense (modal) ---------- */
function startEditExpense(e) { // e.frequency présent = modèle récurrent (recurring.js)
  state.editingExpense = e;
  $("#edit-title").textContent = e.frequency ? t("🔁 Modifier la dépense récurrente") : t("✏️ Modifier la dépense");
  $("#edit-date-name").textContent = e.frequency ? t("Prochaine échéance") : t("Date");
  $("#edit-frequency-row").classList.toggle("hidden", !e.frequency);
  $("#edit-recurring-hint").classList.toggle("hidden", !e.frequency);
  if (e.frequency) $("#edit-frequency").value = e.frequency;
  const catSel = $("#edit-category");
  catSel.innerHTML = `<option value="">${t("— aucune —")}</option>` +
    state.categories.map((c) => `<option value="${c.id}">${c.icon} ${escapeHtml(c.name)}</option>`).join("");
  const paySel = $("#edit-paidby");
  paySel.innerHTML = state.members.map((m) => `<option value="${m.id}">${escapeHtml(m.name)}</option>`).join("");
  $("#edit-date").value = e.date;
  $("#edit-label").value = e.label;
  $("#edit-description").value = e.description || "";
  $("#edit-amount").value = e.amount;
  $("#edit-category").value = e.category_id ?? "";
  $("#edit-paidby").value = e.paid_by;
  $("#edit-split").value = e.split_mode;
  renderEditSplitInputs();
  $("#edit-modal").classList.remove("hidden");
}

function closeEditModal() {
  state.editingExpense = null;
  $("#edit-modal").classList.add("hidden");
}

function renderEditSplitInputs() {
  const mode = $("#edit-split").value;
  $("#edit-split-editor").classList.toggle("hidden", mode !== "custom");
  if (mode !== "custom") return;
  const div = $("#edit-split-inputs");
  const e = state.editingExpense;
  div.innerHTML = state.members.map((m) => {
    const share = e?.shares?.find((s) => s.member_id === m.id);
    const val = share ? share.amount.toFixed(2) : "";
    return `
    <div class="row">
      <span style="width:140px"><span class="dot" style="background:${m.color}"></span>${escapeHtml(m.name)}</span>
      <input type="number" step="0.01" min="0" data-member="${m.id}" placeholder="${t("0,00")}" style="width:140px" value="${val}">
    </div>`;
  }).join("");
  div.querySelectorAll("input").forEach((i) => i.addEventListener("input", updateEditSplitTotal));
  updateEditSplitTotal();
}

function updateEditSplitTotal() {
  const total = [...$("#edit-split-inputs").querySelectorAll("input")].reduce((s, i) => s + (parseFloat(i.value) || 0), 0);
  const target = parseFloat($("#edit-amount").value) || 0;
  const el = $("#edit-split-total");
  el.textContent = t("Total parts : {total} / {target}", { total: fmtEUR(total), target: fmtEUR(target) });
  el.style.color = Math.abs(total - target) < 0.01 ? "var(--green)" : "var(--red)";
}

$("#edit-split").addEventListener("change", renderEditSplitInputs);
$("#edit-amount").addEventListener("input", () => {
  if ($("#edit-split").value === "custom") updateEditSplitTotal();
});
$("#edit-cancel").addEventListener("click", closeEditModal);
$("#edit-modal").addEventListener("click", (ev) => {
  if (ev.target === $("#edit-modal")) closeEditModal();
});
$("#edit-expense-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const e = state.editingExpense;
  if (!e) return;
  const body = {
    date: $("#edit-date").value,
    label: $("#edit-label").value.trim(),
    description: $("#edit-description").value.trim(),
    amount: parseFloat($("#edit-amount").value),
    category_id: $("#edit-category").value ? parseInt($("#edit-category").value) : null,
    paid_by: parseInt($("#edit-paidby").value),
    account_id: e.account_id ?? null,
    split_mode: $("#edit-split").value,
  };
  if (body.split_mode === "custom") {
    const shares = [...$("#edit-split-inputs").querySelectorAll("input")].map((i) => ({
      member_id: parseInt(i.dataset.member), amount: parseFloat(i.value) || 0,
    })).filter((s) => s.amount > 0);
    if (!shares.length) { alert(t("Renseigne au moins une part")); return; }
    body.shares = shares;
  }
  try {
    if (e.frequency) body.frequency = $("#edit-frequency").value;
    await api((e.frequency ? "/recurring/" : "/expenses/") + e.id, { method: "PUT", body: JSON.stringify(body) });
    closeEditModal();
    await loadAll();
  } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
});

function renderSplitInputs() {
  const mode = $("#exp-split").value;
  $("#split-editor").classList.toggle("hidden", mode !== "custom");
  if (mode !== "custom") return;
  const div = $("#split-inputs");
  const amount = parseFloat($("#exp-amount").value) || 0;
  const editing = state.editingExpense;
  const defaults = (state.settings?.default_shares || []).filter((s) =>
    state.members.some((m) => m.id === s.member_id));
  const hasDefaults = defaults.length > 0 && state.settings.default_split_mode === "custom";
  div.innerHTML = state.members.map((m) => {
    const share = editing?.shares?.find((s) => s.member_id === m.id);
    let val = "";
    if (share) val = share.amount.toFixed(2);
    else if (!editing && hasDefaults) {
      const d = defaults.find((s) => s.member_id === m.id);
      val = d ? ((d.percent / 100) * amount).toFixed(2) : "";
    }
    return `
    <div class="row">
      <span style="width:140px"><span class="dot" style="background:${m.color}"></span>${escapeHtml(m.name)}</span>
      <input type="number" step="0.01" min="0" data-member="${m.id}" placeholder="${t("0,00")}" style="width:140px" value="${val}">
    </div>`;
  }).join("");
  div.querySelectorAll("input").forEach((i) => i.addEventListener("input", updateSplitTotal));
  updateSplitTotal();
}

function updateSplitTotal() {
  const total = [...$("#split-inputs").querySelectorAll("input")].reduce((s, i) => s + (parseFloat(i.value) || 0), 0);
  const target = parseFloat($("#exp-amount").value) || 0;
  const el = $("#split-total");
  el.textContent = t("Total parts : {total} / {target}", { total: fmtEUR(total), target: fmtEUR(target) });
  el.style.color = Math.abs(total - target) < 0.01 ? "var(--green)" : "var(--red)";
}

$("#exp-split").addEventListener("change", renderSplitInputs);
$("#exp-amount").addEventListener("input", () => {
  if ($("#exp-split").value === "custom" && !state.editingExpense) {
    // Recalcule les parts par défaut proportionnellement au montant
    const defaults = (state.settings?.default_shares || []).filter((s) =>
      state.members.some((m) => m.id === s.member_id));
    if (defaults.length > 0 && state.settings.default_split_mode === "custom") {
      const amount = parseFloat($("#exp-amount").value) || 0;
      $("#split-inputs").querySelectorAll("input").forEach((i) => {
        const d = defaults.find((s) => s.member_id === parseInt(i.dataset.member));
        i.value = d ? ((d.percent / 100) * amount).toFixed(2) : "";
      });
    }
    updateSplitTotal();
  }
});

$("#expense-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const body = {
    date: $("#exp-date").value || new Date().toISOString().slice(0, 10),
    label: $("#exp-label").value.trim(),
    description: $("#exp-description").value.trim(),
    amount: parseFloat($("#exp-amount").value),
    category_id: $("#exp-category").value ? parseInt($("#exp-category").value) : null,
    paid_by: parseInt($("#exp-paidby").value),
    account_id: null,
    split_mode: $("#exp-split").value,
  };
  if (body.split_mode === "custom") {
    const shares = [...$("#split-inputs").querySelectorAll("input")].map((i) => ({
      member_id: parseInt(i.dataset.member), amount: parseFloat(i.value) || 0,
    })).filter((s) => s.amount > 0);
    if (!shares.length) { alert(t("Renseigne au moins une part")); return; }
    body.shares = shares;
  }
  try {
    const repeat = $("#exp-repeat").value;
    let saved = "";
    if (repeat) {
      saved = recurringSaved(await api("/recurring", { method: "POST", body: JSON.stringify({ ...body, frequency: repeat }) }));
    } else {
      await api("/expenses", { method: "POST", body: JSON.stringify(body) });
    }
    $("#exp-status").textContent = saved;
    ev.target.reset();
    $("#exp-date").value = new Date().toISOString().slice(0, 10);
    // Réapplique la répartition par défaut après reset
    $("#exp-split").value = state.settings?.default_split_mode || "equal";
    renderSplitInputs();
    await loadAll();
  } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
});

$("#exp-filter-month").addEventListener("change", async () => {
  state.filterMonth = $("#exp-filter-month").value || null;
  const [expenses, stats] = await Promise.all([
    api("/expenses" + (state.filterMonth ? "?month=" + state.filterMonth : "")),
    api("/stats" + (state.filterMonth ? "?month=" + state.filterMonth : "")),
  ]);
  state.expenses = expenses;
  state.stats = stats;
  renderAll();
});

$("#exp-filter-clear").addEventListener("click", async () => {
  state.filterMonth = null;
  $("#exp-filter-month").value = "";
  const [expenses, stats] = await Promise.all([api("/expenses"), api("/stats")]);
  state.expenses = expenses;
  state.stats = stats;
  renderAll();
});

$("#exp-filter-reset").addEventListener("click", () => {
  state.filters = {
    category: { on: false, ids: new Set() },
    paidBy: { on: false, ids: new Set() },
    amount: { on: false, min: "", max: "" },
    date: { on: false, from: "", to: "" },
  };
  renderExpenses();
});

/* ---------- Réglages ---------- */
function renderSettings() {
  // Répartition par défaut
  const modeSel = $("#settings-split-mode");
  modeSel.value = state.settings?.default_split_mode || "equal";
  $("#settings-shares").classList.toggle("hidden", modeSel.value !== "custom");
  const shareDiv = $("#settings-shares-inputs");
  const defs = state.settings?.default_shares || [];
  shareDiv.innerHTML = state.members.map((m) => {
    const d = defs.find((s) => s.member_id === m.id);
    return `
    <div class="row">
      <span style="width:140px"><span class="dot" style="background:${m.color}"></span>${escapeHtml(m.name)}</span>
      <input type="number" step="0.5" min="0" max="100" data-member="${m.id}" placeholder="%" style="width:100px" value="${d ? d.percent : ""}">
      <span class="muted">%</span>
    </div>`;
  }).join("");
  shareDiv.querySelectorAll("input").forEach((i) => i.addEventListener("input", updateSettingsSharesTotal));
  updateSettingsSharesTotal();

  // Membres
  const mList = $("#member-list");
  mList.innerHTML = state.members.length
    ? state.members.map((m) => `
      <li data-mid="${m.id}"><span><span class="dot" style="background:${m.color}"></span>${escapeHtml(m.name)}</span>
      <span class="row-actions"><button class="small" data-medit="${m.id}" title="${t("Modifier")}">✏️</button>
      <button class="danger" data-mdel="${m.id}">✕</button></span></li>`).join("")
    : `<li class="muted">${t("Aucun membre.")}</li>`;
  mList.querySelectorAll("[data-mdel]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm(t("Supprimer ce membre ?"))) return;
    await api("/members/" + b.dataset.mdel, { method: "DELETE" });
    await loadAll();
  }));
  mList.querySelectorAll("[data-medit]").forEach((b) => b.addEventListener("click", () => {
    const m = state.members.find((x) => x.id === parseInt(b.dataset.medit));
    const li = b.closest("li");
    li.innerHTML = `
      <form class="inline-form" data-edit-member="${m.id}" style="flex:1;margin:0">
        <input type="text" value="${escapeHtml(m.name)}" style="flex:1" required>
        <input type="color" value="${m.color}">
        <button type="submit" class="primary">OK</button>
        <button type="button" class="small" data-cancel>${t("Annuler")}</button>
      </form>`;
    li.querySelector("[data-cancel]").addEventListener("click", renderSettings);
    li.querySelector("form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const [name, color] = ev.target.querySelectorAll("input");
      try {
        await api(`/members/${m.id}`, { method: "PUT", body: JSON.stringify({
          name: name.value.trim(), color: color.value,
        })});
        await loadAll();
      } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
    });
  }));

  // Comptes (owner select)
  const ownerSel = $("#account-owner");
  ownerSel.innerHTML = `<option value="">${t("— joint —")}</option>` +
    state.members.map((m) => `<option value="${m.id}">${escapeHtml(m.name)}</option>`).join("");
  const aList = $("#account-list");
  aList.innerHTML = state.accounts.length
    ? state.accounts.map((a) => {
        const owner = state.members.find((m) => m.id === a.owner_id);
        return `<li data-aid="${a.id}"><span>🏦 ${escapeHtml(a.name)} <span class="badge">${a.type === "perso" && owner ? t("perso {name}", { name: escapeHtml(owner.name) }) : t("joint")}</span></span>
        <span class="row-actions"><button class="small" data-aedit="${a.id}" title="${t("Modifier")}">✏️</button>
        <button class="danger" data-adel="${a.id}">✕</button></span></li>`;
      }).join("")
    : `<li class="muted">${t("Aucun compte.")}</li>`;
  aList.querySelectorAll("[data-adel]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm(t("Supprimer ce compte ?"))) return;
    await api("/accounts/" + b.dataset.adel, { method: "DELETE" });
    await loadAll();
  }));
  aList.querySelectorAll("[data-aedit]").forEach((b) => b.addEventListener("click", () => {
    const a = state.accounts.find((x) => x.id === parseInt(b.dataset.aedit));
    const li = b.closest("li");
    li.innerHTML = `
      <form class="inline-form" data-edit-account="${a.id}" style="flex:1;margin:0">
        <input type="text" value="${escapeHtml(a.name)}" style="flex:1" required>
        <select data-owner>${state.members.map((m) =>
          `<option value="${m.id}" ${a.owner_id === m.id ? "selected" : ""}>${escapeHtml(m.name)}</option>`).join("")}
          <option value="" ${!a.owner_id ? "selected" : ""}>${t("— joint —")}</option></select>
        <button type="submit" class="primary">OK</button>
        <button type="button" class="small" data-cancel>${t("Annuler")}</button>
      </form>`;
    li.querySelector("[data-cancel]").addEventListener("click", renderSettings);
    li.querySelector("form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const [name, ownerSel] = ev.target.querySelectorAll("input,select");
      try {
        await api(`/accounts/${a.id}`, { method: "PUT", body: JSON.stringify({
          name: name.value.trim(),
          owner_id: ownerSel.value ? parseInt(ownerSel.value) : null,
          type: ownerSel.value ? "perso" : "joint",
        })});
        await loadAll();
      } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
    });
  }));

  // Catégories
  const cList = $("#category-list");
  cList.innerHTML = state.categories.length
    ? state.categories.map((c) => `
      <li data-cid="${c.id}"><span><span class="icon">${c.icon}</span>${escapeHtml(c.name)}${c.budget ? ` <span class="muted">· ${t("budget {amount} / mois", { amount: fmtEUR(c.budget) })}</span>` : ""}</span>
      <span class="row-actions"><button class="small" data-cedit="${c.id}" title="${t("Modifier")}">✏️</button>
      <button class="danger" data-cdel="${c.id}">✕</button></span></li>`).join("")
    : `<li class="muted">${t("Aucune catégorie.")}</li>`;
  cList.querySelectorAll("[data-cdel]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm(t("Supprimer cette catégorie ?"))) return;
    await api("/categories/" + b.dataset.cdel, { method: "DELETE" });
    await loadAll();
  }));
  cList.querySelectorAll("[data-cedit]").forEach((b) => b.addEventListener("click", () => {
    const c = state.categories.find((x) => x.id === parseInt(b.dataset.cedit));
    const li = b.closest("li");
    li.innerHTML = `
      <form class="inline-form" data-edit-category="${c.id}" style="flex:1;margin:0">
        <input type="text" value="${escapeHtml(c.name)}" style="flex:1" required>
        <input type="text" value="${escapeHtml(c.icon)}" maxlength="4" style="width:60px">
        <input type="color" value="${c.color}">
        <input type="number" value="${c.budget ?? ""}" min="0.01" step="0.01" placeholder="${t("Budget / mois (€)")}" title="${t("Budget mensuel, vide = aucun")}" style="width:180px">
        <button type="submit" class="primary">OK</button>
        <button type="button" class="small" data-cancel>${t("Annuler")}</button>
      </form>`;
    li.querySelector("[data-cancel]").addEventListener("click", renderSettings);
    li.querySelector("form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const [name, icon, color, budget] = ev.target.querySelectorAll("input");
      try {
        await api(`/categories/${c.id}`, { method: "PUT", body: JSON.stringify({
          name: name.value.trim(), icon: icon.value || "🛒", color: color.value,
          budget: budget.value ? parseFloat(budget.value) : null,
        })});
        await loadAll();
      } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
    });
  }));

  // Libellés → catégories
  const lcCatSel = $("#lc-category");
  lcCatSel.innerHTML = `<option value="">${t("— catégorie —")}</option>` +
    state.categories.map((c) => `<option value="${c.id}">${c.icon} ${escapeHtml(c.name)}</option>`).join("");
  const lcMap = state.labelCategories || {};
  const lcLabels = Object.keys(lcMap).sort((a, b) => a.localeCompare(b, lang));
  $("#labelcat-count").textContent = lcLabels.length ? tn(lcLabels.length, "{n} liaison", "{n} liaisons") : t("aucune liaison");
  const lcList = $("#labelcat-list");
  lcList.innerHTML = lcLabels.length
    ? lcLabels.map((label) => {
        const lcCat = state.categories.find((c) => c.id === lcMap[label]);
        return `<li><span style="flex:1">${escapeHtml(label)}</span>
          <span class="muted">${lcCat ? `${lcCat.icon} ${escapeHtml(lcCat.name)}` : t("⚠️ catégorie supprimée")}</span>
          <span class="row-actions"><button class="small" data-lcedit="${escapeHtml(label)}" title="${t("Modifier")}">✏️</button>
          <button class="danger" data-lcdel="${escapeHtml(label)}" title="${t("Supprimer")}">✕</button></span></li>`;
      }).join("")
    : `<li class="muted">${t("Aucune liaison — utilise « ✨ Depuis l'historique » ou lie un libellé à la main.")}</li>`;
  lcList.querySelectorAll("[data-lcdel]").forEach((b) => b.addEventListener("click", async () => {
    const label = b.dataset.lcdel;
    if (!confirm(t("Supprimer la liaison « {label} » ?", { label }))) return;
    const next = { ...lcMap };
    delete next[label];
    try {
      const res = await api("/label-categories", { method: "PUT", body: JSON.stringify({ mapping: next }) });
      state.labelCategories = res.mapping;
      renderSettings();
    } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
  }));
  lcList.querySelectorAll("[data-lcedit]").forEach((b) => b.addEventListener("click", () => {
    const label = b.dataset.lcedit;
    const lcCat = state.categories.find((c) => c.id === lcMap[label]);
    const li = b.closest("li");
    li.innerHTML = `
      <form class="inline-form" data-edit-lc="${escapeHtml(label)}" style="flex:1;margin:0">
        <input type="text" value="${escapeHtml(label)}" style="flex:1" required>
        <select>${state.categories.map((c) =>
          `<option value="${c.id}" ${lcCat && lcCat.id === c.id ? "selected" : ""}>${c.icon} ${escapeHtml(c.name)}</option>`).join("")}</select>
        <button type="submit" class="primary">OK</button>
        <button type="button" class="small" data-cancel>${t("Annuler")}</button>
      </form>`;
    li.querySelector("[data-cancel]").addEventListener("click", renderSettings);
    li.querySelector("form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const [nameIn, catIn] = ev.target.querySelectorAll("input,select");
      const next = { ...lcMap };
      delete next[label];
      next[nameIn.value.trim()] = parseInt(catIn.value, 10);
      try {
        const res = await api("/label-categories", { method: "PUT", body: JSON.stringify({ mapping: next }) });
        state.labelCategories = res.mapping;
        renderSettings();
      } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
    });
  }));
}

function updateSettingsSharesTotal() {
  const total = [...$("#settings-shares-inputs").querySelectorAll("input")].reduce((s, i) => s + (parseFloat(i.value) || 0), 0);
  const el = $("#settings-shares-total");
  el.textContent = t("Total : {total} %", { total });
  el.style.color = Math.abs(total - 100) < 0.01 ? "var(--green)" : "var(--red)";
}

$("#settings-split-mode").addEventListener("change", () => {
  $("#settings-shares").classList.toggle("hidden", $("#settings-split-mode").value !== "custom");
});

$("#settings-save").addEventListener("click", async () => {
  const mode = $("#settings-split-mode").value;
  const shares = [...$("#settings-shares-inputs").querySelectorAll("input")].map((i) => ({
    member_id: parseInt(i.dataset.member), percent: parseFloat(i.value) || 0,
  })).filter((s) => s.percent > 0);
  try {
    await api("/settings", { method: "PUT", body: JSON.stringify({
      default_split_mode: mode, default_shares: mode === "custom" ? shares : [],
    })});
    state.settings = await api("/settings");
    renderSettings();
    renderSplitInputs();
    alert(t("Répartition par défaut enregistrée ✅"));
  } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
});

$("#member-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await api("/members", { method: "POST", body: JSON.stringify({
      name: $("#member-name").value.trim(), color: $("#member-color").value,
    })});
    ev.target.reset();
    await loadAll();
  } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
});

$("#account-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await api("/accounts", { method: "POST", body: JSON.stringify({
      name: $("#account-name").value.trim(),
      owner_id: $("#account-owner").value ? parseInt($("#account-owner").value) : null,
      type: $("#account-owner").value ? "perso" : "joint",
    })});
    ev.target.reset();
    await loadAll();
  } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
});

$("#category-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await api("/categories", { method: "POST", body: JSON.stringify({
      name: $("#category-name").value.trim(),
      icon: $("#category-icon").value || "🛒",
      color: $("#category-color").value,
      budget: $("#category-budget").value ? parseFloat($("#category-budget").value) : null,
    })});
    ev.target.reset();
    await loadAll();
  } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
});

/* ---------- Liaisons libellé → catégorie (Réglages) ---------- */
$("#labelcat-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const label = $("#lc-label").value.trim();
  const cid = $("#lc-category").value;
  if (!label || !cid) return;
  const next = { ...(state.labelCategories || {}) };
  next[label] = parseInt(cid, 10);
  try {
    const res = await api("/label-categories", { method: "PUT", body: JSON.stringify({ mapping: next }) });
    state.labelCategories = res.mapping;
    ev.target.reset();
    renderSettings();
  } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
});

$("#lc-autofill").addEventListener("click", async () => {
  try {
    const expenses = await api("/expenses"); // historique complet (indépendant du filtre du mois en cours)
    const stats = {}; // label -> { total, cats: { id: n } }
    for (const e of expenses) {
      if (e.category_id === null || e.category_id === undefined) continue;
      const s = stats[e.label] || (stats[e.label] = { total: 0, cats: {} });
      s.total += 1;
      s.cats[e.category_id] = (s.cats[e.category_id] || 0) + 1;
    }
    const next = { ...(state.labelCategories || {}) };
    let added = 0;
    for (const [label, s] of Object.entries(stats)) {
      if (next[label] !== undefined) continue; // ne remplace jamais une liaison existante
      const [catId, n] = Object.entries(s.cats).map(([id, k]) => [parseInt(id, 10), k])
        .sort((a, b) => b[1] - a[1] || a[0] - b[0])[0];
      if (n / s.total < 0.6) continue; // historique ambigu → pas de liaison automatique
      next[label] = catId;
      added += 1;
    }
    if (!added) { alert(t("Rien à ajouter : toutes les liaisons possibles existent déjà.")); return; }
    const res = await api("/label-categories", { method: "PUT", body: JSON.stringify({ mapping: next }) });
    state.labelCategories = res.mapping;
    renderSettings();
    alert(tn(added, "✨ {n} liaison ajoutée depuis l'historique", "✨ {n} liaisons ajoutées depuis l'historique"));
  } catch (err) { alert(t("Erreur : {msg}", { msg: err.message })); }
});

/* ---------- Sauvegarde (export / import) ---------- */
function isDesktop() {
  return !!(window.pywebview && window.pywebview.api && window.pywebview.api.save_file);
}

function downloadText(filename, text, mime = "application/json") {
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

/* Enregistre un fichier : dialogue natif « Enregistrer sous » dans l'app de
   bureau (les téléchargements <a download> sont bloqués dans la WebView),
   téléchargement classique dans le navigateur. Renvoie le chemin ou null. */
async function saveTextFile(filename, text, mime = "application/json") {
  if (isDesktop()) {
    try {
      const res = await window.pywebview.api.save_file(filename, text);
      if (res && res.ok) return res.path || filename;
      return null;
    } catch (e) { /* dialogue indisponible -> repli navigateur */ }
  }
  downloadText(filename, text, mime);
  return filename;
}

$("#backup-export").addEventListener("click", async () => {
  const st = $("#backup-status");
  st.textContent = t("Export en cours…");
  try {
    const res = await fetch("/api/export");
    if (!res.ok) throw new Error(res.statusText);
    const text = await res.text();
    const n = (JSON.parse(text).expenses || []).length;
    const day = new Date().toISOString().slice(0, 10);
    const saved = await saveTextFile(`sumptus-backup-${day}.json`, text);
    st.textContent = saved
      ? tn(n, "✅ Sauvegarde exportée ({n} dépense) : {file}", "✅ Sauvegarde exportée ({n} dépenses) : {file}", { file: saved })
      : t("Export annulé.");
  } catch (err) { st.textContent = t("Erreur : {msg}", { msg: err.message }); }
});

$("#backup-csv").addEventListener("click", async () => {
  const st = $("#backup-status");
  st.textContent = t("Export en cours…");
  try {
    const res = await fetch("/api/export/csv?lang=" + lang);
    if (!res.ok) throw new Error(res.statusText);
    const text = await res.text();
    const day = new Date().toISOString().slice(0, 10);
    const saved = await saveTextFile(`${t("sumptus-depenses")}-${day}.csv`, text, "text/csv");
    st.textContent = saved ? t("✅ CSV exporté : {file}", { file: saved }) : t("Export annulé.");
  } catch (err) { st.textContent = t("Erreur : {msg}", { msg: err.message }); }
});

$("#backup-import-btn").addEventListener("click", () => $("#backup-import").click());
$("#backup-import").addEventListener("change", async (ev) => {
  const file = ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  const st = $("#backup-status");
  try {
    const text = await file.text();
    const data = JSON.parse(text);
    const n = Array.isArray(data.expenses) ? data.expenses.length : "?";
    if (!confirm(t("Importer cette sauvegarde ?") + "\n\n" + t("Dépenses à restaurer : {n}. TOUTES les données actuelles seront remplacées. Cette action est irréversible.", { n }))) return;
    st.textContent = t("Import en cours…");
    const res = await api("/import", { method: "POST", body: text });
    st.textContent = t("✅ Sauvegarde restaurée : {members}, {expenses}.", {
      members: tn(res.members, "{n} membre", "{n} membres"), expenses: tn(res.expenses, "{n} dépense", "{n} dépenses"),
    });
    await loadAll();
  } catch (err) { st.textContent = t("Erreur : {msg}", { msg: err.message }); }
});

/* ---------- Détails : toggle Par année / Par mois + filtre libellés ---------- */
document.querySelectorAll("#dash-month-toggle button").forEach((b) => {
  b.addEventListener("click", () => {
    state.dashView = b.dataset.view;
    document.querySelectorAll("#dash-month-toggle button").forEach((x) =>
      x.classList.toggle("active", x === b));
    renderDashMonths(state.stats);
  });
});
$("#label-search").addEventListener("input", (e) => {
  state.dashLabelFilter = e.target.value;
  renderDashLabels();
});

/* Détails : évolution d'une catégorie — choix de la vue (mois/années) et de la catégorie */
document.querySelectorAll("#catevo-toggle button").forEach((b) => {
  b.addEventListener("click", () => {
    state.catEvoView = b.dataset.view;
    document.querySelectorAll("#catevo-toggle button").forEach((x) =>
      x.classList.toggle("active", x === b));
    renderCatEvo();
  });
});
$("#catevo-cat").addEventListener("change", (e) => {
  state.catEvoCat = e.target.value || null;
  renderCatEvo();
});

/* ---------- Combobox libellé : écrire un nouveau libellé OU en choisir un existant ---------- */
function normLabel(s) {
  return String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/œ/g, "oe").replace(/æ/g, "ae"); // bœuf → boeuf
}

/* Position [début, fin] de q (déjà normalisé) dans le libellé, ou null. Insensible casse/accents. */
function matchRange(label, q) {
  const cps = [...label];
  const starts = [];
  const map = []; // caractère normalisé → index du code point d'origine
  let off = 0;
  for (let k = 0; k < cps.length; k++) {
    starts.push(off);
    off += cps[k].length;
    for (const ch of normLabel(cps[k])) map.push({ ch, k });
  }
  const pos = map.map((x) => x.ch).join("").indexOf(q);
  if (pos === -1) return null;
  const kEnd = map[pos + q.length - 1].k;
  return [starts[map[pos].k], starts[kEnd] + cps[kEnd].length];
}

function highlightLabel(label, query) {
  const q = normLabel(query).trim();
  const r = q ? matchRange(label, q) : null;
  if (!r) return escapeHtml(label);
  return escapeHtml(label.slice(0, r[0])) + "<b>" + escapeHtml(label.slice(r[0], r[1])) + "</b>" +
    escapeHtml(label.slice(r[1]));
}

/* Libellés existants filtrés par la saisie : correspondances en début d'abord, puis les plus utilisés. */
function suggestLabels(query) {
  const q = normLabel(query).trim();
  const all = state.labels || [];
  if (!q) return all.slice().sort((a, b) => b.count - a.count);
  const hit = [];
  for (const l of all) {
    const idx = normLabel(l.label).indexOf(q);
    if (idx !== -1) hit.push({ l, idx });
  }
  hit.sort((a, b) => (a.idx === 0 ? 0 : 1) - (b.idx === 0 ? 0 : 1) ||
    (b.l.count - a.l.count) || a.l.label.localeCompare(b.l.label, lang));
  return hit.map((x) => x.l);
}

function attachLabelCombo(input, list, onChange) {
  let items = [];
  let activeIdx = -1;

  const isOpen = () => !list.classList.contains("hidden");

  function close() {
    list.classList.add("hidden");
    list.innerHTML = "";
    items = [];
    activeIdx = -1;
  }

  function setActive(i) {
    activeIdx = i;
    list.querySelectorAll(".combo-item").forEach((el, k) => el.classList.toggle("active", k === i));
    if (i >= 0) list.querySelectorAll(".combo-item")[i]?.scrollIntoView({ block: "nearest" });
  }

  function open() {
    items = suggestLabels(input.value);
    if (!items.length) { close(); return; }
    list.innerHTML = items.map((l, i) => `
      <div class="combo-item" role="option" data-idx="${i}" title="${escapeHtml(l.label)}">
        <span class="combo-text">${highlightLabel(l.label, input.value)}</span>
        <span class="combo-meta">${l.count}×</span>
      </div>`).join("");
    list.classList.remove("hidden");
    activeIdx = -1;
  }

  function pick(i) {
    const it = items[i];
    if (!it) return;
    input.value = it.label;
    close();
    input.focus();
    if (onChange) onChange(it.label);
  }

  // mousedown : garde le focus dans l'input pendant le clic sur une suggestion
  list.addEventListener("mousedown", (ev) => ev.preventDefault());
  list.addEventListener("mouseover", (ev) => {
    const el = ev.target.closest(".combo-item");
    if (el) setActive(parseInt(el.dataset.idx, 10));
  });
  list.addEventListener("click", (ev) => {
    const el = ev.target.closest(".combo-item");
    if (el) { ev.preventDefault(); pick(parseInt(el.dataset.idx, 10)); }
  });

  input.addEventListener("focus", open);
  input.addEventListener("click", () => { if (!isOpen()) open(); });
  input.addEventListener("input", () => { open(); if (onChange) onChange(input.value); });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown") {
      ev.preventDefault();
      if (!isOpen()) { open(); if (isOpen()) setActive(0); }
      else setActive(Math.min(activeIdx + 1, items.length - 1));
    } else if (ev.key === "ArrowUp") {
      ev.preventDefault();
      if (!isOpen()) { open(); if (isOpen()) setActive(items.length - 1); }
      else setActive(Math.max(activeIdx - 1, 0));
    } else if (ev.key === "Enter") {
      if (isOpen() && activeIdx >= 0) { ev.preventDefault(); pick(activeIdx); }
    } else if (ev.key === "Escape" || ev.key === "Tab") {
      close();
    }
  });
  document.addEventListener("mousedown", (ev) => {
    if (isOpen() && !list.contains(ev.target) && ev.target !== input) close();
  });
  window.addEventListener("blur", close);
}

/* Catégorie liée à un libellé (Réglages → Libellés → catégories).
   Appliquée à la saisie/au choix du libellé ; reste modifiable juste après. */
function applyLabelCategory(label, catSel) {
  const map = state.labelCategories || {};
  const key = Object.keys(map).find((k) => normLabel(k) === normLabel(label));
  if (key === undefined) return;
  const cat = state.categories.find((c) => c.id === map[key]);
  if (cat) catSel.value = String(cat.id);
}

attachLabelCombo($("#exp-label"), $("#exp-label-list"), (v) => applyLabelCategory(v, $("#exp-category")));
attachLabelCombo($("#edit-label"), $("#edit-label-list"), (v) => applyLabelCategory(v, $("#edit-category")));
attachLabelCombo($("#lc-label"), $("#lc-label-list"));

/* ---------- Utils ---------- */
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* Seed : catégories par défaut au premier lancement si aucune */
async function seedDefaults() {
  if (state.categories.length === 0) {
    const defaults = [
      ["Courses", "🛒", "#35c07a"], ["Énergie", "⚡", "#f7b731"],
      ["Internet / Tel", "📶", "#4f8ef7"], ["Logement", "🏠", "#a55eea"],
      ["Transport", "🚗", "#45aaf2"], ["Resto / Sorties", "🍽️", "#ef5b6d"],
      ["Santé", "💊", "#20bf6b"], ["Animaux", "🐾", "#fd9644"],
    ];
    for (const [name, icon, color] of defaults) {
      try { await api("/categories", { method: "POST", body: JSON.stringify({ name: t(name), icon, color }) }); } catch (e) {}
    }
  }
}

$("#budget-prev").addEventListener("click", () => moveBudgetMonth(-1));
$("#budget-next").addEventListener("click", () => moveBudgetMonth(1));

(async () => {
  applyDiscreetState();
  $("#exp-date").value = new Date().toISOString().slice(0, 10);
  await loadAll();
  await seedDefaults();
  await loadAll();
  // Applique la répartition par défaut au formulaire au chargement
  $("#exp-split").value = state.settings?.default_split_mode || "equal";
  renderSplitInputs();
})().catch((e) => {
  $("#footer-status").textContent = t("Erreur : {msg}", { msg: e.message });
  console.error(e);
});
