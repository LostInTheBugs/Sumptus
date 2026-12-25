/* Sumptus — mot de passe facultatif (chargé après app.js : utilise $, api) */
"use strict";

let authInfo = null;

/* Écran opaque : rien de ce qui était affiché ne reste lisible. */
function showLogin() {
  if (!$("#login-screen").classList.contains("hidden")) return;
  $("#login-screen").classList.remove("hidden");
  document.body.classList.add("locked");
  $("#login-password").focus();
}

$("#login-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const btn = $("#login-form button");
  btn.disabled = true;
  $("#login-error").textContent = "";
  try {
    await api("/auth/login", { method: "POST", body: JSON.stringify({ password: $("#login-password").value }) });
    location.reload();
  } catch (e) {
    $("#login-error").textContent = e.message;
    $("#login-password").select();
    btn.disabled = false;
  }
});

function renderAuth(a) {
  authInfo = a;
  if (!a.authenticated) showLogin();
  $("#password-panel").classList.toggle("hidden", !a.supported);
  $("#logout-btn").classList.toggle("hidden", !a.enabled);
  $("#password-state").textContent = a.enabled
    ? t("🔒 Un mot de passe est demandé pour ouvrir Sumptus.")
    : t("🔓 Toute personne qui atteint cette page peut voir et modifier les dépenses.");
  $("#password-current-row").classList.toggle("hidden", !a.enabled);
  $("#password-current").required = a.enabled;
  $("#password-save").textContent = a.enabled ? t("Changer le mot de passe") : t("Activer le mot de passe");
  $("#password-remove").classList.toggle("hidden", !a.enabled);
}

async function savePassword(next, done) {
  const status = $("#password-status");
  status.textContent = "";
  try {
    renderAuth(await api("/auth/password", { method: "PUT", body: JSON.stringify({
      current: $("#password-current").value, new: next,
    }) }));
    $("#password-form").reset();
    status.textContent = "✅ " + done;
  } catch (e) {
    status.textContent = "❌ " + e.message;
  }
}

$("#password-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  if ($("#password-new").value !== $("#password-repeat").value) {
    $("#password-status").textContent = t("❌ Les deux mots de passe sont différents.");
    return;
  }
  savePassword($("#password-new").value, authInfo.enabled
    ? t("Mot de passe changé. Les autres appareils devront se reconnecter.")
    : t("Mot de passe activé. Il sera demandé sur les autres appareils."));
});

$("#password-remove").addEventListener("click", () => {
  if (!$("#password-current").value) {
    $("#password-status").textContent = t("Saisissez le mot de passe actuel pour le retirer.");
    $("#password-current").focus();
    return;
  }
  savePassword("", t("Mot de passe retiré."));
});

$("#logout-btn").addEventListener("click", async () => {
  try { await api("/auth/logout", { method: "POST" }); } catch (e) {}
  location.reload();
});

api("/auth").then(renderAuth).catch((e) => console.error(e));
