/* Sumptus — mises à jour (chargé après app.js : utilise $, api, escapeHtml) */
"use strict";

let updateInfo = null;
let updateWatch = null;

/* Markdown minimal du CHANGELOG : titres, listes, gras, code. Texte échappé d'abord. */
function renderChangelog(text) {
  const inline = (s) => escapeHtml(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/\[([^\]]+)\]/g, "$1");
  const blocks = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    const last = blocks[blocks.length - 1];
    const heading = line.match(/^(#{1,6})\s+(.*)$/);
    const bullet = line.match(/^[-*]\s+(.*)$/);
    if (!line) blocks.push({ type: "gap" });
    else if (heading) blocks.push({ type: heading[1].length <= 2 ? "h3" : "h4", text: heading[2] });
    else if (bullet) blocks.push({ type: "li", text: bullet[1] });
    else if (last && (last.type === "li" || last.type === "p")) last.text += " " + line;
    else blocks.push({ type: "p", text: line });
  }
  const html = blocks.filter((b) => b.type !== "gap")
    .map((b) => `<${b.type}>${inline(b.text)}</${b.type}>`).join("");
  return html.replace(/(<li>.*?<\/li>)+/g, "<ul>$&</ul>");
}

function updateBusy(u) {
  return !!u.job && ["requested", "running"].includes(u.job.state);
}

function updateDownload(u) {
  if (u.mode === "desktop") {
    const file = /Mac/i.test(navigator.platform) ? "Sumptus-macOS.zip" : "Sumptus-Windows.zip";
    if (u.latest.assets.includes(file)) {
      return { text: t("⬇️ Télécharger"), url: u.latest.url.replace("/tag/", "/download/") + "/" + file };
    }
  }
  return { text: t("Voir sur GitHub"), url: u.latest.url };
}

function updateJobText(u) {
  const job = u.job;
  if (job && job.state === "requested") return t("⏳ Mise à jour demandée, elle démarre dans la minute.");
  if (job && job.state === "running") return t("⏳ Installation en cours, la page se rechargera toute seule.");
  if (job && job.state === "failed" && u.latest && job.tag === u.latest.tag) {
    return t("❌ La dernière tentative a échoué : {msg}", { msg: tServer(job.message) });
  }
  if (u.mode === "desktop") {
    return t("Téléchargez la nouvelle version, fermez Sumptus, puis placez votre dossier « data » à côté de la nouvelle application.");
  }
  return "";
}

function renderUpdate(u) {
  updateInfo = u;
  $("#update-panel").classList.toggle("hidden", !u.allowed);
  $("#update-badge").classList.toggle("hidden", !u.allowed || !u.available);
  if (!u.allowed) return;

  $("#update-installed").textContent = t("Version installée : {version}", { version: u.installed });
  const when = u.checked_at
    ? new Date(u.checked_at * 1000).toLocaleString(locale, { dateStyle: "short", timeStyle: "short" }) : null;
  let text = t("Aucune vérification pour l'instant.");
  if (u.error) text = "⚠️ " + tServer(u.error);
  else if (u.available) text = t("⬆️ La version {version} est disponible.", { version: u.latest.tag });
  else if (when) text = t("✅ Sumptus est à jour.");
  $("#update-state").textContent = text + (when ? " " + t("Dernière vérification : {when}.", { when }) : "");

  const conf = u.settings;
  const select = $("#update-interval");
  const value = String(conf.interval_seconds);
  if (![...select.options].some((o) => o.value === value)) {
    select.add(new Option(t("Toutes les {n} minutes", { n: Math.round(conf.interval_seconds / 60) }), value));
  }
  select.value = value;
  select.disabled = !conf.check_enabled;
  $("#update-check-enabled").checked = conf.check_enabled;
  $("#update-auto").checked = conf.auto_update;
  $("#update-auto").disabled = !conf.check_enabled || (!u.can_install && !conf.auto_update);
  $("#update-auto-row").classList.toggle("hidden", u.mode !== "docker");
  $("#update-hint").textContent = u.mode === "docker" && !u.can_install && !updateBusy(u)
    ? t("Pour installer depuis cette page, activez scripts/update.sh sur le serveur (voir le README).") : "";
  $("#update-show").classList.toggle("hidden", !u.available);

  if (u.available) {
    const link = updateDownload(u);
    $("#update-title").textContent = `⬆️ Sumptus ${u.latest.tag}`;
    $("#update-versions").textContent = t("Tout ce qui change depuis la version {version} :", { version: u.installed });
    $("#update-changelog").innerHTML = renderChangelog(u.changelog) || `<p>${t("Aucune note de version.")}</p>`;
    $("#update-link").textContent = link.text;
    $("#update-link").href = link.url;
    $("#update-install").classList.toggle("hidden", !u.can_install && !updateBusy(u));
    $("#update-install").disabled = updateBusy(u);
    $("#update-job").textContent = updateJobText(u);
  }
  if (updateBusy(u)) watchInstall();
}

/* Pendant l'installation le serveur redémarre : on attend la nouvelle version. */
function watchInstall() {
  if (updateWatch) return;
  const before = updateInfo.installed;
  updateWatch = setInterval(async () => {
    try {
      const u = await api("/update");
      if (u.installed !== before) { location.reload(); return; }
      if (!updateBusy(u)) { clearInterval(updateWatch); updateWatch = null; }
      renderUpdate(u);
    } catch (e) { /* redémarrage en cours */ }
  }, 5000);
}

async function saveUpdateSettings() {
  try {
    renderUpdate(await api("/update/settings", { method: "PUT", body: JSON.stringify({
      check_enabled: $("#update-check-enabled").checked,
      interval_seconds: Number($("#update-interval").value),
      auto_update: $("#update-auto").checked,
    }) }));
  } catch (e) {
    renderUpdate(updateInfo);
    $("#update-state").textContent = "⚠️ " + e.message;
  }
}

["#update-check-enabled", "#update-interval", "#update-auto"].forEach((sel) =>
  $(sel).addEventListener("change", saveUpdateSettings));

$("#update-check-now").addEventListener("click", async () => {
  const btn = $("#update-check-now");
  btn.disabled = true;
  $("#update-state").textContent = t("Vérification en cours…");
  try {
    renderUpdate(await api("/update/check", { method: "POST" }));
  } catch (e) {
    $("#update-state").textContent = "⚠️ " + e.message;
  } finally {
    btn.disabled = false;
  }
});

$("#update-install").addEventListener("click", async () => {
  $("#update-install").disabled = true;
  try {
    renderUpdate(await api("/update/install", { method: "POST", body: JSON.stringify({ tag: updateInfo.latest.tag }) }));
  } catch (e) {
    $("#update-install").disabled = false;
    $("#update-job").textContent = "❌ " + e.message;
  }
});

const showUpdateModal = (on) => $("#update-modal").classList.toggle("hidden", !on);
$("#update-badge").addEventListener("click", () => showUpdateModal(true));
$("#update-show").addEventListener("click", () => showUpdateModal(true));
$("#update-close").addEventListener("click", () => showUpdateModal(false));
$("#update-modal").addEventListener("click", (ev) => {
  if (ev.target === $("#update-modal")) showUpdateModal(false);
});

/* Lecture de l'état local seulement : c'est le serveur qui interroge GitHub. */
async function refreshUpdate() {
  try { renderUpdate(await api("/update")); } catch (e) { console.error(e); }
}
refreshUpdate();
setTimeout(refreshUpdate, 90 * 1000); // le premier contrôle suit le démarrage
setInterval(refreshUpdate, 10 * 60 * 1000);
