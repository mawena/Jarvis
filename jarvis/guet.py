"""Annonce qu'un PC du réseau maillé vient de tomber ou de revenir.

Un PC n'est dit absent qu'après un moment (une coupure de Wi-Fi n'est pas une panne), et jamais la nuit :
au matin, seul ce qui est encore vrai est annoncé. Les téléphones, qui s'endorment sans cesse, et les
machines muettes (`machines_muettes` des réglages) sont ignorés.
"""
import asyncio
import datetime as dt
import logging
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from . import fichier

log = logging.getLogger("jarvis.guet")
PERIODE = 15
ABSENT, REVENU = 90, 20          # secondes avant d'y croire
JOUR = (7, 22)                   # heures où Jarvis peut parler
PC = ("Linux", "Windows", "Mac")


def _duree(s):
    for taille, un, des in ((86400, "un jour", "jours"), (3600, "une heure", "heures"), (60, "une minute", "minutes")):
        if s >= taille:
            n = int(s // taille)
            return un if n == 1 else f"{n} {des}"
    return "quelques secondes"


def phrase(noms, en_ligne, secondes):
    """(titre, texte) d'une annonce."""
    if len(noms) > 1:
        return (f"{len(noms)} PC sont de retour" if en_ligne else f"{len(noms)} PC ne répondent plus", ", ".join(noms))
    return ((f"{noms[0]} est de retour", f"Il était absent depuis {_duree(secondes)}.") if en_ligne else
            (f"{noms[0]} ne répond plus", f"PC hors ligne depuis {_duree(secondes)}."))


class Guet:
    def __init__(self, machines, annonces, chemin=None, muettes=(), fuseau="Africa/Lome", heure=time.time):
        self.machines, self.annonces, self.heure = machines, annonces, heure
        self.muettes, self.fuseau = set(muettes), ZoneInfo(fuseau)
        self.chemin = Path(chemin).expanduser() if chemin else None
        self.actif = not self.chemin or fichier.lire(self.chemin, {}).get("actif") is not False
        self.connus = {}         # nom → {"dit", "vu", "depuis", "parti"} : dernier état annoncé, dernier état lu

    def regler(self, actif):
        self.actif = bool(actif)
        if self.chemin:
            fichier.ecrire(self.chemin, {"actif": self.actif})

    async def examiner(self, machines):
        t = self.heure()
        jour = JOUR[0] <= dt.datetime.fromtimestamp(t, self.fuseau).hour < JOUR[1]
        pcs = [m for m in machines if m["type"] in PC and not m["ici"] and m["nom"] not in self.muettes]
        self.connus = {m["nom"]: self.connus.get(m["nom"]) or
                       {"dit": m["en_ligne"], "vu": m["en_ligne"], "depuis": t, "parti": m["vu"] or t} for m in pcs}
        a_dire = {True: [], False: []}
        for m in pcs:
            c = self.connus[m["nom"]]
            if c["vu"] != m["en_ligne"]:
                c.update(vu=m["en_ligne"], depuis=t)
                if not m["en_ligne"] and c["dit"]:
                    c["parti"] = t
            if c["vu"] == c["dit"] or t - c["depuis"] < (REVENU if c["vu"] else ABSENT):
                continue
            if self.actif and not jour:
                continue                                   # on verra au matin
            c["dit"] = c["vu"]
            if self.actif:
                a_dire[c["vu"]].append((m["nom"], (c["depuis"] if c["vu"] else t) - c["parti"]))
        for en_ligne, liste in a_dire.items():
            if liste:
                await self.annonces.publier(*phrase([n for n, _ in liste], en_ligne, liste[0][1]))

    async def tourner(self):
        while True:
            try:
                machines = await self.machines.relire()
                if not self.machines.panne:                # réseau illisible : on ne sait rien
                    await self.examiner(machines)
            except Exception:
                log.exception("guet des machines")
            await asyncio.sleep(PERIODE)
