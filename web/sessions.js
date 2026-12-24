// Panneau des sessions Claude, en direct : état, sous-agents, demandes en attente, et boutons.
import { api } from "./api.js";

const $ = (id) => document.getElementById(id);
const ouvertes = new Map();     // identifiant → texte lu, gardé d'une mise à jour à l'autre
const brouillons = new Map();   // identifiant → message commencé
let derniere = { sessions: [] }, visible = false, reprendre = null;

function e(nom, attributs = {}, ...enfants) {
  const x = Object.assign(document.createElement(nom), attributs);
  x.append(...enfants.filter(Boolean));
  return x;
}

function dire(texte) { $("etat-sessions").textContent = texte; }

async function piloter(s, action, plus = {}) {
  try {
    dire("");
    return await api("/api/piloter", { action, session: s.id, machine: s.machine, ...plus });
  } catch (err) { dire(`${s.nom} : ${err.message}`); return null; }
}

function bouton(texte, action, classe = "") {
  const b = e("button", { type: "button", textContent: texte, className: classe });
  b.onclick = async () => { b.disabled = true; await action(b); b.disabled = false; };
  return b;
}

// deux touches pour ce qui arrête quelque chose
const sur = (texte, action) => bouton(texte, async (b) => {
  if (b.dataset.sur !== "1") {
    b.dataset.sur = "1"; b.textContent = `${texte} vraiment ?`;
    setTimeout(() => { delete b.dataset.sur; b.textContent = texte; }, 4000);
  } else await action();
});

function lire(s, titre, texte) {
  if (texte) ouvertes.set(s.id, { titre, texte }); else ouvertes.delete(s.id);
  dessiner(true);
}

function questions(s, d) {
  const choix = {};
  const pret = () => d.questions.every((q) => [].concat(choix[q.question] ?? []).join("").trim());
  const envoyer = bouton("Répondre", () => piloter(s, "repondre", { request_id: d.request_id, answers: choix }), "fort");
  envoyer.disabled = true;
  const maj = () => { envoyer.disabled = !pret(); };
  return e("div", { className: "demande" }, ...d.questions.map((q) => {
    const libre = e("input", { type: "text", placeholder: "Autre réponse", oninput: () => {
      options.forEach((b) => b.setAttribute("aria-pressed", "false"));
      choix[q.question] = libre.value; maj();
    } });
    libre.setAttribute("aria-label", q.question);
    const options = q.options.map((o) => {
      const b = e("button", { type: "button", textContent: o });
      b.setAttribute("aria-pressed", "false");
      b.onclick = () => {
        const actif = b.getAttribute("aria-pressed") !== "true";
        if (!q.multiple) options.forEach((x) => x.setAttribute("aria-pressed", "false"));
        b.setAttribute("aria-pressed", String(actif));
        const pris = options.filter((x) => x.getAttribute("aria-pressed") === "true").map((x) => x.textContent);
        choix[q.question] = q.multiple ? pris : pris[0]; libre.value = ""; maj();
      };
      return b;
    });
    return e("div", { className: "question" }, e("p", { textContent: q.question }), e("div", { className: "choix" }, ...options), libre);
  }), envoyer);
}

function demande(s, d) {
  if (d.questions) return questions(s, d);
  const repondre = (decision) => () => piloter(s, "repondre", { request_id: d.request_id, decision });
  return e("div", { className: "demande" },
    e("p", { textContent: `Autoriser ${d.label || d.tool} ?` }), e("pre", { textContent: d.detail }),
    d.truncated && e("p", { className: "info", textContent: "Demande coupée : à approuver dans la session." }),
    e("div", { className: "choix" }, !d.truncated && bouton("Autoriser", repondre("allow"), "fort"), bouton("Refuser", repondre("deny"))));
}

function session(s) {
  const lu = ouvertes.get(s.id);
  const li = e("li", {}, e("div", { className: "titre" }, e("strong", { textContent: s.nom }),
    e("small", { textContent: [s.projet !== s.nom && s.projet, s.machine_nom && s.machine, s.etat_dit].filter(Boolean).join(" · ") })));
  li.dataset.etat = s.etat;
  if (s.etat === "working" && s.avancement != null) {
    const p = e("progress", { max: 100, value: s.avancement });
    p.setAttribute("aria-label", `Avancement : ${s.avancement} %`);
    li.append(p, e("small", { textContent: `${s.avancement} % ${s.tache}` }));
  }
  for (const d of s.attend) li.append(demande(s, d));
  if (s.agents.length) li.append(e("ul", { className: "agents" }, ...s.agents.map((a) => e("li", {},
    e("div", {}, a.nom, e("small", { textContent: a.derniere || `${a.etapes} étape(s)` })),
    bouton("Voir", async () => { const r = await piloter(s, "agent", { tool_id: a.tool_id }); if (r) lire(s, a.nom, r.journal.join("\n") || "Rien encore."); }),
    sur("Arrêter", () => piloter(s, "arreter_agent", { tool_id: a.tool_id }))))));
  li.append(e("div", { className: "choix" },
    lu ? bouton("Fermer", () => lire(s)) : bouton("Lire", async () => { const r = await piloter(s, "lire"); if (r) lire(s, "Dernière réponse", r.texte || "Pas encore de réponse."); }),
    s.pilotable && s.etat === "working" && bouton("Interrompre", () => piloter(s, "interrompre")),
    sur("Arrêter", () => piloter(s, "arreter"))));
  if (lu) {
    li.append(e("div", { className: "lu" }, e("small", { textContent: lu.titre }), e("p", { textContent: lu.texte })));
    if (s.pilotable) {
      const champ = e("input", { type: "text", placeholder: "Écrire à Claude", value: brouillons.get(s.id) || "", oninput: () => brouillons.set(s.id, champ.value) });
      champ.setAttribute("aria-label", `Écrire à ${s.nom}`);
      const f = e("form", { className: "ecrire" }, champ, e("button", { type: "submit", textContent: "Envoyer" }));
      f.onsubmit = async (ev) => {
        ev.preventDefault();
        if (!champ.value.trim() || !await piloter(s, "ecrire", { text: champ.value.trim() })) return;
        brouillons.delete(s.id); champ.value = ""; lire(s); dire(`Envoyé à ${s.nom}.`);
      };
      li.append(f);
    }
  }
  return li;
}

function dessiner(force = false) {
  const liste = $("sessions");
  // une réponse en cours de saisie ne doit pas être effacée par une mise à jour
  if (!force && liste.contains(document.activeElement) && document.activeElement.tagName === "INPUT") return;
  const { sessions, panne, direct, mode, erreurs } = derniere;
  const ordre = { waiting: 0, working: 1 };
  liste.replaceChildren(...[...sessions].sort((a, b) => (ordre[a.etat] ?? 2) - (ordre[b.etat] ?? 2)).map(session));
  $("sessions-vide").hidden = sessions.length > 0;
  $("sessions-vide").textContent = panne || "Aucune session ouverte.";
  $("direct").textContent = panne ? "hors ligne" : direct ? "en direct" : "relu souvent";
  $("direct").title = (erreurs || []).join("\n");
  if (mode) $("mode").value = mode;
}

async function suivre() {
  let v = -1;
  for (;;) {
    if (!visible) { await new Promise((f) => { reprendre = f; }); v = -1; }
    try { derniere = await api("/api/sessions", { v }); if (derniere.v !== v) dessiner(); v = derniere.v; }
    catch (err) { derniere = { ...derniere, panne: err.message }; dessiner(); await new Promise((f) => setTimeout(f, 10000)); }
  }
}

$("sessions").addEventListener("focusout", () => setTimeout(dessiner, 300));
$("mode").onchange = async () => {
  try { await api("/api/piloter", { action: "mode", mode: $("mode").value }); } catch (err) { dire(err.message); }
};
// panneau hors de l'écran (autre onglet de CCS, bas de page) : rien n'est demandé au serveur
new IntersectionObserver((x) => { visible = x.at(-1).isIntersecting; if (visible) reprendre?.(); }).observe($("panneau-sessions"));
suivre();
