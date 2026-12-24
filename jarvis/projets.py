"""Outils de Jarvis sur le code : état, mesures, GitHub, synchronisation, travaux confiés à Claude."""
import asyncio
import datetime as dt
import re

from . import depots
from .erreurs import ActionErreur
from .noms import choisir

FIN = (" Termine par un résumé de cinq phrases au plus, à écouter : l'essentiel d'abord, sans tableau "
       "ni bloc de code.")
LECTURE = " Ne modifie aucun fichier, ne commite rien."
TRAVAUX = {
    "revue": ("Fais une revue du code de ce projet : bugs réels, régressions des derniers commits et des "
              "changements en cours, points fragiles. Vérifie chaque problème dans le code avant de le citer, "
              "et classe-les du plus grave au moins grave." + LECTURE),
    "securite": ("Fais un audit de sécurité de ce projet : secrets dans le dépôt, injections, contrôles d'accès, "
                 "dépendances vulnérables. Vérifie chaque problème avant de le citer." + LECTURE),
    "tests": ("Lance les tests du projet et explique les échecs : cause probable et fichier concerné." + LECTURE),
    "corriger": "Corrige le problème décrit ci-dessous, ajoute le test qui manquait et lance les tests touchés.",
    "documentation": "Mets à jour le README, le CHANGELOG et la ROADMAP d'après l'état réel du projet.",
    "commit": ("Relis les changements en cours, lance les tests des modules touchés, puis commite et pousse selon "
               "les règles du projet. Ne commite ni secret ni fichier sans rapport ; pas de release."),
    "release": "Prépare et publie une nouvelle version selon les règles du projet, tests complets compris.",
}
# sans personne pour approuver, seulement ce qui se fait en lecture
PLANIFIABLES = ("revue", "securite")
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def consigne(action, precision=""):
    if action not in TRAVAUX:
        raise ActionErreur("Actions possibles : " + ", ".join(TRAVAUX))
    if action == "corriger" and not precision:
        raise ActionErreur("Que faut-il corriger ?")
    return TRAVAUX[action] + (f"\n\nPrécision de l'utilisateur : {precision}" if precision else "") + FIN


def creneau(heure, repeter, fuseau, local=None, maintenant=None):
    """« 07:30 » et jours à l'heure de l'utilisateur → heure et jours du serveur (0 = lundi)."""
    m = re.fullmatch(r"(\d{1,2})\s*(?:[h:]\s*(\d{2})?)?", (heure or "").strip().lower())
    if not m or int(m[1]) > 23 or int(m[2] or 0) > 59:
        raise ActionErreur("Heure attendue, par exemple 07:30.")
    d = (maintenant or dt.datetime.now(dt.timezone.utc)).astimezone(fuseau)
    d = d.replace(hour=int(m[1]), minute=int(m[2] or 0), second=0, microsecond=0)
    s = d.astimezone(local)
    decalage = (s.date() - d.date()).days
    mots = [x for x in re.split(r"[\s,;]+", (repeter or "").lower()) if x and x != "et"]
    if not mots or mots == ["non"]:
        jours = None
    elif any(x in ("jour", "jours", "quotidien") for x in mots):
        jours = "daily"
    else:
        rangs = [next((i for i, j in enumerate(JOURS) if x[:3] == j[:3]), None) for x in mots]
        if None in rangs:
            raise ActionErreur("Répétition : jour, ou des jours de la semaine.")
        jours = sorted({(r + decalage) % 7 for r in rangs})
    return f"{s:%H:%M}", jours


class Projets:
    async def _projet(self, dit):
        tous = await self.depots.projets()
        trouves = choisir(dit, tous, lambda p: (p["name"],))
        if len(trouves) != 1:
            if trouves:
                raise ActionErreur("Plusieurs projets : " + ", ".join(p["name"] for p in trouves))
            raise ActionErreur(f"Aucun dépôt ne ressemble à « {dit} » sur le serveur. Projets : "
                               + ", ".join(p["name"] for p in tous))
        return trouves[0]

    async def _etat_code(self, a):
        if a.get("projet"):
            p = await self._projet(a["projet"])
            (e, fichiers), derniers = await asyncio.gather(depots.etat(p["cwd"]), depots.commits(p["cwd"]))
            return {"reponse": {"projet": p["name"], **e, "fichiers": fichiers[:20], "derniers_commits": derniers}}
        tous, porte = await self.depots.projets(), asyncio.Semaphore(4)

        async def un(p):
            async with porte:
                try:
                    return {"projet": p["name"], **(await depots.etat(p["cwd"]))[0]}
                except ActionErreur as e:
                    return {"projet": p["name"], "erreur": str(e)}
        etats = await asyncio.gather(*(un(p) for p in tous))
        actifs = [{k: v for k, v in e.items() if v} for e in etats
                  if any(e.get(k) for k in ("modifies", "nouveaux", "conflits", "a_pousser", "a_recuperer", "erreur"))]
        return {"reponse": {"projets": len(tous), "a_jour": len(tous) - len(actifs), "a_regarder": actifs}}

    async def _analyser_code(self, a):
        p = await self._projet(a["projet"])
        m = await depots.mesures(p["cwd"])
        lignes = "\n".join(f"{k} : {v}" for k, v in m["lignes_par_langage"].items())
        return {"reponse": {"projet": p["name"], **m,
                            "note": "Mesures seulement ; pour une vraie revue, propose travail_code (revue)."},
                "carte": {"titre": f"Mesures de {p['name']}", "texte":
                          f"{lignes}\nTODO / FIXME : {m['todo_fixme']}\nFichiers de tests : {m['fichiers_de_tests']}\n"
                          + "\n".join(m["plus_gros_fichiers"])}}

    async def _etat_github(self, a):
        p = await self._projet(a["projet"])
        self._se_mefier()               # titres écrits par n'importe qui
        return {"reponse": await depots.github(p["cwd"])}

    async def _travail_code(self, a):
        return await self._lancer_claude({"projet": a["projet"],
                                          "consigne": consigne(a["action"].lower(), a.get("precision", "")),
                                          **({"machine": a["machine"]} if "machine" in a else {})},
                                         titre=f"Claude : {a['action']} de {{}}")

    async def _synchroniser_code(self, a):
        p, action = await self._projet(a["projet"]), a["action"].lower()
        if action not in ("pousser", "recuperer"):
            raise ActionErreur("Actions possibles : pousser, recuperer.")
        e, _ = await depots.etat(p["cwd"])
        n = e["a_pousser"] if action == "pousser" else e["a_recuperer"]
        if action == "pousser" and not n:
            return {"reponse": {"message": "Rien à pousser."}}
        question = (f"Pousser {n} commit(s) de {p['name']} ({e['branche']}) ?" if action == "pousser"
                    else f"Récupérer les nouveautés de {p['name']} ({e['branche']}) ?")

        async def agir():
            await self.appeler("git.push" if action == "pousser" else "git.pull", cwd=p["cwd"])
            return {"message": f"{p['name']} : " + ("poussé." if action == "pousser" else "à jour.")}
        return self._a_confirmer(question, agir)

    async def _planifier_code(self, a):
        p, action = await self._projet(a["projet"]), a["action"].lower()
        if action not in PLANIFIABLES:
            raise ActionErreur("Seules une revue ou une analyse de sécurité, en lecture seule, se planifient : "
                               "personne n'est là pour approuver le reste.")
        heure, jours = creneau(a["heure"], a.get("repeter"), self.fuseau)
        quand = f"à {a['heure']}" + (f", {a['repeter']}" if jours else ", une fois")

        async def agir():
            await self.appeler("tasks.add", cwd=p["cwd"], message=consigne(action), when=heure, repeat=jours,
                               rights="lecture")
            return {"message": f"Planifié : {action} de {p['name']} {quand}."}
        return self._a_confirmer(f"Planifier : {action} de {p['name']} {quand} (Claude, lecture seule) ?", agir)

    async def _travaux_planifies(self, a):
        taches = [t for t in (await self.appeler("tasks.list"))["tasks"] if t.get("state") in ("queued", "running")]
        vues = [{"id": t["id"], "projet": t["cwd"].rstrip("/").rpartition("/")[2], "consigne": t["message"][:120],
                 "prochaine": dt.datetime.fromtimestamp(t["not_before"], self.fuseau).strftime("%Y-%m-%d %H:%M")
                 if t.get("not_before") else t.get("when"), "repete": bool(t.get("repeat"))} for t in taches]
        if not a.get("annuler"):
            return {"reponse": {"travaux": vues}}
        t = next((v for v in vues if v["id"] == a["annuler"]), None)
        if t is None:
            raise ActionErreur("Identifiant inconnu : liste d'abord les travaux planifiés.")

        async def agir():
            await self.appeler("tasks.cancel", id=t["id"])
            return {"message": "Travail planifié annulé."}
        return self._a_confirmer(f"Annuler ce travail planifié sur {t['projet']} ?\n\n{t['consigne']}", agir)
