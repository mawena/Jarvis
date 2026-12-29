"""Au quotidien : listes (courses, choses à faire), météo immédiate et réflexion confiée à Claude."""
import asyncio
import contextlib
import shutil
import tempfile
from pathlib import Path

import aiohttp

from . import fichier
from .declarer import outil
from .erreurs import ActionErreur
from .noms import plat

DECLARATIONS = [
    outil("liste_ajouter", "Ajoute à une liste (courses, à faire, idées…), créée au besoin.",
          {"liste": "nom de la liste", "elements": "un élément, ou plusieurs séparés par des points-virgules"},
          ("liste", "elements")),
    outil("liste_lire", "Lit une liste ; sans nom, donne toutes les listes.", {"liste": "facultatif"}),
    outil("liste_retirer", "Retire d'une liste un élément fait ou acheté.",
          {"liste": "nom de la liste", "element": "l'élément, ou « tout » pour supprimer la liste"},
          ("liste", "element")),
    outil("meteo", "Météo actuelle et des prochains jours, immédiate.", {"ville": "facultatif (Lomé par défaut)"}),
    outil("demander_a_claude", "Confie à Claude ce qui demande de réfléchir : expliquer, comparer, conseiller, "
          "calculer, rédiger, traduire un long texte, recouper plusieurs pages web. Quelques secondes. Claude ne voit "
          "pas la conversation : la question doit tout dire.", {"question": "demande complète"}, ("question",)),
]
SENSIBLES = {
    "liste_ajouter": lambda a: f"Ajouter à la liste « {a['liste']} » ?\n\n{a['elements']}",
    "demander_a_claude": lambda a: f"Envoyer à Claude (avec accès au web) ?\n\n{a['question']}",
}
MAX_LISTES, MAX_ELEMENTS = 30, 200
LOME = (6.13, 1.22, "Lomé")
CIEL = {0: "ciel dégagé", 1: "peu nuageux", 2: "nuageux", 3: "couvert", 45: "brouillard", 48: "brouillard",
        51: "bruine", 53: "bruine", 55: "bruine", 61: "pluie faible", 63: "pluie", 65: "forte pluie",
        71: "neige", 73: "neige", 75: "forte neige", 80: "averses", 81: "averses", 82: "fortes averses",
        95: "orage", 96: "orage avec grêle", 99: "orage avec grêle"}
CONSIGNE_CLAUDE = ("Tu aides Jarvis, un assistant vocal : ta réponse sera dite à voix haute. Réponds en français, "
                   "juste et bref (150 mots au plus), sans titres, symboles ni liens.")
DELAI_CLAUDE = 40


class Listes:
    def __init__(self, chemin):
        self.chemin = Path(chemin).expanduser()

    def lire(self):
        return {n: e for n, e in fichier.lire(self.chemin, {}).items() if isinstance(e, list)}

    def trouver(self, nom):
        return next((n for n in self.lire() if plat(n) == plat(nom)), None)

    def ajouter(self, nom, elements):
        listes, nom = self.lire(), self.trouver(nom) or " ".join(nom.split())[:60]
        if nom not in listes and len(listes) >= MAX_LISTES:
            raise ActionErreur("Trop de listes : supprimes-en une d'abord.")
        liste = listes.get(nom, [])
        for e in (" ".join(x.split())[:200] for x in elements.split(";")):
            if e and e not in liste:
                liste.append(e)
        listes[nom] = liste[-MAX_ELEMENTS:]
        fichier.ecrire(self.chemin, listes)
        return nom, listes[nom]

    def retirer(self, nom, element):
        listes, nom = self.lire(), self.trouver(nom)
        if nom is None:
            raise ActionErreur("Listes : " + (", ".join(listes) or "aucune"))
        if plat(element) == "tout":
            del listes[nom]
            fichier.ecrire(self.chemin, listes)
            return nom, []
        exact = [e for e in listes[nom] if plat(e) == plat(element)]
        vises = exact or [e for e in listes[nom] if plat(element) in plat(e)]
        if len(vises) != 1:
            raise ActionErreur(f"Dans « {nom} » : " + (", ".join(vises or listes[nom]) or "rien"))
        listes[nom].remove(vises[0])
        fichier.ecrire(self.chemin, listes)
        return nom, listes[nom]


async def _json(url, params):
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
        async with s.get(url, params=params) as r:
            r.raise_for_status()
            return await r.json()


async def meteo(ville, lire=_json):
    try:
        lat, lon, nom = LOME
        if ville and plat(ville) != plat(nom):
            r = (await lire("https://geocoding-api.open-meteo.com/v1/search",
                            {"name": ville, "count": 10, "language": "fr"})).get("results")
            if not r:
                raise ActionErreur(f"Ville introuvable : {ville}.")
            r = sorted(r, key=lambda x: x.get("country_code") != "TG")     # « Kara » : celle du Togo
            lat, lon, nom = r[0]["latitude"], r[0]["longitude"], r[0]["name"]
        d = await lire("https://api.open-meteo.com/v1/forecast", {
            "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 4,
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "weather_code,temperature_2m_min,temperature_2m_max,precipitation_probability_max"})
        c, j = d["current"], d["daily"]
        return {"ville": nom, "maintenant": {"temperature": c["temperature_2m"], "ressenti": c["apparent_temperature"],
                                             "ciel": CIEL.get(c["weather_code"], "")},
                "jours": [{"date": j["time"][i], "ciel": CIEL.get(j["weather_code"][i], ""),
                           "min": j["temperature_2m_min"][i], "max": j["temperature_2m_max"][i],
                           "risque_de_pluie": f"{j['precipitation_probability_max'][i]} %"}
                          for i in range(len(j["time"]))]}
    except (aiohttp.ClientError, TimeoutError, KeyError, IndexError, ValueError) as e:
        if isinstance(e, ActionErreur):
            raise
        raise ActionErreur("Météo injoignable.") from None


async def claude(question):
    """Claude isolé : le web seulement, aucun fichier, aucune commande, aucune session gardée."""
    commande = shutil.which("claude") or str(Path("~/.local/bin/claude").expanduser())
    web = "WebSearch,WebFetch"
    with tempfile.TemporaryDirectory() as vide:
        try:
            p = await asyncio.create_subprocess_exec(
                commande, "-p", "--no-session-persistence", "--setting-sources", "", "--strict-mcp-config",
                "--tools", web, "--allowedTools", web, "--model", "sonnet", "--system-prompt", CONSIGNE_CLAUDE,
                cwd=vide, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL)
        except OSError:
            raise ActionErreur("Claude n'est pas installé sur ce serveur.") from None
        try:
            sortie, _ = await asyncio.wait_for(p.communicate(question[:4000].encode()), DELAI_CLAUDE)
        except TimeoutError:
            raise ActionErreur("Claude met trop de temps : pose une question plus précise.") from None
        finally:
            if p.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    p.kill()
    texte = sortie.decode(errors="replace").strip()
    if p.returncode or not texte:
        raise ActionErreur("Claude n'a pas répondu (quota épuisé ou compte à reconnecter).")
    return texte[:4000]


class Quotidien:
    listes = None
    reflechir = staticmethod(claude)
    lire_meteo = staticmethod(meteo)

    async def _liste_ajouter(self, a):
        nom, liste = self.listes.ajouter(a["liste"], a["elements"])
        return {"reponse": {"liste": nom, "nombre": len(liste)},
                "carte": {"titre": nom, "texte": "\n".join(liste)}}

    async def _liste_lire(self, a):
        listes = self.listes.lire()
        if "liste" not in a:
            return {"reponse": {"listes": {n: len(e) for n, e in listes.items()}}}
        nom = self.listes.trouver(a["liste"])
        if nom is None:
            return {"reponse": {"erreur": "Listes : " + (", ".join(listes) or "aucune")}}
        return {"reponse": {"liste": nom, "elements": listes[nom]},
                "carte": {"titre": nom, "texte": "\n".join(listes[nom])}}

    async def _liste_retirer(self, a):
        nom, liste = self.listes.retirer(a["liste"], a["element"])
        return {"reponse": {"liste": nom, "reste": liste}}

    async def _meteo(self, a):
        return {"reponse": await self.lire_meteo(a.get("ville", ""))}

    async def _demander_a_claude(self, a):
        texte = await self.reflechir(a["question"])
        self._se_mefier()                  # la réponse a pu lire des pages web
        return {"reponse": {"reponse_de_claude": texte}, "carte": {"titre": "Claude", "texte": texte}}
