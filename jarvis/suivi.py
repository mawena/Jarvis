"""Suit les travaux confiés à Claude et annonce leur fin, ou la question qu'il pose."""
import asyncio
import logging
import time

from . import ccs

log = logging.getLogger("jarvis.suivi")
PERIODE = 15
DEPART = 20            # une session tout juste ouverte peut paraître inactive
ABANDON = 12 * 3600
MANQUES = 4            # machine injoignable un instant : la session n'est pas finie pour autant


class Suivi:
    def __init__(self, annonces, appeler=ccs.appeler, horloge=time.monotonic):
        self.annonces, self.appeler, self.horloge = annonces, appeler, horloge
        self.travaux = {}          # chat_id → {"nom", "machine", "debut", "actif", "attend", "manques"}
        self.change = asyncio.Event()

    def suivre(self, chat_id, nom, machine=None):
        self.travaux[chat_id] = {"nom": nom, "machine": machine, "debut": self.horloge(),
                                 "actif": False, "attend": False, "manques": 0}
        self.change.set()

    async def _reponse(self, chat_id, travail):
        params = {"session": chat_id}
        if travail["machine"]:
            params["machine"] = travail["machine"]
        try:
            return (await self.appeler("jarvis.last", **params)).get("text", "")[-1500:]
        except ccs.CcsErreur:
            return ""

    async def verifier(self):
        try:
            data = await self.appeler("jarvis.sessions")
        except ccs.CcsErreur as e:
            log.warning("suivi : %s", e)
            return
        etats = {s.get("chat_id"): s.get("state") for s in data.get("sessions") or []}
        for chat_id, t in list(self.travaux.items()):
            etat = etats.get(chat_id)
            age = self.horloge() - t["debut"]
            if etat is None:
                t["manques"] += 1
                if t["manques"] >= MANQUES:
                    del self.travaux[chat_id]
                    await self.annonces.publier(f"Session fermée : {t['nom']}",
                                                "La session a été fermée ou sa machine est injoignable.")
                continue
            t["manques"] = 0
            if etat == "working":
                t["actif"], t["attend"] = True, False
            elif etat == "waiting":
                if not t["attend"]:
                    t["attend"] = True
                    await self.annonces.publier(f"Claude attend une réponse sur {t['nom']}",
                                                await self._reponse(chat_id, t))
            elif t["actif"] or age > DEPART:
                del self.travaux[chat_id]
                await self.annonces.publier(f"Claude a terminé sur {t['nom']}",
                                            await self._reponse(chat_id, t))
            if age > ABANDON:
                self.travaux.pop(chat_id, None)

    async def tourner(self):
        while True:
            self.change.clear()
            if not self.travaux:
                await self.change.wait()
            await asyncio.sleep(PERIODE)
            try:
                await self.verifier()
            except Exception:
                log.exception("suivi")
