// Ce que Jarvis garde (faits, échanges, rappels, routines) et ce qu'il surveille : tout se relit et s'efface.
import { api } from "./api.js";

const $ = (id) => document.getElementById(id);
const VIDES = { listes: "Aucune liste. Dis « ajoute du lait aux courses ».", faits: "Rien pour l'instant. Dis « souviens-toi que… ».", echanges: "Aucun échange gardé. Parle à Jarvis : il s'en souviendra ici.",
  rappels: "Aucun rappel. Dis « rappelle-moi… ».",
  routines: "Aucune routine. Dis « crée une routine… »." };

function dire(texte, rate = false) {
  $("etat-souvenirs").textContent = texte;
  $("etat-souvenirs").classList.toggle("rate", rate);
}

function ligne(quoi, x) {
  const li = document.createElement("li"), div = document.createElement("div"), b = document.createElement("button");
  const titre = x.nom || x.texte, detail = x.nom ? x.texte : x.quand ? `${x.quand}${x.repeter ? `, chaque ${x.repeter}` : ""}` : "";
  div.textContent = titre;
  if (detail) div.append(Object.assign(document.createElement("small"), { textContent: detail }));
  b.type = "button";
  b.textContent = "Effacer";
  b.setAttribute("aria-label", `Effacer : ${titre}`);
  b.onclick = async () => {
    if (b.dataset.sur !== "1") { b.dataset.sur = "1"; b.textContent = "Effacer vraiment ?"; return; }
    try { montrer(await api("/api/souvenirs", { effacer: quoi, id: x.id })); dire("Effacé."); } catch (e) { dire(e.message, true); }
  };
  li.append(div, b);
  return li;
}

function montrer(tout) {
  for (const quoi of Object.keys(VIDES)) {
    const vide = Object.assign(document.createElement("li"), { className: "vide", textContent: VIDES[quoi] });
    $(`garde-${quoi}`).replaceChildren(...(tout[quoi].length ? tout[quoi].map((x) => ligne(quoi, x)) : [vide]));
  }
}

const cases = () => document.querySelectorAll("#reglage-veille input");
const montrerVeille = (v) => cases().forEach((c) => { c.checked = v[c.name]; });
$("reglage-veille").addEventListener("change", async (e) => {
  try { montrerVeille(await api("/api/veille", { sujet: e.target.name, actif: e.target.checked })); dire("Réglage gardé."); }
  catch (err) { e.target.checked = !e.target.checked; dire(err.message, true); }
});
$("effacer-echanges").onclick = async (e) => {
  const b = e.currentTarget;
  if (b.dataset.sur !== "1") { b.dataset.sur = "1"; b.textContent = "Effacer vraiment ?"; return; }
  delete b.dataset.sur;
  b.textContent = "Tout effacer";
  try { montrer(await api("/api/souvenirs", { effacer: "echanges", id: "tout" })); dire("Effacé."); } catch (err) { dire(err.message, true); }
};
$("fermer-souvenirs").onclick = () => $("souvenirs").close();
$("ouvrir-souvenirs").onclick = async () => {
  dire("");
  $("souvenirs").showModal();
  try { const [s, v] = await Promise.all([api("/api/souvenirs"), api("/api/veille")]); montrer(s); montrerVeille(v); }
  catch (e) { dire(e.message, true); }
};
