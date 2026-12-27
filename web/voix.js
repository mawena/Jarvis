// Choix de la voix : un extrait à écouter, puis la voix retenue partout (web et Android), dès la prochaine conversation.
import { api } from "./api.js";

const $ = (id) => document.getElementById(id);
let extrait = null, bouton = null;

function dire(texte, rate = false) {
  $("etat-voix").textContent = texte;
  $("etat-voix").classList.toggle("rate", rate);
}

function arreter() {
  extrait?.pause();
  extrait = null;
  if (bouton) bouton.textContent = "Écouter";
  bouton = null;
}

function ecouter(nom, b) {
  const meme = b === bouton;
  arreter();
  if (meme) return;
  extrait = new Audio(`/voix/${nom.toLowerCase()}.mp3`);
  bouton = b;
  b.textContent = "Arrêter";
  extrait.onended = arreter;
  extrait.play().catch(() => { if (b === bouton) { arreter(); dire("Cet extrait ne se lit pas ici.", true); } });
}

function montrer({ voix, liste }) {
  for (const genre of ["homme", "femme"]) {
    $(`voix-${genre}`).replaceChildren(...liste.filter((v) => v.genre === genre).map((v) => {
      const li = document.createElement("li"), choix = document.createElement("label"), rond = document.createElement("input");
      const nom = document.createElement("span"), timbre = document.createElement("small"), b = document.createElement("button");
      Object.assign(rond, { type: "radio", name: "voix", value: v.nom, checked: v.nom === voix });
      rond.onchange = async () => {
        try { await api("/api/voix", { voix: v.nom }); dire(`${v.nom} : dès la prochaine conversation.`); }
        catch (e) { dire(e.message, true); }
      };
      nom.textContent = v.nom;
      timbre.textContent = v.timbre;
      nom.append(timbre);
      choix.append(rond, nom);
      b.type = "button";
      b.textContent = "Écouter";
      b.setAttribute("aria-label", `Écouter ${v.nom}`);
      b.onclick = () => ecouter(v.nom, b);
      li.append(choix, b);
      return li;
    }));
  }
}

$("voix").addEventListener("close", arreter);
$("fermer-voix").onclick = () => $("voix").close();
$("ouvrir-voix").onclick = async () => {
  dire("");
  $("voix").showModal();
  try { montrer(await api("/api/voix")); } catch (e) { dire(e.message, true); }
};
