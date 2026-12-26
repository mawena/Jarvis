"""Outils de Jarvis sur les sessions Claude : répondre, interrompre, suivre les sous-agents."""
from .ccs import CcsErreur
from .erreurs import ActionErreur
from .noms import choisir
from .suivi import MODES, demande_dite

MAX_DEMANDE = 1200        # au-delà, une autorisation se lit et s'approuve dans CCS


def reponses(questions, dit):
    """« Oui | la deuxième option » → {question: libellé exact ou texte libre}."""
    parts = [x.strip() for x in dit.split("|")] if len(questions) > 1 else [dit.strip()]
    if len(parts) != len(questions) or not all(parts):
        raise ActionErreur(f"Il y a {len(questions)} questions : sépare les réponses par « | ». "
                           + " ".join(q["question"] for q in questions))
    sortie = {}
    for q, r in zip(questions, parts):
        exact = choisir(r, q.get("options") or [], lambda o: (o,))
        sortie[q["question"]] = exact[0] if len(exact) == 1 else r
    return sortie


class Sessions:
    async def _session_vue(self, dit="", ayant=lambda s: True):
        await self.passerelle.relire()
        candidates = [s for s in self.passerelle.sessions if ayant(s)]
        if dit:
            candidates = choisir(dit, candidates, lambda s: (s["nom"], s["projet"], s["id"]))
        if len(candidates) > 1:
            raise ActionErreur("Laquelle : " + ", ".join(s["nom"] for s in candidates) + " ?")
        if not candidates:
            raise ActionErreur("Aucune session ne correspond.")
        return candidates[0]

    @staticmethod
    def _exacte(s):
        return {"session": s["id"], **({"machine": s["machine"]} if s["machine"] else {})}

    async def _repondre_session(self, a):
        s = await self._session_vue(a.get("session", ""), lambda s: s["attend"])
        d, dit = s["attend"][0], a["reponse"].strip()
        cible = {**self._exacte(s), "request_id": d["request_id"]}
        if d.get("questions"):
            r = reponses(d["questions"], dit)
            await self.appeler("jarvis.answer", **cible, answers=r)
            return {"reponse": {"repondu": r, "session": s["nom"]}}
        mot = dit.lower()
        if mot.startswith("autoris"):
            if d.get("truncated") or len(d.get("detail") or "") > MAX_DEMANDE:
                raise ActionErreur("Demande trop longue pour être approuvée ici : ouvre la session dans CCS.")

            async def agir():
                await self.appeler("jarvis.answer", **cible, decision="allow")
                return {"message": f"Autorisé pour {s['nom']}."}
            return self._a_confirmer(f"Autoriser {d.get('label')} pour {s['nom']} ?\n\n{d.get('detail')}", agir)
        if mot.startswith("refus"):
            await self.appeler("jarvis.answer", **cible, decision="deny",
                               message=dit.partition(":")[2].strip() or "Refusé par l'utilisateur.")
            return {"reponse": {"refuse": True, "session": s["nom"]}}
        raise ActionErreur(f"{demande_dite([d])} Réponse attendue : autoriser, ou refuser : raison.")

    async def _reactiver_session(self, a):
        if "consigne" in a:                        # écrire à une session en veille la réveille
            r = await self._ecrire_session({**a, "message": a["consigne"]})
            return {**r, "reponse": {"reveillee": True, "au_travail": True, "session": r["reponse"]["session"]}}
        try:
            r = await self.appeler("jarvis.wake", **self._cible(a))
        except CcsErreur as e:
            if "Méthode inconnue" in str(e):
                raise ActionErreur("CCS est trop ancien sur cette machine pour un réveil sans consigne : demande à "
                                   "l'utilisateur quoi faire faire à la session, puis rappelle avec la consigne.") from None
            raise
        if r.get("awake"):
            return {"reponse": {"deja_reveillee": True, "session": r["name"], "etat": r.get("state_label", "")}}
        return {"reponse": {"reveillee": True, "session": r["name"], "note": "Elle attend une consigne."},
                "carte": {"titre": f"{r['name']} est réveillée", "texte": "Prête : dis-moi ce qu'elle doit faire."}}

    async def _interrompre_session(self, a):
        r = await self.appeler("jarvis.interrupt", **self._cible(a))
        return {"reponse": {"interrompue": r["name"], "note": "La session reste ouverte."}}

    async def _lire_sous_agent(self, a):
        r = await self.appeler("jarvis.agent", **self._cible(a), **({"index": a["rang"]} if "rang" in a else {}))
        g = r["subagent"]
        return {"reponse": {"session": r.get("name"), "sous_agent": g.get("description"), "etat": g.get("state"),
                            "etapes": g.get("steps"), "resume": g.get("summary"),
                            "journal": "\n".join(r.get("log") or [])[-4000:]}}

    async def _surveiller_sessions(self, a):
        mode = a["mode"].lower()
        if mode not in MODES:
            raise ActionErreur("Modes : " + ", ".join(MODES))
        self.suivi.regler(mode)
        await self.passerelle.signaler()
        return {"reponse": {"mode": mode}}
