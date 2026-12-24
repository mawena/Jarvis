// Radio jouée par la page. Elle baisse pendant la conversation, et obéit sans passer par le serveur.
const $ = (id) => document.getElementById(id);
const son = new Audio();
let titre = "", volume = 1, bas = false;

const regler = () => { son.volume = bas ? volume * 0.15 : volume; };
function montrer(texte) {
  $("radio").hidden = !titre;
  $("radio-titre").textContent = titre ? `${titre} · ${texte}` : "";
  $("radio-pause").textContent = son.paused ? "Lecture" : "Pause";
}
son.onplaying = () => montrer("en direct");
son.onpause = () => montrer("en pause");
son.onerror = () => { if (titre) montrer("ne répond pas"); };

export function jouer(m) {
  if (m.genre !== "radio" || !m.url.startsWith("https://")) return;
  titre = m.titre;
  son.src = m.url;
  regler();
  montrer("connexion…");
  son.play().catch((e) => { if (e.name !== "AbortError") montrer(e.name === "NotAllowedError" ? "touche Lecture" : "ne répond pas"); });
}

function arreter() { titre = ""; son.pause(); son.removeAttribute("src"); son.load(); montrer(""); }

export function baisser(oui) { if (bas !== oui) { bas = oui; regler(); } }

// Réponse à l'outil si l'ordre vise la radio de la page, sinon null : il part au serveur.
export function obeir(nom, args = {}) {
  if (!titre || nom !== "controler_media" || args.appareil || args.lecteur) return null;
  const commande = String(args.commande || "").toLowerCase();
  const n = String(args.valeur ?? "").match(/^\s*(\d{1,3})\s*%?\s*$/);
  const lecteur = titre;
  if (commande === "pause") son.pause();
  else if (commande === "lecture") son.play().catch(() => {});
  else if (commande === "arreter") arreter();
  else if (commande === "volume" && n) { volume = Math.min(100, +n[1]) / 100; regler(); }
  else return null;
  return { reponse: { fait: true, lecteur } };
}

$("radio-pause").onclick = () => (son.paused ? son.play().catch(() => montrer("ne répond pas")) : son.pause());
$("radio-arret").onclick = arreter;
