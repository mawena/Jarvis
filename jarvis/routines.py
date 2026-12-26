"""Routines : une suite d'étapes, dites une fois et rejouées par leur nom.

Une routine n'est que du texte rendu au modèle : chaque étape passe par les outils ordinaires, avec
leurs confirmations à l'écran.
"""
from pathlib import Path

from . import fichier
from .erreurs import ActionErreur
from .noms import choisir, plat

MAX = 30
DEPART = {"mode travail": "Dis ce qui attend une réponse dans les sessions, puis les rendez-vous et rappels du jour, "
                          "affiche une carte « Ouvrir CCS » avec le lien https://ccs.mawena.cloud, puis mets la radio FIP."}


class Routines:
    def __init__(self, chemin):
        self.chemin = Path(chemin).expanduser()

    def lire(self):
        r = fichier.lire(self.chemin, {}) if self.chemin.exists() else DEPART
        return {k: v for k, v in r.items() if isinstance(v, str)}

    def ajouter(self, nom, etapes):
        nom, etapes = " ".join(nom.split())[:60], etapes.strip()[:1000]
        if not plat(nom) or not etapes:
            raise ActionErreur("Il faut un nom et des étapes.")
        r = {k: v for k, v in self.lire().items() if plat(k) != plat(nom)}
        if len(r) >= MAX:
            raise ActionErreur("Trop de routines : effaces-en une d'abord.")
        fichier.ecrire(self.chemin, {**r, nom: etapes})
        return nom

    def trouver(self, dit):
        r = self.lire()
        trouves = choisir(dit, list(r), lambda n: (n,))
        if len(trouves) != 1:
            raise ActionErreur("Routines : " + (", ".join(trouves or r) or "aucune pour l'instant") + ".")
        return trouves[0], r[trouves[0]]

    def effacer(self, nom):
        r = self.lire()
        if nom in r:
            del r[nom]
            fichier.ecrire(self.chemin, r)
