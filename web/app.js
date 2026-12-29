import { Audio16 } from "./audio.js";
import { Eveil } from "./eveil.js";
import { api } from "./api.js";
import { baisser, jouer, obeir } from "./media.js";
import { base64, ouvrir } from "./live.js";
import { brancher } from "./image.js";
import { conge } from "./conge.js";

const $ = (id) => document.getElementById(id);
const TEXTES = {
  arret: ["À l'arrêt", "Touche le cercle pour parler."],
  veille: ["En veille : dis « Hey Jarvis »", "Rien n'est envoyé avant « Hey Jarvis »."],
  connexion: ["Connexion…", "Tu peux déjà parler."],
  ecoute: ["Je t'écoute", "Touche le cercle pour me mettre en veille."],
  parle: ["Jarvis parle", "Parle pour l'interrompre."],
  action: ["J'agis…", "Un instant."],
  erreur: ["Erreur", "Touche le cercle pour réessayer."],
};

const audio = new Audio16(surBloc);
const eveil = new Eveil(() => { if (annonce || adieu) terminer(); audio.bip(); demarrer(); });
let lien = null;          // connexion Live prête
let generation = 0;       // change à chaque fin : les réponses d'une conversation close sont ignorées
let enCours = false;      // conversation demandée (connexion comprise)
let attente = [];         // voix captée pendant la connexion : rien n'est perdu
let activite = 0, silence = 25000, actions = 0, niveau = 0, etat = "arret";
let poignee = null, poigneeA = 0;
let voix = null;          // celle de la dernière conversation
let bulles = {};
let annonce = null;       // Jarvis parle de lui-même : le micro ne part pas, aucun outil n'agit
const aDire = [];
let dit = "";             // phrase en cours de l'utilisateur
let tour = { moi: "", jarvis: "" };   // tour de parole, gardé par le serveur pour tous les appareils
let adieu = 0;            // congé reçu (heure) : le micro n'est plus écouté, Jarvis finit sa phrase puis se met en veille
let eveilPrete = false;   // « Hey Jarvis » écouté à la suite d'un congé, sans que la case ait été cochée
let avance = null;        // jeton préparé pendant la veille : la connexion part aussitôt
const AGE_MAX = 9 * 60e3; // le serveur accorde 10 minutes pour l'ouvrir

function prevoir() {
  if (enCours || !$("eveil").checked || !audio.flux || (avance && Date.now() - avance.a < AGE_MAX)) return;
  const p = api("/api/session");
  avance = { a: Date.now(), p };
  p.catch(() => { if (avance?.p === p) avance = null; });
}

function session() {
  const a = avance;
  avance = null;
  return a && Date.now() - a.a < AGE_MAX ? a.p.catch(() => api("/api/session")) : api("/api/session");
}

// l'heure est celle de l'appareil, au moment d'ouvrir
// Session du chat d'où l'on parle (panneau ouvert dans CCS) : { id, nom, projet, machine }
let contexte = null;
const ICI = /^(ici|cette session|la session|session courante)$/i;

function situation() {
  if (!contexte) return [];
  const dit = (s) => String(s || "").replace(/[«»\s]+/g, " ").trim().slice(0, 80);
  return [{ text: `L'utilisateur te parle depuis le chat de la session Claude « ${dit(contexte.nom)} » (projet « ${dit(contexte.projet)} »). `
    + "« Ici », « il », « lui », « Claude », « cette session » : c'est elle. Pour elle, donne session = ici dans les outils "
    + "(lire_session, ecrire_session, repondre_session, suivre_session, interrompre_session, lire_sous_agent). "
    + "« Dis-lui de… », ou une demande de code ou de travail sur ce projet : ecrire_session avec session = ici, plutôt que lancer_claude. "
    + "Lis la session avant d'en parler." }];
}

function aLHeure(setup, fil) {
  const maintenant = new Date().toLocaleString("fr-FR", { dateStyle: "full", timeStyle: "short" });
  const fuseau = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return { ...setup, systemInstruction: { parts: [...setup.systemInstruction.parts, ...(fil ? [{ text: fil }] : []), ...situation(), { text: `Date et heure : ${maintenant} (${fuseau}).` }] } };
}

function afficherEtat(nom, detail) {
  etat = nom;
  baisser(enCours);
  document.body.dataset.etat = nom;
  $("etat").textContent = detail || TEXTES[nom][0];
  $("aide").textContent = TEXTES[nom][1];
}

function repos() {
  afficherEtat($("eveil").checked && audio.flux ? "veille" : "arret");
  prevoir();
}

function surBloc(pcm) {
  let s = 0;
  for (const v of pcm) s += v * v;
  niveau = Math.min(1, Math.sqrt(s / pcm.length) / 6000);
  if (!enCours || annonce || adieu) { if ($("eveil").checked) eveil.ajouter(pcm); return; }
  for (const bloc of audio.sansEcho(pcm)) {
    const message = { realtimeInput: { audio: { data: base64(bloc), mimeType: "audio/pcm;rate=16000" } } };
    if (lien) lien.envoyer(message);
    else if (attente.length < 100) attente.push(message);
  }
}

async function demarrer(aAnnoncer = null) {
  if (enCours) return;
  enCours = true;
  annonce = aAnnoncer;
  const g = ++generation;
  attente = [];
  bulles = {};
  afficherEtat("connexion");
  try {
    // une annonce n'a besoin que du haut-parleur
    if (annonce) await audio.preparer(); else await audio.ouvrir();
    let erreur;
    const reprise = poignee && Date.now() - poigneeA < 3600e3 ? poignee : null;
    for (const essai of reprise ? [reprise, null] : [null]) {
      const [s, { texte: fil }] = await Promise.all([session(), api("/api/contexte").catch(() => ({}))]);
      if (essai && voix !== null && s.voix !== voix) continue;        // voix changée : une reprise garderait l'ancienne
      voix = s.voix;
      silence = s.silence_s * 1000;
      for (const [i, modele] of s.modeles.entries()) {
        // un jeton ne sert qu'à une connexion : le modèle de secours en demande un autre
        const jeton = i ? (await api("/api/session")).jeton : s.jeton;
        try {
          const l = await ouvrir({ jeton, modele, setup: aLHeure(s.setup, fil), poignee: essai,
            surMessage: (m) => g === generation && surMessage(m), surFin: (e) => g === generation && surFin(e) });
          if (g !== generation) return l.fermer();
          lien = l;
          attente.forEach(l.envoyer);
          attente = [];
          activite = Date.now();
          afficherEtat(annonce ? "parle" : "ecoute");
          if (annonce) l.envoyer({ realtimeInput: { text: `[ANNONCE] ${annonce.titre}. ${annonce.texte}` } });
          return;
        } catch (e) { erreur = e; }
      }
    }
    throw erreur;
  } catch (e) {
    if (g !== generation) return;
    terminer();
    const refus = e.name === "NotAllowedError";
    afficherEtat("erreur", refus ? "Micro refusé : autorise-le dans le navigateur." : e.message);
  }
}

// Fin d'une conversation, quelle qu'en soit la manière (cercle, silence, « merci ») : le micro reste ouvert pour le seul
// « Hey Jarvis », sur l'appareil. Décocher la case ou fermer le panneau le coupe.
function veiller() {
  if ($("eveil").checked || !audio.flux) return;
  $("eveil").checked = eveilPrete = true;      // avant la fin de la conversation : le micro reste ouvert, pour ce seul mot
  eveil.charger().catch(() => { $("eveil").checked = eveilPrete = false; if (!enCours) { audio.fermer(); repos(); } });
}

// « Merci », « arrête de m'écouter » : plus rien n'est pris en compte avant « Hey Jarvis ».
function prendreConge() {
  if (adieu || annonce) return;
  adieu = Date.now();
  veiller();
}

// Micro repris par le système ou débranché : sans cela, la page se dirait en veille sans rien entendre.
let reprise = null;
function reprendreMicro() {
  clearTimeout(reprise);
  if (enCours || !$("eveil").checked || audio.flux) return;
  audio.ouvrir().then(() => { eveil.vider(); if (!enCours) repos(); }, (e) => {
    if (enCours || !$("eveil").checked) return;
    afficherEtat("erreur", e.name === "NotAllowedError" ? "Micro refusé : autorise-le dans le navigateur." : "Micro perdu : nouvel essai…");
    if (e.name !== "NotAllowedError") reprise = setTimeout(reprendreMicro, 5000);
  });
}
audio.surPerte = () => { if (enCours && !annonce) terminer(); reprendreMicro(); };

function finDePhrase() {
  if (dit && conge(dit)) prendreConge();
  dit = "";
}

function garderTour() {
  const { moi, jarvis } = tour;
  tour = { moi: "", jarvis: "" };
  if (moi.trim() || jarvis.trim()) api("/api/echange", { moi, jarvis }).catch(() => {});
}

function terminer() {
  garderTour();
  generation += 1;
  adieu = 0;
  dit = "";
  lien?.fermer();
  lien = null;
  enCours = false;
  annonce = null;
  attente = [];
  actions = 0;
  audio.couper();
  eveil.vider();
  if (!$("eveil").checked) audio.fermer();
  repos();
}

function surFin(e) {
  const attendue = e.code === 1000 || e.code === 1001;
  terminer();
  if (!attendue) note(`Conversation coupée (${e.code}). Elle reprendra où elle en était.`);
}

function ligne(classe, texte) {
  $("fil").querySelector(".vide")?.remove();
  const li = document.createElement("li");
  li.className = classe;
  li.textContent = texte;
  $("fil").append(li);
  li.scrollIntoView({ block: "nearest" });
  return li;
}
const note = (t) => ligne("note", t);

function transcrire(qui, texte) {
  bulles[qui] ??= ligne(qui, "");
  bulles[qui].textContent += texte;
  bulles[qui].scrollIntoView({ block: "nearest" });
}

function surMessage(m) {
  const c = m.serverContent;
  if (c) {
    if (c.inputTranscription?.text) { dit += c.inputTranscription.text; tour.moi += c.inputTranscription.text; transcrire("moi", c.inputTranscription.text); activite = Date.now(); }
    if (c.modelTurn || c.outputTranscription || c.turnComplete) finDePhrase();
    if (c.outputTranscription?.text) { tour.jarvis += c.outputTranscription.text; transcrire("jarvis", c.outputTranscription.text); }
    for (const p of c.modelTurn?.parts || []) if (p.inlineData) { audio.jouer(p.inlineData.data); activite = Date.now(); }
    if (c.interrupted) audio.couper();
    if (c.turnComplete || c.interrupted) { bulles = {}; garderTour(); }
    if (c.turnComplete && annonce) annonce.dite = true;
    if (c.turnComplete && adieu) adieu = 1;               // sa phrase est finie
  }
  if (m.toolCall) for (const appel of m.toolCall.functionCalls || []) agir(appel);
  if (m.sessionResumptionUpdate?.resumable) { poignee = m.sessionResumptionUpdate.newHandle; poigneeA = Date.now(); }
  if (m.goAway) { terminer(); demarrer(); }
}

async function agir({ id, name, args }) {
  if (name === "mettre_en_veille" && !annonce) { prendreConge(); lien?.envoyer({ toolResponse: { functionResponses: [{ id, name, response: { fait: true } }] } }); return; }
  const g = generation;
  actions += 1;
  let resultat;
  try {
    if (annonce) throw new Error("Aucune action pendant une annonce.");
    if (contexte && ICI.test(args?.session || "")) args = { ...args, session: contexte.id, ...(contexte.machine ? { machine: contexte.machine } : {}) };
    resultat = obeir(name, args) || await api("/api/outil", { nom: name, args: args || {} });
  } catch (e) { resultat = { reponse: { erreur: e.message } }; }
  if (resultat.cartes?.length) [...resultat.cartes].reverse().forEach(carte);
  else if (resultat.carte) carte(resultat.carte);
  if (resultat.media) jouer(resultat.media);
  if (["memoriser", "oublier", "changer_voix"].includes(name)) avance = null;
  if (resultat.confirmation) demander(resultat.confirmation);
  if (g !== generation) return;
  actions -= 1;
  activite = Date.now();
  lien?.envoyer({ toolResponse: { functionResponses: [{ id, name, response: resultat.reponse }] } });
}

function element(nom, attributs, ...enfants) {
  const e = Object.assign(document.createElement(nom), attributs);
  e.append(...enfants);
  return e;
}

function carte({ titre, texte, lien: url }) {
  $("cartes").querySelector(".vide")?.remove();
  const c = element("article", { className: "carte" }, element("h3", { textContent: titre }));
  if (texte) c.append(element("p", { textContent: texte }));
  if (url?.startsWith("https://")) c.append(element("a", { href: url, target: "_blank", rel: "noopener", textContent: "Ouvrir" }));
  $("cartes").prepend(c);
}

function demander({ id, question }) {
  const bloc = element("article", { className: "carte question", role: "alertdialog" }, element("p", { textContent: question }));
  const repondre = async (accepte) => {
    bloc.remove();
    try {
      const r = await api("/api/confirmer", { id, accepte });
      note(r.message);
      if (r.confirmation) demander(r.confirmation);
    }
    catch (e) { note(e.message); }
  };
  bloc.append(element("div", { className: "choix" },
    element("button", { type: "button", className: "fort", textContent: "Confirmer", onclick: () => repondre(true) }),
    element("button", { type: "button", textContent: "Annuler", onclick: () => repondre(false) })));
  $("confirmations").append(bloc);
  bloc.scrollIntoView({ block: "nearest" });
  setTimeout(() => bloc.remove(), 90000);
}

let verrou = null;
async function garderAllume(oui) {
  try {
    if (oui && !verrou) { verrou = await navigator.wakeLock?.request("screen"); verrou?.addEventListener("release", () => { verrou = null; }); }
    else if (!oui) { await verrou?.release(); verrou = null; }
  } catch { verrou = null; }
}

$("eveil").addEventListener("change", async () => {
  eveilPrete = false;
  const oui = $("eveil").checked;
  localStorage.setItem("eveil", oui ? "1" : "");
  garderAllume(oui);
  try {
    if (oui) { await eveil.charger(); await audio.ouvrir(); eveil.vider(); }
    else if (!enCours) audio.fermer();
    if (!enCours) repos();
  } catch (e) {
    $("eveil").checked = false;
    afficherEtat("erreur", e.name === "NotAllowedError" ? "Micro refusé : autorise-le dans le navigateur." : `Écoute impossible : ${e.message}`);
  }
});
$("orbe").addEventListener("click", () => {
  if (annonce) { terminer(); demarrer(); }                     // répondre à ce qu'il vient de dire
  else if (enCours) { veiller(); terminer(); }
  else demarrer();
});
$("saisie").addEventListener("submit", async (e) => {
  e.preventDefault();
  const texte = $("texte").value.trim();
  if (!texte) return;
  $("texte").value = "";
  if (annonce) terminer();
  if (!enCours) await demarrer();
  if (!lien) return;
  ligne("moi", texte);
  tour.moi += texte;
  bulles = {};
  activite = Date.now();
  lien.envoyer({ realtimeInput: { text: texte } });
});
brancher(async (data, toile) => {
  if (annonce) terminer();
  if (!enCours) await demarrer();
  if (!lien) throw new Error("Jarvis n'est pas joignable : l'image n'est pas partie.");
  ligne("moi", "").append(toile);
  bulles = {};
  activite = Date.now();
  lien.envoyer({ realtimeInput: { video: { data, mimeType: "image/jpeg" } } });
  // Gemini ne garantit aucun ordre entre image et texte : sans cette pause, il répond avant de l'avoir vue
  const g = generation;
  await new Promise((f) => setTimeout(f, 1000));
  if (g !== generation) return;
  lien.envoyer({ realtimeInput: { text: "Voici une image. Dis en une phrase ce que tu vois, puis attends ma question." } });
}, note);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible" || !$("eveil").checked) return;
  if (!eveilPrete) garderAllume(true);
  audio.reprendre();
  reprendreMicro();
});
setInterval(() => {
  if (!lien) { if (aDire.length && !enCours && audio.debloque) direSuite(); return prevoir(); }
  if (audio.parle || actions) activite = Date.now();
  if (annonce) { if (annonce.dite && !audio.parle) { terminer(); direSuite(); } else if (Date.now() - activite > silence) terminer(); return; }
  if (adieu && !audio.parle && Date.now() - adieu > 5000) return terminer();
  const voulu = actions ? "action" : audio.parle ? "parle" : "ecoute";
  if (voulu !== etat) afficherEtat(voulu);
  if (Date.now() - activite > silence) { veiller(); terminer(); }
}, 200);

// Rappels et travaux terminés : affichés sur toutes les pages ouvertes, dits par une seule.
async function direSuite() {
  while (aDire.length && !enCours) {
    const a = aDire.shift();
    const { parle } = await api("/api/prendre", { id: a.id }).catch(() => ({}));
    if (parle && !enCours) { audio.bip(); return demarrer(a); }
  }
}

async function suivreAnnonces() {
  let ou = {};
  for (;;) {
    try {
      const r = await api("/api/annonces", ou);
      for (const a of r.annonces) { carte({ titre: a.titre, texte: a.texte.slice(0, 600) }); aDire.push(a); }
      ou = { serie: r.serie, n: r.n };
      // sans geste sur la page, le navigateur interdit le son : la carte suffit
      if (audio.debloque) direSuite(); else aDire.length = 0;
    } catch { await new Promise((f) => setTimeout(f, 15000)); }
  }
}
suivreAnnonces();

// Le chat d'où l'on parle : { compact, session: { id, nom, projet, machine } ou null, parler }. `parler` absent : l'écoute
// ne change pas. Appelé par le message de CCS web, ou directement par l'appli iPhone.
window.jarvisContexte = (d) => {
  document.documentElement.classList.toggle("compact", Boolean(d.compact));
  const s = d.session && typeof d.session.id === "string" ? d.session : null;
  if (s?.id !== contexte?.id) { poignee = null; if (enCours && !annonce) terminer(); }     // autre sujet : rien à reprendre
  contexte = s;
  if (d.parler === true) { if (annonce) terminer(); demarrer(); }
  else if (d.parler === false && !annonce) {
    if (eveilPrete) { $("eveil").checked = eveilPrete = false; if (!enCours) { audio.fermer(); repos(); } }
    if (enCours) terminer();
  }
};

// dans l'onglet Jarvis de CCS : prévenir le cadre que la page est bien là (sinon il propose un lien)
if (parent !== window) {
  document.documentElement.classList.add("integre");
  // CCS (seul site admis à nous afficher, voir la CSP) dit la présentation, la session et l'écoute
  addEventListener("message", (e) => {
    const d = e.source === parent && e.data?.ccs;
    if (d) window.jarvisContexte(d);
  });
  parent.postMessage({ jarvis: "pret" }, "*");
}

const toile = $("onde").getContext("2d");
let lisse = 0, couleur = "";
const calme = matchMedia("(prefers-reduced-motion: reduce)");
function dessiner(t) {
  const n = audio.parle ? audio.niveauSortie() : audio.flux ? niveau : 0;
  lisse += (n - lisse) * 0.2;
  couleur = getComputedStyle(document.body).getPropertyValue("--onde");
  toile.clearRect(0, 0, 480, 480);
  toile.strokeStyle = couleur;
  const actif = etat === "ecoute" || etat === "parle" || etat === "action" || etat === "connexion";
  for (let i = 0; i < 4; i++) {
    const souffle = calme.matches ? 0 : Math.sin(t / 900 + i) * 3;
    toile.globalAlpha = (actif ? 0.9 : 0.45) - i * 0.18;
    toile.lineWidth = i ? 2 : 5;
    toile.beginPath();
    toile.arc(240, 240, 90 + i * 30 + lisse * (20 + i * 14) + souffle, 0, Math.PI * 2);
    toile.stroke();
  }
  if (actif && !calme.matches) {
    toile.globalAlpha = 1;
    toile.lineWidth = 6;
    for (let i = 0; i < 3; i++) {
      const a = t / 700 + (i * Math.PI * 2) / 3;
      toile.beginPath();
      toile.arc(240, 240, 66, a, a + 1.2);
      toile.stroke();
    }
  }
  requestAnimationFrame(dessiner);
}
requestAnimationFrame(dessiner);

if (localStorage.getItem("eveil")) {
  $("eveil").checked = true;
  $("eveil").dispatchEvent(new Event("change"));
}
