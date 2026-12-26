"""Rappels et minuteurs : gardés dans un fichier, ils survivent à un redémarrage."""
import asyncio
import datetime as dt
import logging
import secrets
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from . import fichier

log = logging.getLogger("jarvis.rappels")
REPETITIONS = {"jour": 1, "semaine": 7}
MAX = 200


class RappelErreur(ValueError):
    pass


class Rappels:
    def __init__(self, chemin, annonces, fuseau="Africa/Lome", horloge=time.time):
        self.chemin = Path(chemin).expanduser()
        self.annonces, self.fuseau, self.horloge = annonces, ZoneInfo(fuseau), horloge
        self.liste = [r for r in fichier.lire(self.chemin, [])
                      if isinstance(r, dict) and {"id", "texte", "quand"} <= r.keys()]
        self.change = asyncio.Event()

    def _garder(self):
        self.liste.sort(key=lambda r: r["quand"])
        fichier.ecrire(self.chemin, self.liste)
        self.change.set()

    def _heure(self, quand):
        try:
            t = dt.datetime.fromisoformat(quand)
        except ValueError:
            raise RappelErreur("Date illisible : attendu AAAA-MM-JJTHH:MM.") from None
        return (t if t.tzinfo else t.replace(tzinfo=self.fuseau)).timestamp()

    def ajouter(self, texte, quand=None, dans_minutes=None, repeter=None):
        if dans_minutes:
            try:
                t = self.horloge() + float(dans_minutes.replace(",", ".")) * 60
            except ValueError:
                raise RappelErreur("Durée illisible : attendu un nombre de minutes.") from None
        elif quand:
            t = self._heure(quand)
        else:
            raise RappelErreur("Il manque l'heure ou la durée.")
        maintenant = self.horloge()
        # `not` : refuse aussi « nan » ; un an d'avance au plus
        if not maintenant < t < maintenant + 366 * 86400:
            raise RappelErreur("Cette heure est passée, ou à plus d'un an.")
        if repeter and repeter not in REPETITIONS:
            raise RappelErreur("Répétition possible : jour ou semaine.")
        if len(self.liste) >= MAX:
            raise RappelErreur("Trop de rappels : annules-en d'abord.")
        r = {"id": secrets.token_hex(4), "texte": texte.strip()[:300], "quand": t}
        if repeter:
            r["repeter"] = repeter
        self.liste.append(r)
        self._garder()
        return self.vue(r)

    def vue(self, r):
        v = {"texte": r["texte"],
             "quand": dt.datetime.fromtimestamp(r["quand"], self.fuseau).strftime("%Y-%m-%d %H:%M")}
        if r.get("repeter"):
            v["repeter"] = r["repeter"]
        return v

    def annuler(self, texte):
        t = texte.strip().lower()
        ote = [r for r in self.liste if t and (t in r["texte"].lower() or t == "tout")]
        if ote:
            self.liste = [r for r in self.liste if r not in ote]
            self._garder()
        return [self.vue(r) for r in ote]

    def retirer(self, ident):
        self.liste = [r for r in self.liste if r["id"] != ident]
        self._garder()

    def _suivant(self, r):
        """Prochaine échéance d'un rappel répété, à la même heure locale."""
        t = dt.datetime.fromtimestamp(r["quand"], self.fuseau)
        while t.timestamp() <= self.horloge():
            t += dt.timedelta(days=REPETITIONS[r["repeter"]])
        return t.timestamp()

    async def sonner(self):
        """Annonce les rappels arrivés à l'heure."""
        maintenant = self.horloge()
        dus = [r for r in self.liste if r["quand"] <= maintenant]
        if not dus:
            return
        gardes = [r for r in self.liste if r not in dus]
        for r in dus:
            if r.get("repeter") in REPETITIONS:
                gardes.append({**r, "quand": self._suivant(r)})
        self.liste = gardes
        self._garder()
        for r in dus:
            retard = maintenant - r["quand"] > 120
            await self.annonces.publier("Rappel" + (" (en retard)" if retard else ""), r["texte"])

    async def tourner(self):
        while True:
            self.change.clear()
            try:
                await self.sonner()
            except Exception:
                log.exception("rappel")
            attente = 3600
            if self.liste:
                attente = min(attente, max(0.2, self.liste[0]["quand"] - self.horloge()))
            try:
                async with asyncio.timeout(attente):
                    await self.change.wait()
            except TimeoutError:
                pass
