// Boîtes et agendas reliés. Les secrets partent vers le serveur et n'en reviennent jamais.
import { api } from "./api.js";

const $ = (id) => document.getElementById(id);
const TYPES = { agenda: "Agenda", courriel: "Boîte mail" };

function dire(texte, rate = false) {
  $("etat-comptes").textContent = texte;
  $("etat-comptes").classList.toggle("rate", rate);
}

function montrer({ comptes }) {
  $("liste-comptes").replaceChildren(...comptes.map((c) => {
    const li = document.createElement("li"), nom = document.createElement("div"), type = document.createElement("small");
    const retirer = document.createElement("button");
    nom.textContent = c.nom;
    type.textContent = (TYPES[c.type] || c.type) + (c.type !== "agenda" ? "" : c.ecriture ? ", modifiable" : ", lecture seule");
    nom.append(type);
    retirer.type = "button";
    retirer.textContent = "Retirer";
    retirer.setAttribute("aria-label", `Retirer ${c.nom}`);
    retirer.onclick = async () => {
      if (retirer.dataset.sur !== "1") { retirer.dataset.sur = "1"; retirer.textContent = "Retirer vraiment ?"; return; }
      try { montrer(await api("/api/comptes/retirer", { id: c.id })); dire(`${c.nom} : retiré.`); }
      catch (e) { dire(e.message, true); }
    };
    li.append(nom, retirer);
    return li;
  }));
  if (!comptes.length) dire("Aucun compte relié.");
}

for (const [nom, type] of [["ecriture", "agenda"], ["agenda", "agenda"], ["courriel", "courriel"]]) {
  const f = $(`ajout-${nom}`);
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    const bouton = f.querySelector("button");
    bouton.disabled = true;
    dire("Essai de connexion…");
    try {
      montrer(await api("/api/comptes/ajouter", { type, ...Object.fromEntries(new FormData(f)) }));
      f.reset();
      dire("Relié.");
    } catch (err) { dire(err.message, true); }
    bouton.disabled = false;
    $("etat-comptes").scrollIntoView({ block: "nearest" });
  });
}
const ANNONCES = { brief: ["Brief chaque matin à", "Brief du matin arrêté."], bilan: ["Bilan chaque soir à", "Bilan du soir arrêté."] };
function montrerHeure(quoi, b) {
  $(`${quoi}-actif`).checked = b.actif;
  $(`${quoi}-heure`).value = b.heure;
  $(`${quoi}-heure`).disabled = !b.actif;
}

for (const [quoi, [oui, non]] of Object.entries(ANNONCES)) {
  $(`reglage-${quoi}`).addEventListener("submit", (e) => e.preventDefault());
  $(`reglage-${quoi}`).addEventListener("change", async () => {
    if (!$(`${quoi}-heure`).value) return;
    try {
      const b = await api("/api/brief", { quoi, actif: $(`${quoi}-actif`).checked, heure: $(`${quoi}-heure`).value });
      montrerHeure(quoi, b);
      dire(b.actif ? `${oui} ${b.heure}.` : non);
    } catch (e) { dire(e.message, true); }
  });
}
// des nombres seulement : le texte des messages n'arrive jamais jusqu'à la page
function montrerMessages({ vu, applis }) {
  const noms = Object.entries(applis);
  $("etat-messages").textContent = !vu ? "Aucun téléphone relié."
    : `Relié, dernière nouvelle le ${new Date(vu * 1000).toLocaleString("fr-FR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}. `
      + (noms.length ? `Non lus : ${noms.map(([n, k]) => `${n} ${k}`).join(", ")}.` : "Rien à lire.");
}

$("fermer-comptes").onclick = () => $("comptes").close();
$("ouvrir-comptes").onclick = async () => {
  dire("");
  $("comptes").showModal();
  try { montrer(await api("/api/comptes")); montrerMessages(await api("/api/messages/etat")); for (const quoi of Object.keys(ANNONCES)) montrerHeure(quoi, await api("/api/brief", { quoi })); } catch (e) { dire(e.message, true); }
};
