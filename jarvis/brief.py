"""Brief du matin : rendez-vous, courriels à lire, sessions finies dans la nuit.

Deux formes. L'outil `brief` rassemble le détail quand on le demande. L'annonce du matin part toute
seule : elle ne contient que des nombres, une heure et des noms de sessions, jamais le texte d'un
courriel ou d'un rendez-vous (elle s'affiche sur les téléphones et vient de l'extérieur).
"""
import asyncio
import datetime as dt
import logging
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from . import ccs, courriel, fichier
from .agenda import Agenda, AgendaErreur
from .comptes import GMAIL
from .courriel import CourrielErreur
from .messages import Messages
from .tri import trier

log = logging.getLogger("jarvis.brief")
SOIR = dt.time(21)       # la nuit commence la veille à cette heure
RETARD = 2 * 3600        # serveur arrêté à l'heure dite : plus tard que ça, le brief est sauté
MAX_RDV, MAX_MESSAGES = 20, 12


class BriefErreur(ValueError):
    pass


async def tous(taches):
    """Résultats et erreurs : une boîte en panne n'empêche pas de lire les autres."""
    r = await asyncio.gather(*taches, return_exceptions=True)
    for x in r:
        if isinstance(x, BaseException) and not isinstance(x, (CourrielErreur, AgendaErreur)):
            raise x
    return ([x for x in r if not isinstance(x, BaseException)],
            [str(x) for x in r if isinstance(x, BaseException)])


def pluriel(n, un, des):
    return f"{un if n == 1 else f'{n} {des}'}"


class Brief:
    TITRE, HEURE = "Brief du matin", "07:30"

    def __init__(self, chemin=None, comptes=None, agenda=None, suivi=None, passerelle=None, rappels=None,
                 annonces=None, fuseau="Africa/Lome", horloge=time.time, recents=courriel.recents, appeler=ccs.appeler,
                 messages=None, nom=""):
        self.chemin = Path(chemin).expanduser() if chemin else None
        self.comptes, self.agenda = comptes, agenda or Agenda()
        self.suivi, self.passerelle, self.rappels = suivi, passerelle, rappels
        self.annonces, self.fuseau, self.horloge = annonces, ZoneInfo(fuseau), horloge
        self.recents, self.appeler = recents, appeler
        self.messages, self.nom = messages if messages is not None else Messages(), nom
        r = fichier.lire(self.chemin, {}) if self.chemin else {}
        self.actif = r.get("actif") is not False
        self.heure = r["heure"] if self._lire_heure(r.get("heure")) else self.HEURE
        self.dernier = str(r.get("dernier", ""))

    # ---- réglages ----

    @staticmethod
    def _lire_heure(texte):
        m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", texte) if isinstance(texte, str) else None
        return dt.time(int(m[1]), int(m[2])) if m else None

    def _garder(self):
        if self.chemin:
            fichier.ecrire(self.chemin, {"actif": self.actif, "heure": self.heure, "dernier": self.dernier})

    def vue(self):
        return {"actif": self.actif, "heure": self.heure}

    def regler(self, actif=None, heure=None):
        if heure is not None:
            heure = str(heure).strip().replace("h", ":")
            heure = heure + "00" if heure.endswith(":") else heure
            heure = heure.zfill(5)
            if not self._lire_heure(heure):
                raise BriefErreur("Heure illisible : attendu HH:MM.")
            self.heure = heure
        if actif is not None:
            self.actif = bool(actif)
        self._garder()
        return self.vue()

    # ---- contenu ----

    def _comptes(self, genre):
        return self.comptes.de_type(genre) if self.comptes else []

    @property
    def externe(self):
        """Vrai si le brief lit des textes écrits par d'autres."""
        return bool(self._comptes("agenda") or self._comptes("courriel") or self.messages.fils)

    async def travaux(self, depuis):
        """Travaux planifiés finis ou en échec depuis `depuis` : [{"projet", "etat"}]."""
        try:
            taches = (await self.appeler("tasks.list")).get("tasks") or []
        except ccs.CcsErreur:
            return []
        out = []
        for t in taches:
            passage = t if t.get("state") in ("done", "failed") else (t.get("extra") or {}).get("last_run") or {}
            if (passage.get("finished") or 0) >= depuis:
                out.append({"projet": str(t.get("cwd") or "").rstrip("/").rpartition("/")[2],
                            "etat": "fini" if passage.get("state") == "done" else "échec"})
        return out

    async def trier(self):
        """Non lus des dernières 24 heures, courriels et téléphone : (tri, erreurs)."""
        boites = self._comptes("courriel")
        depuis = dt.datetime.fromtimestamp(self.horloge(), self.fuseau) - dt.timedelta(hours=24)

        async def une(c):
            return {"boite": c["nom"], **await asyncio.to_thread(self.recents, c, depuis)}
        lus, erreurs = await tous(une(c) for c in boites)
        # une boîte Gmail reliée : ses notifications compteraient deux fois
        sans = ("Gmail",) if any(c["serveur"] == GMAIL for c in boites) else ()
        return trier(lus, self.messages.liste(sans=sans), self.nom), erreurs

    async def rassembler(self):
        maintenant = dt.datetime.fromtimestamp(self.horloge(), self.fuseau)
        jour = maintenant.date()
        debut = dt.datetime.combine(jour, dt.time(), self.fuseau)
        nuit = dt.datetime.combine(jour - dt.timedelta(days=1), SOIR, self.fuseau).timestamp()
        agendas, boites = self._comptes("agenda"), self._comptes("courriel")

        (rdv, e1), (tri, e2) = await asyncio.gather(
            tous(self.agenda.entre(c, debut, debut + dt.timedelta(days=1), self.fuseau) for c in agendas),
            self.trier())
        rdv = sorted((e for liste in rdv for e in liste), key=lambda e: e["debut"])
        # un rendez-vous déjà fini n'intéresse plus personne
        heure = maintenant.strftime("%Y-%m-%d %H:%M")
        rdv = [e for e in rdv if e.get("journee_entiere") or e["fin"] >= heure]
        sessions = self.passerelle.sessions if self.passerelle else []
        r = {"jour": str(jour), "heure": maintenant.strftime("%H:%M"),
             "rendez_vous": rdv[:MAX_RDV], "nombre_rendez_vous": len(rdv),
             "non_lus": tri["non_lus"], "a_lire": tri["a_lire"], "messages_a_lire": tri["messages"][:MAX_MESSAGES],
             "ecartes": tri["ecartes"],
             "rappels": [self.rappels.vue(x) for x in self.rappels.liste
                         if debut.timestamp() <= x["quand"] < debut.timestamp() + 86400] if self.rappels else [],
             "sessions_terminees": self.suivi.finies(nuit) if self.suivi else [],
             "sessions_en_attente": [s["nom"] for s in sessions if s["etat"] == "waiting"],
             "travaux": await self.travaux(nuit), "erreurs": e1 + e2}
        manque = [nom for nom, x in (("agenda", agendas), ("boîte mail", boites)) if not x]
        if manque:
            r["pas_relie"] = manque
        return r

    @staticmethod
    def sessions_dites(r, quand):
        """Phrases sur les sessions et les travaux planifiés, communes au matin et au soir."""
        phrases = []
        for noms, un, des in (
                (r["sessions_terminees"], f"Session finie {quand}", f"Sessions finies {quand}"),
                (r["sessions_en_attente"], "Une session t'attend", "Des sessions t'attendent"),
                ([t["projet"] for t in r["travaux"] if t["etat"] == "fini"], "Travail planifié fini", "Travaux planifiés finis"),
                ([t["projet"] for t in r["travaux"] if t["etat"] != "fini"], "Travail planifié en échec",
                 "Travaux planifiés en échec")):
            if noms:
                suite = f" et {len(noms) - 4} autres" if len(noms) > 4 else ""
                phrases.append(f"{un if len(noms) == 1 else des} : {', '.join(noms[:4])}{suite}")
        return phrases

    @staticmethod
    def resume(r):
        """L'annonce : aucun texte venu d'un courriel ou d'un agenda."""
        phrases = []
        n = r["nombre_rendez_vous"]
        if n:
            premier = next((e["debut"][11:16] for e in r["rendez_vous"] if not e.get("journee_entiere")), "")
            phrases.append(pluriel(n, "Un rendez-vous aujourd'hui", "rendez-vous aujourd'hui")
                           + (f", {'à' if n == 1 else 'le premier à'} {premier}" if premier else ""))
        elif "agenda" not in r.get("pas_relie", ()) and not r["erreurs"]:
            phrases.append("Aucun rendez-vous aujourd'hui")
        if r["non_lus"]:
            phrases.append(pluriel(r["non_lus"], "Un message non lu", "messages non lus")
                           + f", {r['a_lire'] or 'rien'} à lire")
        if r["rappels"]:
            phrases.append(pluriel(len(r["rappels"]), "Un rappel prévu", "rappels prévus"))
        phrases += Brief.sessions_dites(r, "cette nuit")
        if r["erreurs"]:
            phrases.append("Un compte n'a pas pu être lu")
        return ". ".join(phrases) + ". Demande-moi le brief pour le détail." if phrases else ""

    # ---- chaque matin ----

    async def verifier(self):
        """Publie le brief si c'est l'heure et qu'il ne l'a pas encore été aujourd'hui."""
        maintenant = dt.datetime.fromtimestamp(self.horloge(), self.fuseau)
        jour = maintenant.date()
        prevu = dt.datetime.combine(jour, self._lire_heure(self.heure), self.fuseau)
        retard = maintenant.timestamp() - prevu.timestamp()
        if not self.actif or self.dernier == str(jour) or not 0 <= retard < RETARD:
            return False
        self.dernier = str(jour)              # avant la lecture : jamais deux fois le même jour
        self._garder()
        texte = self.resume(await self.rassembler())
        if texte:
            await self.annonces.publier(self.TITRE, texte)
        return bool(texte)

    async def tourner(self):
        while True:
            try:
                await self.verifier()
            except Exception:
                log.exception("brief")
            await asyncio.sleep(20)
