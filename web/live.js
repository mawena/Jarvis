// Une connexion à Gemini Live, ouverte directement depuis le navigateur avec un jeton éphémère.
const URL_LIVE = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained";

export function base64(pcm) {
  const o = new Uint8Array(pcm.buffer, pcm.byteOffset, pcm.byteLength);
  let s = "";
  for (let i = 0; i < o.length; i += 0x8000) s += String.fromCharCode(...o.subarray(i, i + 0x8000));
  return btoa(s);
}

// Promesse tenue quand la conversation est prête (`setupComplete`).
export function ouvrir({ jeton, modele, setup, poignee, surMessage, surFin }) {
  return new Promise((resoudre, rejeter) => {
    const ws = new WebSocket(`${URL_LIVE}?access_token=${encodeURIComponent(jeton)}`);
    ws.binaryType = "arraybuffer";
    let pret = false;
    const delai = setTimeout(() => ws.close(), 10000);
    const lien = {
      envoyer: (m) => { if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(m)); },
      fermer: () => { ws.onclose = null; ws.close(); },
    };
    ws.onopen = () => lien.envoyer({ setup: { ...setup, model: `models/${modele}`, sessionResumption: poignee ? { handle: poignee } : {} } });
    ws.onmessage = (e) => {
      const m = JSON.parse(typeof e.data === "string" ? e.data : new TextDecoder().decode(e.data));
      if (m.setupComplete) { pret = true; clearTimeout(delai); resoudre(lien); }
      else surMessage(m);
    };
    ws.onclose = (e) => {
      clearTimeout(delai);
      if (pret) surFin(e);
      else if (/quota/i.test(e.reason)) rejeter(new Error("Quota gratuit de Gemini épuisé : réessaie plus tard."));
      else rejeter(new Error(`Gemini a fermé la connexion (${e.code}${e.reason ? ` : ${e.reason.slice(0, 120)}` : ""})`));
    };
  });
}
