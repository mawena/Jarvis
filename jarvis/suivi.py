"""Annonce ce qui arrive aux sessions Claude : une question, une autorisation, un travail fini.

Une session confiée à Jarvis (ou qu'on lui demande de suivre) est toujours annoncée. Pour les
autres, selon le mode : `rien`, `attentes` (Claude attend une réponse) ou `tout` (et les tours longs
qui finissent).
"""
import time
from pathlib import Path

from . import ccs, fichier

MODES = ("rien", "attentes", "tout")
DEPART = 20            # une session tout juste ouverte peut paraître inactive
ABSENCE = 60           # machine injoignable un instant : la session n'est pas finie pour autant
ABANDON = 12 * 3600
NUIT = 36 * 3600       # fins de travaux gardées pour le brief du matin
LONG = 60              # en mode « tout », un tour plus court ne mérite pas une annonce


def demande_dite(demandes):
    """Ce que Claude attend, en une phrase à lire à voix haute."""
    if not demandes:
        return ""
    d = demandes[0]
    if d.get("questions"):
        return " ".join(q["question"] + (" Choix : " + ", ".join(q["options"]) + "." if q.get("options") else "")
                        for q in d["questions"])[:800]
    return f"Il demande l'autorisation : {d.get('label') or d.get('tool')}, {str(d.get('detail') or '')[:200]}"


class Suivi:
    def __init__(self, annonces, chemin=None, appeler=ccs.appeler, horloge=time.monotonic, heure=time.time):
        self.annonces, self.appeler, self.horloge, self.heure = annonces, appeler, horloge, heure
        self.chemin = Path(chemin).expanduser() if chemin else None
        garde = fichier.lire(self.chemin, {}) if self.chemin else {}
        mode, terminees = garde.get("mode"), garde.get("terminees")
        self.terminees = [x for x in terminees if isinstance(x, dict) and isinstance(x.get("a"), (int, float))
                          and isinstance(x.get("nom"), str)] if isinstance(terminees, list) else []
        self.mode = mode if mode in MODES else "attentes"
        self.travaux = {}          # identifiant → {"nom", "machine", "debut", "actif", "vu"}
        self.vues = {}             # identifiant → {"etat", "depuis"}

    def regler(self, mode):
        self.mode = mode
        self._garder()

    def _garder(self):
        if self.chemin:
            fichier.ecrire(self.chemin, {"mode": self.mode, "terminees": self.terminees})

    def _finie(self, nom):
        t = self.heure()
        self.terminees = [x for x in self.terminees if x["nom"] != nom and x["a"] > t - NUIT][-50:]
        self.terminees.append({"nom": nom, "a": t})
        self._garder()

    def finies(self, depuis):
        """Noms des sessions dont un travail long a fini après `depuis` et qui n'ont pas repris."""
        actives = {v["nom"] for v in self.vues.values() if v["etat"] == "working"}
        return [x["nom"] for x in self.terminees if x["a"] >= depuis and x["nom"] not in actives]

    def suivre(self, chat_id, nom, machine=None):
        t = self.horloge()
        self.travaux[chat_id] = {"nom": nom, "machine": machine, "debut": t, "actif": False, "vu": t}

    async def _reponse(self, s):
        params = {"session": s["id"], **({"machine": s["machine"]} if s["machine"] else {})}
        try:
            return (await self.appeler("jarvis.last", **params)).get("text", "")[-1500:]
        except ccs.CcsErreur:
            return ""

    async def examiner(self, sessions):
        t = self.horloge()
        a_dire = []
        for s in sessions:
            # des sous-agents tournent encore : Claude reprendra la main, ce n'est pas fini
            etat = "working" if s["etat"] == "idle" and s["agents"] else s["etat"]
            avant = self.vues.get(s["id"])
            travail = self.travaux.get(s["id"])
            if avant is None or avant["etat"] != etat:
                self.vues[s["id"]] = {"etat": etat, "depuis": t, "nom": s["nom"]}
                if avant and etat == "idle" and avant["etat"] == "working" and t - avant["depuis"] >= LONG:
                    self._finie(s["nom"])
            if travail:
                travail["vu"] = t
            if etat == "waiting":
                nouveau = avant["etat"] != "waiting" if avant else travail is not None
                if nouveau and (travail or self.mode != "rien"):
                    a_dire.append((f"Claude attend une réponse sur {s['nom']}", s))
            elif etat == "working":
                if travail:
                    travail["actif"] = True
            elif travail:
                if travail["actif"] or t - travail["debut"] > DEPART:
                    del self.travaux[s["id"]]
                    a_dire.append((f"Claude a terminé sur {s['nom']}", s))
            elif self.mode == "tout" and avant and avant["etat"] == "working" and t - avant["depuis"] >= LONG:
                a_dire.append((f"Claude a terminé sur {s['nom']}", s))
        presentes = {s["id"] for s in sessions}
        self.vues = {k: v for k, v in self.vues.items() if k in presentes}
        for ident, w in list(self.travaux.items()):
            if ident not in presentes and t - w["vu"] > ABSENCE:
                del self.travaux[ident]
                await self.annonces.publier(f"Session fermée : {w['nom']}",
                                            "La session a été fermée ou sa machine est injoignable.")
            elif t - w["debut"] > ABANDON:
                del self.travaux[ident]
        for titre, s in a_dire:
            texte = demande_dite(s["attend"]) if titre.startswith("Claude attend") else ""
            await self.annonces.publier(titre, texte or await self._reponse(s))
