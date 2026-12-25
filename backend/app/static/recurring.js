/* Sumptus — dépenses récurrentes (appelé par app.js : utilise $, api, state, loadAll…) */
"use strict";

const FREQUENCIES = {
  weekly: "Chaque semaine", monthly: "Chaque mois", quarterly: "Tous les 3 mois", yearly: "Chaque année",
};

function renderRecurring() {
  const rules = state.recurring;
  $("#recurring-panel").classList.toggle("hidden", !rules.length);
  $("#recurring-count").textContent = `(${rules.length})`;
  const list = $("#recurring-list");
  list.innerHTML = rules.map((r) => `
    <li class="${r.active ? "" : "paused"}">
      <span class="recurring-main">
        <b>${escapeHtml(r.label)}</b>
        <span class="muted">${t(FREQUENCIES[r.frequency])} · ${r.active ? t("prochaine le {date}", { date: fmtDate(r.next_date) }) : t("en pause")}
          · ${r.category_name ? `${escapeHtml(r.category_icon)} ${escapeHtml(r.category_name)} · ` : ""}${t("payé par {name}", { name: escapeHtml(r.paid_by_name) })}</span>
      </span>
      <b class="recurring-amount">${fmtEUR(r.amount)}</b>
      <span class="row-actions">
        <button class="small" data-ractive="${r.id}" title="${r.active ? t("Mettre en pause") : t("Reprendre")}">${r.active ? "⏸️" : "▶️"}</button>
        <button class="small" data-redit="${r.id}" title="${t("Modifier")}">✏️</button>
        <button class="danger" data-rdel="${r.id}" title="${t("Supprimer")}">✕</button>
      </span>
    </li>`).join("");
  const on = (attr, action) => list.querySelectorAll(`[data-${attr}]`).forEach((b) =>
    b.addEventListener("click", async () => {
      const rule = rules.find((r) => r.id === parseInt(b.dataset[attr]));
      try { await action(rule); } catch (e) { alert(t("Erreur : {msg}", { msg: e.message })); }
    }));
  on("ractive", async (r) => {
    await api(`/recurring/${r.id}/active`, { method: "PUT", body: JSON.stringify({ active: !r.active }) });
    await loadAll();
  });
  on("redit", (r) => startEditExpense({ ...r, date: r.next_date }));
  on("rdel", async (r) => {
    if (!confirm(t("Arrêter « {label} » ?", { label: r.label }) + "\n\n" + t("Les dépenses déjà enregistrées sont conservées."))) return;
    await api("/recurring/" + r.id, { method: "DELETE" });
    await loadAll();
  });
}

/* Texte affiché après l'ajout d'une dépense répétée */
function recurringSaved(res) {
  const frequency = t(FREQUENCIES[res.recurring.frequency]);
  const values = { frequency: frequency[0].toLowerCase() + frequency.slice(1), date: fmtDate(res.recurring.next_date) };
  return res.expense
    ? t("✅ Dépense enregistrée, puis {frequency}, prochaine échéance le {date}.", values)
    : t("✅ Dépense programmée : {frequency}, prochaine échéance le {date}.", values);
}
