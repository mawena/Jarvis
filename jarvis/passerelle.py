"""Passerelle avec CCS, dans les deux sens et en direct.

Une connexion reste ouverte : le pont y pousse chaque changement des sessions de cette machine
(`jarvis.watch`), Jarvis relit alors l'état et le donne à la page (`apres`) et au suivi (annonces).
Les autres machines n'ont pas d'événements : elles sont relues toutes les minutes. Avec un pont
d'avant CCS 2.29, tout est relu à intervalle court.
"""
import asyncio
import logging
import time

from . import ccs

log = logging.getLogger("jarvis.passerelle")
RESEAU_ACTIF, RESEAU_CALME = 60, 300      # relecture de toutes les machines
LOCAL_ACTIF, LOCAL_CALME = 4, 30          # page ouverte (étapes des sous-agents) ou non
SANS_EVENEMENTS = 10
PAGE = 40                                 # une page ouverte redemande la suite au moins toutes les 25 s


def cle(s):
    return s.get("chat_id") or s.get("session_id") or f"pid{s.get('pid')}"


def vue(s):
    """Une session, réduite à ce que montrent la page et le modèle."""
    p = s.get("progress") or {}
    return {"id": cle(s), "nom": s.get("name") or "?", "projet": s.get("project") or "",
            "machine": s["machine"] if s.get("distante") else "", "machine_nom": s.get("machine_name") or "",
            "etat": s.get("state"), "etat_dit": s.get("state_label") or "",
            "pilotable": s.get("kind") == "chat", "attend": s.get("pending") or [],
            "avancement": p.get("overall"), "tache": p.get("label") or "",
            "agents": [{"tool_id": a.get("tool_id"), "nom": a.get("description") or a.get("type") or "Sous-agent",
                        "etapes": a.get("steps") or 0, "derniere": a.get("last") or ""}
                       for a in s.get("subagents") or [] if a.get("state") == "running"]}


class Passerelle:
    def __init__(self, suivi=None, ouvrir=None, horloge=time.monotonic):
        self.suivi, self.horloge = suivi, horloge
        self.ouvrir = ouvrir or (lambda evenement, fin: ccs.Lien(evenement, fin).ouvrir())
        self.lien = None
        self.direct = False                # le pont pousse ses événements
        self.locales, self.distantes = [], []
        self.reseau = {}                   # machines, travaux, erreurs (dernière vue complète)
        self.sessions = []                 # vues
        self.version = 0
        self.panne = "Connexion à CCS…"
        self.reveil = asyncio.Event()
        self.neuf = asyncio.Condition()
        self.demandee = -PAGE

    # ---- lecture ----

    @property
    def page_ouverte(self):
        return self.horloge() - self.demandee < PAGE

    def etat(self):
        return {"v": self.version, "direct": self.direct, "panne": self.panne, "sessions": self.sessions,
                "mode": self.suivi.mode if self.suivi else "",
                "erreurs": [f"{e.get('machine')} : {e.get('message')}" for e in self.reseau.get("errors") or []]}

    async def apres(self, v, attente=25):
        """État dès qu'il diffère de la version `v`, au plus tard après `attente` secondes."""
        self.demandee = self.horloge()
        self.reveil.set()
        try:
            async with asyncio.timeout(attente), self.neuf:
                await self.neuf.wait_for(lambda: self.version != v)
        except TimeoutError:
            pass
        self.demandee = self.horloge()
        return self.etat()

    async def _publier(self, panne=""):
        sessions = [vue(s) for s in self.locales + self.distantes]
        if (sessions, panne) == (self.sessions, self.panne):
            return
        self.sessions, self.panne = sessions, panne
        await self.signaler()

    async def signaler(self):
        self.version += 1
        async with self.neuf:
            self.neuf.notify_all()

    async def relire(self, tout=False):
        if self.lien is None:
            raise ccs.CcsErreur(self.panne or "Pont CCS injoignable.")
        if tout:
            r = await self.lien.appeler("jarvis.state")
            self.reseau = r
            self.locales = [s for s in r.get("sessions") or [] if s.get("local_machine")]
            self.distantes = [dict(s, distante=True) for s in r.get("sessions") or [] if not s.get("local_machine")]
        else:
            self.locales = (await self.lien.appeler("jarvis.local")).get("sessions") or []
        await self._publier()
        if self.suivi:
            await self.suivi.examiner(self.sessions)

    async def charges(self):
        """Charge envoyée par chaque PC du réseau : {nom: {cores, load, mem_used, mem_total}}."""
        if self.lien is None:
            raise ccs.CcsErreur(self.panne or "Pont CCS injoignable.")
        return (await self.lien.appeler("network.loads")).get("loads") or {}

    # ---- boucle ----

    def _evenement(self, nom, _donnees):
        if nom == "jarvis.event":
            self.reveil.set()

    async def _suivre(self):
        fini = asyncio.Event()

        def fin():
            fini.set()
            self.reveil.set()
        self.lien = await self.ouvrir(self._evenement, fin)
        try:
            try:
                await self.lien.appeler("jarvis.watch")
                self.direct = True
            except ccs.CcsErreur as e:
                if "inconnue" not in str(e):
                    raise
                self.direct = False
            complet = None
            while not fini.is_set():
                self.reveil.clear()
                occupe = self.page_ouverte or bool(self.suivi and self.suivi.travaux)
                maintenant = self.horloge()
                tout = complet is None or maintenant - complet >= (RESEAU_ACTIF if occupe else RESEAU_CALME)
                await self.relire(tout)
                if tout:
                    complet = maintenant
                periode = LOCAL_ACTIF if self.page_ouverte else LOCAL_CALME if self.direct else SANS_EVENEMENTS
                await asyncio.sleep(0.4)          # plusieurs événements d'affilée : une relecture
                try:
                    async with asyncio.timeout(periode):
                        await self.reveil.wait()
                except TimeoutError:
                    pass
        finally:
            lien, self.lien, self.direct = self.lien, None, False
            await lien.fermer()

    async def tourner(self):
        attente = 1
        while True:
            debut = self.horloge()
            try:
                await self._suivre()
                panne = "CCS redémarre…"
            except ccs.CcsErreur as e:
                panne = str(e)
            except Exception:
                log.exception("passerelle")
                panne = "Passerelle CCS en panne."
            await self._publier(panne)
            attente = 1 if self.horloge() - debut > 60 else min(attente * 2, 30)
            await asyncio.sleep(attente)
