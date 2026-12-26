// Panneau des machines du réseau maillé, en direct : présence, liaison et charge.
import { api } from "./api.js";

const $ = (id) => document.getElementById(id);
let visible = false, reprendre = null, derniere = null, decalage = 0;

function e(nom, attributs = {}, ...enfants) {
  const x = Object.assign(document.createElement(nom), attributs);
  x.append(...enfants.filter(Boolean));
  return x;
}

function depuis(vu) {
  const s = Date.now() / 1000 + decalage - vu;
  if (s < 60) return "vue à l'instant";
  const [n, unite] = s < 3600 ? [s / 60, "min"] : s < 86400 ? [s / 3600, "h"] : [s / 86400, "j"];
  return `vue il y a ${Math.floor(n)} ${unite}`;
}

function jauge(titre, valeur) {
  const p = e("progress", { max: 100, value: Math.min(valeur, 100) });
  p.setAttribute("aria-label", `${titre} : ${valeur} %`);
  return e("div", { className: "jauge" }, e("small", { textContent: titre }), p, e("small", { textContent: `${valeur} %` }));
}

function machine(m) {
  const etat = !m.en_ligne ? (m.vu ? depuis(m.vu) : "hors ligne") : m.ici ? "ce serveur" : m.liaison ? `liaison ${m.liaison}`.replace("liaison par", "par") : "en ligne";
  const li = e("li", {}, e("strong", { textContent: m.nom }), e("span", { className: "presence", textContent: m.en_ligne ? "En ligne" : "Hors ligne" }),
    e("small", { textContent: [m.autre_nom, m.type, m.adresse, etat].filter(Boolean).join(" · ") }));
  li.dataset.enLigne = m.en_ligne;
  if (m.charge.processeur != null) li.append(jauge("Charge", m.charge.processeur), jauge("Mémoire", m.charge.memoire));
  return li;
}

function dessiner() {
  const { machines, panne, annoncer } = derniere;
  if (annoncer != null) $("machines-annoncer").checked = annoncer;
  $("machines").replaceChildren(...machines.map(machine));
  $("machines-vide").hidden = machines.length > 0;
  $("machines-vide").textContent = panne || "Aucune machine sur le réseau.";
  $("machines-compte").textContent = panne ? "hors ligne" : `${machines.filter((m) => m.en_ligne).length} en ligne sur ${machines.length}`;
}

$("machines-annoncer").onchange = async (x) => {
  try { await api("/api/machines", { annoncer: x.target.checked }); }
  catch (err) { x.target.checked = !x.target.checked; $("machines-vide").hidden = false; $("machines-vide").textContent = err.message; }
};

async function suivre() {
  let v = -1;
  for (;;) {
    if (!visible) { await new Promise((f) => { reprendre = f; }); v = -1; }
    try {
      derniere = await api("/api/machines", { v });
      decalage = derniere.heure - Date.now() / 1000;
      dessiner(); v = derniere.v;
    } catch (err) { derniere = { machines: [], panne: err.message }; dessiner(); v = -1; await new Promise((f) => setTimeout(f, 10000)); }
  }
}

// panneau hors de l'écran : rien n'est demandé au serveur
new IntersectionObserver((x) => { visible = x.at(-1).isIntersecting; if (visible) reprendre?.(); }).observe($("panneau-machines"));
suivre();
