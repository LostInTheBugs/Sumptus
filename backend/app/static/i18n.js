/* Sumptus — langues. Le texte français sert de clé ; lang/<code>.js donne sa traduction.
   Un texte sans traduction reste en français. */
"use strict";

const LANGUAGES = { fr: { locale: "fr-FR", texts: {} } }; // complété par lang/*.js
const LANG_KEY = "sumptus_lang"; // choix propre à l'appareil, absent = langue du navigateur

function pickLanguage() {
  const saved = new URLSearchParams(location.search).get("lang"); // application de bureau (launcher.py)
  const wanted = [localStorage.getItem(LANG_KEY), saved, ...(navigator.languages || [navigator.language])];
  for (const code of wanted) {
    const short = String(code || "").slice(0, 2).toLowerCase();
    if (LANGUAGES[short]) return short;
  }
  return "en";
}

let lang = "fr";
let locale = "fr-FR";

/* t("Bonjour {name}", { name }) */
function t(text, values = {}) {
  const found = LANGUAGES[lang].texts[text] ?? text;
  return found.replace(/\{(\w+)\}/g, (all, key) => (key in values ? values[key] : all));
}

/* Singulier ou pluriel selon les règles de la langue ; {n} = le nombre */
function tn(n, one, many, values = {}) {
  return t(new Intl.PluralRules(lang).select(n) === "one" ? one : many, { n, ...values });
}

/* Message renvoyé (en français) par le serveur : texte exact, sinon modèle avec {valeurs} */
function tServer(message) {
  const texts = LANGUAGES[lang].texts;
  if (texts[message]) return texts[message];
  for (const key of Object.keys(texts)) {
    if (!key.startsWith("server:")) continue;
    const model = key.slice(7);
    const names = [...model.matchAll(/\{(\w+)\}/g)].map((m) => m[1]);
    const pattern = model.split(/\{\w+\}/).map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("(.+?)");
    const m = message.match(new RegExp(`^${pattern}$`, "s"));
    if (m) return t(key, Object.fromEntries(names.map((name, i) => [name, tServer(m[i + 1])])));
  }
  return message;
}

/* Traduit les textes écrits dans index.html */
function translatePage() {
  lang = pickLanguage();
  locale = LANGUAGES[lang].locale;
  document.documentElement.lang = lang;
  if (lang === "fr") return;
  document.title = t(document.title);
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, (node) =>
    (node.nodeType === 1 && (node.tagName === "SCRIPT" || node.getAttribute("translate") === "no")
      ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT));
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.nodeType === 3) {
      const text = node.data.trim();
      if (text) node.data = node.data.replace(text, () => t(text));
    } else {
      for (const name of ["title", "placeholder", "aria-label"]) {
        if (node.hasAttribute(name)) node.setAttribute(name, t(node.getAttribute(name)));
      }
    }
  }
}

function setupLanguageChoice() {
  const select = document.querySelector("#language");
  select.value = lang;
  select.addEventListener("change", async () => {
    localStorage.setItem(LANG_KEY, select.value);
    try { await window.pywebview?.api?.save_language?.(select.value); } catch (e) { console.error(e); }
    location.reload();
  });
}
