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
    type.textContent = TYPES[c.type] || c.type;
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

for (const type of ["agenda", "courriel"]) {
  const f = $(`ajout-${type}`);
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
function montrerBrief(b) { $("brief-actif").checked = b.actif; $("brief-heure").value = b.heure; $("brief-heure").disabled = !b.actif; }

$("reglage-brief").addEventListener("submit", (e) => e.preventDefault());
$("reglage-brief").addEventListener("change", async () => {
  if (!$("brief-heure").value) return;
  try {
    const b = await api("/api/brief", { actif: $("brief-actif").checked, heure: $("brief-heure").value });
    montrerBrief(b);
    dire(b.actif ? `Brief chaque matin à ${b.heure}.` : "Brief du matin arrêté.");
  } catch (e) { dire(e.message, true); }
});
$("fermer-comptes").onclick = () => $("comptes").close();
$("ouvrir-comptes").onclick = async () => {
  dire("");
  $("comptes").showModal();
  try { montrer(await api("/api/comptes")); montrerBrief(await api("/api/brief")); } catch (e) { dire(e.message, true); }
};
