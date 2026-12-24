"""Les actions que Gemini peut demander.

Une action destructrice n'est jamais exécutée sur la seule parole du modèle : elle reçoit un
identifiant, et seul le bouton à l'écran (`confirmer`) la lance.
"""
import secrets
import time
from pathlib import Path

from . import ccs, fichier
from .rappels import RappelErreur

DELAI_CONFIRMATION = 90


def _fn(nom, description, proprietes=None, requis=()):
    d = {"name": nom, "description": description}
    if proprietes:
        d["parameters"] = {"type": "OBJECT",
                           "properties": {k: {"type": "STRING", "description": v}
                                          for k, v in proprietes.items()},
                           "required": list(requis)}
    return d


CIBLE = {"session": "nom approché de la session ou du projet", "machine": "facultatif"}

DECLARATIONS = [
    _fn("etat_du_reseau", "État des machines, des sessions Claude Code en cours, de leurs "
        "sous-agents et des travaux distants. À appeler avant de répondre sur ce qui tourne."),
    _fn("lancer_claude", "Confie un travail à Claude Code (code, fichiers, serveur, recherche "
        "longue) dans un projet. Travail en arrière-plan, visible dans CCS ; sa fin est annoncée "
        "toute seule.",
        {"projet": "nom du projet", "consigne": "demande complète et autonome, en français",
         "machine": "facultatif"}, ("projet", "consigne")),
    _fn("lire_session", "Dernière réponse de Claude dans une session, pour la résumer à voix haute.",
        CIBLE, ("session",)),
    _fn("ecrire_session", "Envoie un message à une session Claude Code déjà ouverte (suite du "
        "travail, réponse à sa question). Seulement ce que l'utilisateur a demandé d'envoyer.",
        {**CIBLE, "message": "le message, en français"}, ("session", "message")),
    _fn("suivre_session", "Prévient quand une session en cours aura fini ou posera une question.",
        CIBLE, ("session",)),
    _fn("programmer_rappel", "Minuteur, réveil ou rappel : donne dans_minutes (durée) ou quand "
        "(date et heure).",
        {"texte": "ce qu'il faudra rappeler", "dans_minutes": "nombre de minutes",
         "quand": "date et heure ISO avec le décalage, ex. 2027-01-15T08:00:00+00:00",
         "repeter": "facultatif : jour ou semaine"}, ("texte",)),
    _fn("lister_rappels", "Les rappels et minuteurs à venir."),
    _fn("annuler_rappel", "Annule les rappels qui contiennent ce texte.",
        {"texte": "mot du rappel, ou tout"}, ("texte",)),
    _fn("arreter_session", "Arrête une session Claude Code. L'utilisateur confirme à l'écran.",
        CIBLE, ("session",)),
    _fn("arreter_sous_agent", "Arrête un sous-agent. L'utilisateur confirme à l'écran.",
        {**CIBLE, "rang": "premier, deuxième, dernier ou un nombre"}, ("session",)),
    _fn("memoriser", "Retient durablement un fait ou une préférence de l'utilisateur.",
        {"texte": "le fait, en une phrase"}, ("texte",)),
    _fn("oublier", "Efface les faits mémorisés qui contiennent ce texte.",
        {"texte": "mot ou morceau de phrase"}, ("texte",)),
    _fn("afficher", "Affiche une carte à l'écran : liste, adresse, commande, lien à ouvrir.",
        {"titre": "titre court", "texte": "contenu", "lien": "URL https facultative"},
        ("titre",)),
]
NOMS = {d["name"] for d in DECLARATIONS}


class Memoire:
    """Faits retenus, dans un fichier JSON lisible par son seul propriétaire."""

    def __init__(self, chemin):
        self.chemin = Path(chemin).expanduser()

    def lire(self):
        return [x for x in fichier.lire(self.chemin, []) if isinstance(x, str)]

    def _ecrire(self, faits):
        fichier.ecrire(self.chemin, faits)

    def ajouter(self, texte):
        faits = self.lire()
        texte = texte.strip()[:300]
        if texte and texte not in faits:
            self._ecrire((faits + [texte])[-100:])

    def oublier(self, texte):
        t = texte.strip().lower()
        faits = self.lire()
        gardes = [f for f in faits if not t or t not in f.lower()]
        if len(gardes) != len(faits):
            self._ecrire(gardes)
        return len(faits) - len(gardes)


def resume_etat(etat):
    """Version courte de `jarvis.state` : moins de jetons, réponse plus rapide."""
    cles = ("title", "project", "name", "machine_name", "state", "state_label", "waiting",
            "busy", "subagents")
    sessions = [{k: s[k] for k in cles if s.get(k) not in (None, "", [])}
                for s in etat.get("sessions") or []]
    return {"resume": etat.get("summary", ""), "sessions": sessions[:20],
            "travaux": (etat.get("jobs") or [])[:8], "erreurs": etat.get("errors") or []}


class Outils:
    def __init__(self, memoire, appeler=ccs.appeler, horloge=time.monotonic, rappels=None,
                 suivi=None):
        self.memoire, self.appeler, self.horloge = memoire, appeler, horloge
        self.rappels, self.suivi = rappels, suivi
        self.attente = {}  # identifiant → (échéance, méthode, paramètres)

    async def executer(self, nom, args):
        """Renvoie {"reponse": pour le modèle, "carte"?, "confirmation"?: pour l'écran}."""
        if nom not in NOMS:
            return {"reponse": {"erreur": f"Outil inconnu : {nom}"}}
        args = {k: str(v) for k, v in (args or {}).items() if v not in (None, "")}
        try:
            return await getattr(self, "_" + nom)(args)
        except KeyError as e:
            return {"reponse": {"erreur": f"Il manque « {e.args[0]} »."}}
        except (ccs.CcsErreur, RappelErreur) as e:
            return {"reponse": {"erreur": str(e)}}

    async def confirmer(self, ident, accepte):
        attente = self.attente.pop(ident, None)
        if attente is None or attente[0] < self.horloge():
            return {"message": "Confirmation expirée : redemande."}
        if not accepte:
            return {"message": "Annulé."}
        _, methode, params = attente
        try:
            r = await self.appeler(methode, **params, confirme=True)
        except ccs.CcsErreur as e:
            return {"message": str(e)}
        return {"message": r.get("message") or "C'est fait."}

    async def _etat_du_reseau(self, _a):
        return {"reponse": resume_etat(await self.appeler("jarvis.state"))}

    async def _lancer_claude(self, a):
        params = {"project": a["projet"], "message": a["consigne"]}
        if "machine" in a:
            params["machine"] = a["machine"]
        r = await self.appeler("jarvis.start_session", **params)
        ou = r.get("machine_name") or "le serveur"
        projet = r.get("project") or a["projet"]
        if self.suivi and r.get("chat_id"):
            self.suivi.suivre(r["chat_id"], projet, r.get("machine"))
        return {"reponse": {"lance": True, "projet": projet, "machine": ou},
                "carte": {"titre": f"Claude travaille sur {projet}", "texte": a["consigne"],
                          "lien": "https://ccs.mawena.cloud"}}

    @staticmethod
    def _cible(a):
        return {k: a[k] for k in ("session", "machine") if k == "session" or k in a}

    async def _lire_session(self, a):
        r = await self.appeler("jarvis.last", **self._cible(a))
        return {"reponse": {"session": r.get("name", ""), "etat": r.get("state_label", ""),
                            "derniere_reponse": r.get("text", "")[-6000:]}}

    async def _ecrire_session(self, a):
        r = await self.appeler("jarvis.message", text=a["message"], **self._cible(a))
        if self.suivi:
            self.suivi.suivre(r["chat_id"], r["name"], r.get("machine"))
        return {"reponse": {"envoye": True, "session": r["name"]},
                "carte": {"titre": f"Envoyé à {r['name']}", "texte": a["message"]}}

    async def _suivre_session(self, a):
        r = await self.appeler("jarvis.last", **self._cible(a))
        if not r.get("chat_id"):
            return {"reponse": {"erreur": "Session de terminal : je ne peux pas la suivre."}}
        self.suivi.suivre(r["chat_id"], r["name"], r.get("machine"))
        return {"reponse": {"suivie": r["name"]}}

    async def _programmer_rappel(self, a):
        r = self.rappels.ajouter(a["texte"], a.get("quand"), a.get("dans_minutes"), a.get("repeter"))
        return {"reponse": {"programme": r},
                "carte": {"titre": f"Rappel : {r['quand']}", "texte": r["texte"]}}

    async def _lister_rappels(self, _a):
        return {"reponse": {"rappels": [self.rappels.vue(r) for r in self.rappels.liste]}}

    async def _annuler_rappel(self, a):
        return {"reponse": {"annules": self.rappels.annuler(a["texte"])}}

    async def _destructeur(self, methode, params):
        r = await self.appeler(methode, **params)
        if not r.get("confirm_needed"):
            return {"reponse": {"message": r.get("message", "")}}
        cible = r.get("target") or {}
        exact = dict(params)
        # la cible exacte : ce qui est confirmé à l'écran est bien ce qui sera arrêté
        if cible.get("chat_id"):
            exact["session"] = cible["chat_id"]
        if cible.get("machine"):
            exact["machine"] = cible["machine"]
        if cible.get("tool_id"):
            exact["tool_id"] = cible["tool_id"]
            exact.pop("index", None)
        maintenant = self.horloge()
        self.attente = {k: v for k, v in self.attente.items() if v[0] >= maintenant}
        ident = secrets.token_urlsafe(12)
        self.attente[ident] = (maintenant + DELAI_CONFIRMATION, methode, exact)
        return {"reponse": {"en_attente": "Demande à l'utilisateur de toucher « Confirmer » à "
                            "l'écran. Rien n'est encore fait."},
                "confirmation": {"id": ident, "question": r.get("question") or "Confirmer ?"}}

    async def _arreter_session(self, a):
        params = self._cible(a)
        return await self._destructeur("jarvis.stop_session", params)

    async def _arreter_sous_agent(self, a):
        params = self._cible(a)
        if "rang" in a:
            params["index"] = a["rang"]
        return await self._destructeur("jarvis.stop_subagent", params)

    async def _memoriser(self, a):
        self.memoire.ajouter(a["texte"])
        return {"reponse": {"retenu": True}}

    async def _oublier(self, a):
        return {"reponse": {"effaces": self.memoire.oublier(a["texte"])}}

    async def _afficher(self, a):
        lien = a.get("lien", "")
        return {"reponse": {"affiche": True},
                "carte": {"titre": a["titre"], "texte": a.get("texte", ""),
                          "lien": lien if lien.startswith("https://") else ""}}
