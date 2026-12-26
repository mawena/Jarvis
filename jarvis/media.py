"""Musique et vidéo : piloter les lecteurs des appareils reliés à CCS, et lancer une radio."""
import asyncio
import re
from urllib.parse import quote

import aiohttp

from .erreurs import ActionErreur
from .noms import choisir

COMMANDES = {"lecture": "play", "pause": "pause", "arreter": "pause", "suivant": "next",
             "precedent": "prev", "volume": "volume", "avancer": "seek"}
ANNUAIRES = ("https://de1.api.radio-browser.info", "https://fi1.api.radio-browser.info")
ETATS = {"Playing": "en lecture", "Paused": "en pause", "Stopped": "arrêté"}


def lecteurs(appareils):
    return [{"appareil": d["device"], "appareil_nom": d.get("label") or d["device"], **p}
            for d in appareils for p in d.get("players") or []]


def dire(p):
    v = {"appareil": p["appareil_nom"], "lecteur": p["name"], "etat": ETATS.get(p["status"], p["status"])}
    if p.get("title"):
        v["titre"] = " – ".join(x for x in (p["title"], p.get("artist")) if x)
    if p.get("volume") is not None:
        v["volume"] = p["volume"]
    if p.get("can_next") is False:
        v["suivant"] = "non proposé par ce lecteur"
    return v


def viser(tous, commande, appareil="", lecteur=""):
    """Lecteurs concernés : ceux qui sont nommés, sinon ceux que l'ordre peut viser."""
    if appareil:
        nommes = choisir(appareil, tous, lambda p: (p["appareil"], p["appareil_nom"]))
        # « mon téléphone » ne ressemble à aucun nom : sans ambiguïté s'il n'y a qu'un appareil
        if not nommes and len({p["appareil"] for p in tous}) > 1:
            raise ActionErreur("Quel appareil : " + ", ".join(sorted({p["appareil_nom"] for p in tous})) + " ?")
        tous = nommes or tous
    if lecteur:
        tous = choisir(lecteur, tous, lambda p: (p["name"], p["id"]))
    if not tous:
        raise ActionErreur("Aucun lecteur ne correspond.")
    en_cours = [p for p in tous if p["status"] == "Playing"]
    if commande == "pause":
        return en_cours or tous[:1]
    if commande == "play":
        en_pause = [p for p in tous if p["status"] == "Paused"]
        return (en_pause or tous)[:1]
    choix = en_cours or tous
    if len(choix) > 1:
        raise ActionErreur("Plusieurs lecteurs : " + ", ".join(
            f"{p['name']} ({p['appareil_nom']})" for p in choix) + ". Lequel ?")
    return choix


def valeur(commande, brut):
    """Volume 0 à 100 ou relatif (« +10 ») ; déplacement en secondes, toujours relatif."""
    m = re.fullmatch(r"([+-]?)\s*(\d{1,5})\s*(?:%|s|secondes?)?", (brut or "").strip())
    if not m:
        if commande == "seek" and not brut:
            return "+30"
        raise ActionErreur("Valeur attendue : 0 à 100, ou +10 / -10 ; en secondes pour avancer.")
    signe, n = m[1], int(m[2])
    if commande == "seek":
        return f"{signe or '+'}{n}"
    if n > 100:
        raise ActionErreur("Le volume va de 0 à 100.")
    return f"{signe}{n}" if signe else n


async def trouver_radio(quoi):
    """Meilleure radio en direct pour ce nom, sinon pour ce genre musical (annuaire radio-browser)."""
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8),
                                     headers={"User-Agent": "Jarvis"}) as s:
        joignable = False
        for critere in ("name", "tag"):
            for hote in ANNUAIRES:
                try:
                    async with s.get(f"{hote}/json/stations/search", params={
                            critere: quoi, "hidebroken": "true", "is_https": "true", "limit": "20",
                            "order": "clickcount", "reverse": "true"}) as r:
                        stations = await r.json() if r.status == 200 else None
                except (aiohttp.ClientError, TimeoutError, ValueError):
                    continue
                if stations is None:
                    continue
                joignable = True
                # HLS n'est pas lu par tous les navigateurs ; MP3 et AAC le sont partout
                bonnes = [x for x in stations if not x.get("hls") and x.get("codec") in ("MP3", "AAC", "AAC+")
                          and str(x.get("url_resolved")).startswith("https://")]
                if critere == "name":
                    bonnes = choisir(quoi, bonnes, lambda x: (x["name"],)) or bonnes
                if bonnes:
                    return " ".join(str(bonnes[0]["name"]).split())[:80], bonnes[0]["url_resolved"]
                break
    raise ActionErreur("Aucune radio trouvée." if joignable else "Annuaire des radios injoignable.")


class Medias:
    """Outils `controler_media` et `jouer`."""

    async def _controler_media(self, a):
        commande = COMMANDES.get(a["commande"].lower())
        if commande is None and a["commande"].lower() != "etat":
            raise ActionErreur("Commande inconnue : etat, " + ", ".join(COMMANDES))
        tous = lecteurs((await self.appeler("audio.players"))["devices"])
        if not tous:
            raise ActionErreur("Aucun lecteur joignable. Sur le téléphone : ouvrir l'appli CCS et lui donner "
                               "l'accès aux notifications (Plus, Son) ; sur un PC : CCS à jour, allumé et relié au réseau maillé.")
        if commande is None:
            return {"reponse": {"lecteurs": [dire(p) for p in tous]}}
        extra = {"value": valeur(commande, a.get("valeur"))} if commande in ("volume", "seek") else {}
        vises = viser(tous, commande, a.get("appareil", ""), a.get("lecteur", ""))
        for p in vises:
            await self.appeler("audio.control", device=p["appareil"], player=p["id"], command=commande, **extra)
        await asyncio.sleep(1)            # l'appareil exécute puis rapporte son nouvel état
        cles = {(p["appareil"], p["id"]) for p in vises}
        apres = lecteurs((await self.appeler("audio.players"))["devices"])
        return {"reponse": {"ordre_envoye": a["commande"],
                            "etat_maintenant": [dire(p) for p in apres if (p["appareil"], p["id"]) in cles]}}

    async def _jouer(self, a):
        quoi, genre = a["quoi"].strip()[:120], a.get("genre", "musique").lower()
        if genre == "radio":
            nom, url = await self.trouver_radio(quoi)
            return {"reponse": {"lancee": nom, "note": "Ne parle presque pas : la radio démarre."},
                    "media": {"genre": "radio", "titre": nom, "url": url},
                    "carte": {"titre": f"Radio : {nom}", "texte": "En direct. « Pause », « arrête la radio »."}}
        base = "https://www.youtube.com/results?search_query=" if genre == "video" \
            else "https://music.youtube.com/search?q="
        lien = base + quote(quoi)
        sortie = {"reponse": {"note": "Sur Android, l'appli de musique s'ouvre si l'écran est allumé ; ailleurs, "
                                      "un lien à toucher est affiché. Dis-le, sans prétendre que ça joue."},
                  "carte": {"titre": quoi, "texte": "Vidéo" if genre == "video" else "Musique", "lien": lien}}
        if genre != "video":
            sortie["media"] = {"genre": "recherche", "texte": quoi, "url": lien}
        return sortie
