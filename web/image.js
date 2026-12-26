// Montrer une photo ou l'écran à Jarvis : une seule image, réduite sur l'appareil, envoyée sur un geste.
import { api } from "./api.js";

const COTE = 1280;
const $ = (id) => document.getElementById(id);

function reduire(source, l, h) {
  const r = Math.min(1, COTE / Math.max(l, h));
  const c = Object.assign(document.createElement("canvas"), { width: Math.round(l * r), height: Math.round(h * r) });
  c.getContext("2d").drawImage(source, 0, 0, c.width, c.height);
  return c;
}

async function photo(fichier) {
  const image = await createImageBitmap(fichier).catch(() => { throw new Error("Image illisible."); });
  try { return reduire(image, image.width, image.height); } finally { image.close(); }
}

async function ecran() {
  const flux = await navigator.mediaDevices.getDisplayMedia({ video: true });
  try {
    const v = Object.assign(document.createElement("video"), { srcObject: flux, muted: true });
    await v.play();
    await new Promise((f) => setTimeout(f, 300));      // laisser partir la fenêtre de choix
    return reduire(v, v.videoWidth, v.videoHeight);
  } finally { flux.getTracks().forEach((t) => t.stop()); }
}

// `envoyer(base64, canvas)` : donné par app.js ; `dire(message)` : erreurs
export function brancher(envoyer, dire) {
  const faire = async (lire) => {
    try {
      const c = await lire();
      await api("/api/image");                         // avant l'envoi : le serveur se méfie de ce qui y est écrit
      await envoyer(c.toDataURL("image/jpeg", 0.8).split(",")[1], c);
    } catch (e) { if (e.name !== "NotAllowedError") dire(e.message); }
  };
  $("photo").onclick = () => $("fichier").click();
  $("fichier").onchange = () => {
    const f = $("fichier").files[0];
    $("fichier").value = "";
    if (f) faire(() => photo(f));
  };
  $("ecran").hidden = !navigator.mediaDevices?.getDisplayMedia;
  $("ecran").onclick = () => faire(ecran);
}
