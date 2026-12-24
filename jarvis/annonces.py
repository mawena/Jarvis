"""Ce que Jarvis dit de lui-même : un rappel qui sonne, un travail de Claude terminé.

Les pages et les applis demandent la suite (`apres`) ; une seule d'entre elles prend la parole
(`prendre`), les autres se contentent d'afficher.
"""
import asyncio
import time
import uuid
from collections import deque

DUREE = 600          # une annonce plus vieille n'est plus dite


class Annonces:
    def __init__(self, diffuser=None, horloge=time.time):
        self.diffuser, self.horloge = diffuser, horloge
        self.liste = deque(maxlen=50)
        self.numero = 0
        self.serie = uuid.uuid4().hex[:8]      # change à chaque démarrage du serveur
        self.prises = set()
        self.neuf = asyncio.Condition()

    async def publier(self, titre, texte):
        self.numero += 1
        annonce = {"id": f"{self.serie}-{self.numero}", "n": self.numero, "titre": titre,
                   "texte": texte, "a": self.horloge()}
        self.liste.append(annonce)
        async with self.neuf:
            self.neuf.notify_all()
        if self.diffuser:
            await self.diffuser(annonce)
        return annonce

    def _suite(self, serie, n):
        if serie != self.serie:
            n = 0
        limite = self.horloge() - DUREE
        return [a for a in self.liste if a["n"] > n and a["a"] >= limite]

    async def apres(self, serie, n, attente=25):
        """Annonces suivantes, en attendant la première `attente` secondes au plus."""
        if serie:                      # premier appel (sans série) : seulement le point de départ
            try:
                async with asyncio.timeout(attente), self.neuf:
                    await self.neuf.wait_for(lambda: self._suite(serie, n))
            except TimeoutError:
                pass
        return {"serie": self.serie, "n": self.numero,
                "annonces": self._suite(serie, n) if serie else []}

    def prendre(self, ident):
        """Vrai pour le premier appareil qui le demande : lui seul parle."""
        if ident in self.prises or all(a["id"] != ident for a in self.liste):
            return False
        self.prises.add(ident)
        return True
