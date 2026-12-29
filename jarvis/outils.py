"""Les actions que Gemini peut demander.

Une action destructrice n'est jamais exécutée sur la seule parole du modèle : elle reçoit un
identifiant, et seul le bouton à l'écran (`confirmer`) la lance. Même règle, pour toute action qui
peut lancer du code ou marquer la mémoire, après la lecture d'un courriel ou d'un agenda : leur
texte est écrit par n'importe qui et pourrait souffler un ordre au modèle.
"""
import asyncio
import datetime as dt
import secrets
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from . import ccs, courriel, depots, fichier, media, pratique, recherche
from .agenda import MAX as MAX_EVENEMENTS
from .agenda import Agenda
from .brief import Brief, BriefErreur, tous
from .bilan import Bilan
from .comptes import CompteErreur
from .courriel import CourrielErreur
from .declarer import outil
from .erreurs import ActionErreur, AgendaErreur
from .machines import resume as resume_machines
from .noms import plat
from .passerelle import vue
from .pratique import Pratique
from . import quotidien
from .quotidien import Quotidien
from .projets import TRAVAUX, Projets, creneau
from .rappels import RappelErreur
from .rendezvous import DECLARATIONS as RENDEZ_VOUS
from .rendezvous import RendezVous
from .sessions import Sessions
from .suivi import demande_dite
from .voix import VOIX, Voix

DELAI_CONFIRMATION = 90
MAX_QUESTION = 400       # lisible en entier dans une notification : rien ne se cache à la fin
MEFIANCE = 2 * 3600      # une conversation peut être reprise une heure après sa fin


CIBLE = {"session": "nom approché de la session ou du projet", "machine": "facultatif"}

DECLARATIONS = [
    outil("etat_du_reseau", "État à la seconde des machines du réseau maillé (en ligne ou non, "
        "liaison, charge, dernière présence), des sessions Claude Code en cours, de leurs sous-agents et "
        "des travaux distants. À rappeler à chaque question : l'état change."),
    outil("annoncer_machines", "Annoncer ou non quand un PC du réseau tombe ou revient.",
        {"actif": "oui ou non"}, ("actif",)),
    outil("lancer_claude", "Confie un travail à Claude Code (code, fichiers, serveur, recherche "
        "longue) dans un projet. Travail en arrière-plan, visible dans CCS ; sa fin est annoncée "
        "toute seule.",
        {"projet": "nom du projet", "consigne": "demande complète et autonome, en français",
         "machine": "facultatif"}, ("projet", "consigne")),
    outil("lire_session", "Dernière réponse de Claude dans une session, pour la résumer à voix haute.",
        CIBLE, ("session",)),
    outil("reactiver_session", "Réveille une session Claude Code en veille ou arrêtée ; elle garde toute sa conversation. "
        "Avec une consigne, elle se remet aussitôt au travail.",
        {**CIBLE, "consigne": "facultatif : ce que l'utilisateur veut qu'elle fasse ; « Continue » s'il dit de "
         "reprendre ou continuer le travail"}, ("session",)),
    outil("ecrire_session", "Envoie un message à une session Claude Code ouverte, même en veille : il la réveille (suite du "
        "travail, réponse à sa question). Seulement ce que l'utilisateur a demandé d'envoyer.",
        {**CIBLE, "message": "le message, en français"}, ("session", "message")),
    outil("suivre_session", "Prévient quand une session en cours aura fini ou posera une question.",
        CIBLE, ("session",)),
    outil("programmer_rappel", "Minuteur, réveil ou rappel : donne dans_minutes (durée) ou quand "
        "(date et heure).",
        {"texte": "ce qu'il faudra rappeler", "dans_minutes": "nombre de minutes",
         "quand": "date et heure ISO avec le décalage, ex. 2027-01-15T08:00:00+00:00",
         "repeter": "facultatif : jour ou semaine"}, ("texte",)),
    outil("lister_rappels", "Les rappels et minuteurs à venir."),
    outil("annuler_rappel", "Annule les rappels qui contiennent ce texte.",
        {"texte": "mot du rappel, ou tout"}, ("texte",)),
    outil("lister_courriels", "Derniers courriels reçus : expéditeur, sujet, date. Ne marque rien "
        "comme lu.",
        {"non_lus": "oui pour les seuls non lus", "recherche": "facultatif : un mot, un nom",
         "jours": "facultatif : ancienneté maximale, 30 par défaut",
         "boite": "facultatif : morceau de l'adresse de la boîte"}),
    outil("lire_courriel", "Texte d'un courriel, pour le résumer à voix haute.",
        {"id": "identifiant donné par lister_courriels"}, ("id",)),
    outil("trier_messages", "Trie tout ce qui n'est pas lu, courriels et messages du téléphone (WhatsApp, Telegram…) : "
        "combien au total, et seulement ceux qui méritent l'attention."),
    outil("lire_messages", "Messages reçus sur le téléphone (WhatsApp, Telegram…) depuis deux jours, lus compris.",
        {"de": "facultatif : personne ou groupe", "appli": "facultatif : WhatsApp, Telegram…"}),
    outil("changer_voix", "Change la voix de Jarvis, dès la prochaine conversation.",
        {"voix": "un nom (" + ", ".join(VOIX) + ") ou une description : femme, homme, grave, douce…"}, ("voix",)),
    outil("lire_agenda", "Rendez-vous de l'agenda entre deux dates incluses (aujourd'hui par défaut).",
        {"du": "AAAA-MM-JJ", "au": "AAAA-MM-JJ, 31 jours au plus après du"}),
    outil("brief", "Brief du matin : rendez-vous et rappels du jour, courriels à lire, sessions Claude finies "
        "dans la nuit ou qui attendent une réponse."),
    outil("regler_brief", "Heure de l'annonce du brief chaque matin, ou l'arrêter.",
        {"heure": "HH:MM", "actif": "oui ou non"}),
    outil("bilan", "Bilan du soir : ce que Claude a fini aujourd'hui, ce qui attend une réponse, ce qui vient demain."),
    outil("regler_bilan", "Heure de l'annonce du bilan chaque soir, ou l'arrêter.",
        {"heure": "HH:MM", "actif": "oui ou non"}),
    outil("arreter_session", "Arrête une session Claude Code. L'utilisateur confirme à l'écran.",
        CIBLE, ("session",)),
    outil("arreter_sous_agent", "Arrête un sous-agent. L'utilisateur confirme à l'écran.",
        {**CIBLE, "rang": "premier, deuxième, dernier ou un nombre"}, ("session",)),
    outil("repondre_session", "Répond à ce que Claude attend dans une session : à sa question (un choix ou "
        "un texte), ou à une demande d'autorisation (« autoriser » ou « refuser : raison »). Une "
        "autorisation se confirme à l'écran.",
        {"session": "facultatif si une seule attend", "reponse": "autoriser, refuser : raison, ou la "
         "réponse ; plusieurs questions : réponses séparées par |"}, ("reponse",)),
    outil("interrompre_session", "Interrompt le travail en cours d'une session, qui reste ouverte.",
        CIBLE, ("session",)),
    outil("lire_sous_agent", "Ce que fait un sous-agent d'une session : ses dernières étapes.",
        {**CIBLE, "rang": "premier, deuxième, dernier ou un nombre"}, ("session",)),
    outil("surveiller_sessions", "Ce que Jarvis annonce de lui-même sur toutes les sessions.",
        {"mode": "rien, attentes (questions et autorisations) ou tout (et la fin des travaux)"}, ("mode",)),
    outil("etat_code", "Dépôts git du serveur : branche, fichiers modifiés, commits à pousser. Sans projet : "
        "tous ceux qui ont quelque chose en cours.", {"projet": "facultatif : nom du projet"}),
    outil("analyser_code", "Mesures d'un projet, tout de suite : langages, taille, tests, TODO, gros fichiers, "
        "activité, fichiers sensibles.", {"projet": "nom du projet"}, ("projet",)),
    outil("etat_github", "Demandes de fusion, vérifications automatiques, tickets et dernière version sur GitHub.",
        {"projet": "nom du projet"}, ("projet",)),
    outil("travail_code", "Confie à Claude un travail courant sur un projet ; la fin est annoncée.",
        {"projet": "nom du projet", "action": ", ".join(TRAVAUX),
         "precision": "facultatif, obligatoire pour corriger : ce que l'utilisateur a précisé",
         "machine": "facultatif"}, ("projet", "action")),
    outil("synchroniser_code", "Pousse les commits d'un projet, ou récupère les nouveautés. À confirmer à l'écran.",
        {"projet": "nom du projet", "action": "pousser ou recuperer"}, ("projet", "action")),
    outil("planifier_code", "Fait faire par Claude une revue ou un audit de sécurité, en lecture seule, à une "
        "heure donnée, une fois ou régulièrement. À confirmer à l'écran.",
        {"projet": "nom du projet", "action": "revue ou securite", "heure": "HH:MM",
         "repeter": "facultatif : jour, ou des jours (lundi, jeudi)"}, ("projet", "action", "heure")),
    outil("travaux_planifies", "Liste les travaux de Claude planifiés, ou en annule un.",
        {"annuler": "facultatif : identifiant du travail à annuler"}),
    outil("controler_media", "Pilote ce qui joue sur le téléphone ou l'ordinateur : musique, vidéo, radio.",
        {"commande": "etat, lecture, pause, arreter, suivant, precedent, volume ou avancer",
         "valeur": "volume : 0 à 100, +10 ou -10 ; avancer : secondes, -30 pour reculer",
         "appareil": "seulement s'il est nommé", "lecteur": "seulement s'il est nommé : Spotify, YouTube…"},
        ("commande",)),
    outil("jouer", "Lance une radio en direct, ou cherche une musique ou une vidéo.",
        {"quoi": "nom de la radio, style, titre ou artiste", "genre": "radio, musique ou video"},
        ("quoi", "genre")),
    outil("chercher_internet", "Cherche sur internet : actualité, météo, sport, prix, horaires, tout fait récent. "
        "Dis « je cherche » avant de l'appeler : la réponse prend quelques secondes.",
        {"question": "question complète, avec le lieu et la date si utile"}, ("question",)),
    outil("mettre_en_veille", "Cesse d'écouter jusqu'au prochain « Hey Jarvis ». Quand l'utilisateur dit merci, au revoir ou "
          "te demande d'arrêter d'écouter, sans autre demande dans la phrase."),
    outil("chercher_echanges", "Retrouve ce qui a été dit dans vos conversations des 30 derniers jours.",
        {"texte": "mots à chercher"}, ("texte",)),
    outil("memoriser", "Retient durablement un fait ou une préférence de l'utilisateur.",
        {"texte": "le fait, en une phrase"}, ("texte",)),
    outil("oublier", "Efface les faits mémorisés qui contiennent ce texte.",
        {"texte": "mot ou morceau de phrase"}, ("texte",)),
    outil("afficher", "Affiche une carte à l'écran : liste, adresse, commande, lien à ouvrir.",
        {"titre": "titre court", "texte": "contenu", "lien": "URL https facultative"},
        ("titre",)),
    *pratique.DECLARATIONS,
    *quotidien.DECLARATIONS,
    *RENDEZ_VOUS,
]
NOMS = {d["name"] for d in DECLARATIONS}
# à confirmer à l'écran après une lecture extérieure ; la question montre le texte entier
SENSIBLES = {
    "lancer_claude": lambda a: f"Lancer Claude sur {a['projet']} ?\n\n{a['consigne']}",
    "ecrire_session": lambda a: f"Envoyer à {a['session']} ?\n\n{a['message']}",
    "reactiver_session": lambda a: f"Réveiller {a['session']} ?\n\n{a.get('consigne', '')}".strip(),
    "travail_code": lambda a: f"Claude : {a['action']} de {a['projet']} ?\n\n{a.get('precision', '')}",
    "repondre_session": lambda a: f"Répondre à {a.get('session') or 'la session qui attend'} ?\n\n{a['reponse']}",
    "interrompre_session": lambda a: f"Interrompre {a['session']} ?",
    "memoriser": lambda a: f"Retenir ?\n\n{a['texte']}",
    **pratique.SENSIBLES,
    **quotidien.SENSIBLES,
}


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

    def retirer(self, fait):
        self._ecrire([f for f in self.lire() if f != fait])

    def oublier(self, texte):
        t = texte.strip().lower()
        faits = self.lire()
        gardes = [f for f in faits if not t or t not in f.lower()]
        if len(gardes) != len(faits):
            self._ecrire(gardes)
        return len(faits) - len(gardes)


def resume_etat(etat):
    """Version courte de `jarvis.state` : moins de jetons, réponse plus rapide."""
    sessions = []
    for s in etat.get("sessions") or []:
        v = s if "etat_dit" in s else vue(s)
        sessions.append({k: x for k, x in {
            "nom": v["nom"], "projet": v["projet"], "machine": v["machine_nom"], "etat": v["etat_dit"],
            "avancement": v["avancement"], "tache": v["tache"], "attend": demande_dite(v["attend"]),
            "sous_agents": [{"nom": g["nom"], "derniere_etape": g["derniere"]} for g in v["agents"][:8]],
        }.items() if x not in (None, "", [])})
    return {"resume": etat.get("summary", ""), "sessions": sessions[:20],
            "travaux": (etat.get("jobs") or [])[:8], "erreurs": etat.get("errors") or []}


class Outils(Projets, Sessions, Pratique, Quotidien, RendezVous, media.Medias):
    trouver_radio = staticmethod(media.trouver_radio)
    creneau = staticmethod(creneau)

    def __init__(self, memoire, appeler=ccs.appeler, horloge=time.monotonic, rappels=None,
                 suivi=None, comptes=None, agenda=None, fuseau="Africa/Lome",
                 passerelle=None, brief=None, machines=None, guet=None, bilan=None, veille=None,
                 routines=None, annonces=None, messages=None, voix=None, cle="~/.config/gemini/cle", chercher=recherche.chercher):
        self.memoire, self.appeler, self.horloge = memoire, appeler, horloge
        self.rappels, self.suivi = rappels, suivi
        self.comptes, self.agenda = comptes, agenda or Agenda()
        self.brief = brief or Brief(comptes=comptes, agenda=self.agenda, suivi=suivi, fuseau=fuseau,
                                    passerelle=passerelle, rappels=rappels, appeler=appeler, messages=messages)
        self.bilan = bilan or Bilan(comptes=comptes, agenda=self.agenda, suivi=suivi, fuseau=fuseau,
                                    passerelle=passerelle, rappels=rappels, appeler=appeler)
        self.machines, self.guet, self.veille = machines, guet, veille
        self.routines, self.annonces = routines, annonces
        self.messages, self.voix = self.brief.messages, voix or Voix()
        self.cle, self.chercher = cle, chercher
        self.passerelle, self.depots = passerelle, depots.Cache(appeler)
        self.fuseau = ZoneInfo(fuseau)
        self.attente = {}  # identifiant → (échéance, action à lancer)
        self.mefiant_jusqua = None
        self.discret = False          # messages du téléphone lus : la réponse n'est pas écrite sur le disque
        self.echanges, self.nom = None, "Lui"

    def _mefiant(self):
        """Vrai si un texte venu de l'extérieur est encore dans la conversation."""
        return self.mefiant_jusqua is not None and self.horloge() < self.mefiant_jusqua

    def _se_mefier(self):
        self.mefiant_jusqua = self.horloge() + MEFIANCE

    async def executer(self, nom, args):
        """Renvoie {"reponse": pour le modèle, "carte"?, "confirmation"?: pour l'écran}."""
        if nom not in NOMS:
            return {"reponse": {"erreur": f"Outil inconnu : {nom}"}}
        args = {k: str(v) for k, v in (args or {}).items() if v not in (None, "")}
        if self._mefiant():
            self._se_mefier()              # la conversation continue
        try:
            if nom in SENSIBLES and self._mefiant():
                args = {k: " ".join(v.split()) for k, v in args.items()}
                question = SENSIBLES[nom](args)
                if len(question) > MAX_QUESTION:
                    return {"reponse": {"erreur": "Trop long à confirmer à l'écran : reformule en "
                                        "moins de 300 caractères."}}
                return self._a_confirmer(question, lambda: self._apres_accord(nom, args))
            return await getattr(self, "_" + nom)(args)
        except KeyError as e:
            return {"reponse": {"erreur": f"Il manque « {e.args[0]} »."}}
        except (ccs.CcsErreur, ActionErreur, RappelErreur, CompteErreur, CourrielErreur, AgendaErreur,
                BriefErreur) as e:
            return {"reponse": {"erreur": str(e)}}

    async def confirmer(self, ident, accepte):
        attente = self.attente.pop(ident, None)
        if attente is None or attente[0] < self.horloge():
            return {"message": "Confirmation expirée : redemande."}
        if not accepte:
            return {"message": "Annulé."}
        try:
            r = await attente[1]()
        except (ccs.CcsErreur, ActionErreur, AgendaErreur) as e:
            return {"message": str(e)}
        if r.get("confirmation"):
            return {"message": "Encore une confirmation :", "confirmation": r["confirmation"]}
        return {"message": r.get("message") or "C'est fait."}

    async def _apres_accord(self, nom, args):
        r = await getattr(self, "_" + nom)(args)
        if r.get("confirmation"):         # une autorisation : la demande exacte reste à montrer
            return r
        return {"message": r["reponse"].get("erreur") or r.get("carte", {}).get("titre")}

    def _a_confirmer(self, question, action):
        maintenant = self.horloge()
        self.attente = {k: v for k, v in self.attente.items() if v[0] >= maintenant}
        ident = secrets.token_urlsafe(12)
        self.attente[ident] = (maintenant + DELAI_CONFIRMATION, action)
        return {"reponse": {"en_attente": "Demande à l'utilisateur de toucher « Confirmer » à "
                            "l'écran. Rien n'est encore fait."},
                "confirmation": {"id": ident, "question": question}}

    async def _etat_du_reseau(self, _a):
        machines = await self.machines.relire() if self.machines else []
        p = self.passerelle
        try:
            if p is not None and p.lien is not None and p.reseau:  # déjà en mémoire : réponse immédiate
                await p.relire()
                r = resume_etat({**p.reseau, "summary": "", "sessions": p.sessions})
            else:
                r = resume_etat(await self.appeler("jarvis.state"))
        except ccs.CcsErreur as e:
            if not machines:
                raise
            r = {"erreurs": [str(e)]}              # CCS en panne : les machines restent connues
        if self.machines:
            r = {"machines": resume_machines(machines), **r}
            if self.machines.panne:
                r["erreurs"] = [*r["erreurs"], self.machines.panne]
        return {"reponse": r}

    async def _annoncer_machines(self, a):
        self.guet.regler(a["actif"].lower() in ("oui", "true", "1"))
        return {"reponse": {"annonces_des_machines": "oui" if self.guet.actif else "non"}}

    async def _lancer_claude(self, a, titre="Claude travaille sur {}"):
        params = {"project": a["projet"], "message": a["consigne"]}
        if "machine" in a:
            params["machine"] = a["machine"]
        r = await self.appeler("jarvis.start_session", **params)
        ou = r.get("machine_name") or "le serveur"
        projet = r.get("project") or a["projet"]
        if self.suivi and r.get("chat_id"):
            self.suivi.suivre(r["chat_id"], projet, r.get("machine"))
        return {"reponse": {"lance": True, "projet": projet, "machine": ou},
                "carte": {"titre": titre.format(projet), "texte": a["consigne"],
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
        return self._a_confirmer(r.get("question") or "Confirmer ?",
                                 lambda: self.appeler(methode, **exact, confirme=True))

    def _relies(self, genre, manque):
        trouves = self.comptes.de_type(genre) if self.comptes else []
        if not trouves:
            raise CompteErreur(f"{manque} : à ajouter sur jarvis.mawena.cloud, bouton Comptes.")
        return trouves

    _tous = staticmethod(tous)

    async def _lister_courriels(self, a):
        boites = self._relies("courriel", "Aucune boîte reliée")
        if "boite" in a:
            choix = [c for c in boites if a["boite"].lower() in c["nom"]]
            if not choix:
                raise CompteErreur("Boîtes reliées : " + ", ".join(c["nom"] for c in boites))
            boites = choix
        try:
            jours = min(max(int(a.get("jours", 30)), 1), 3650)
        except ValueError:
            raise CompteErreur("Nombre de jours illisible.") from None
        non_lus = a.get("non_lus", "").lower() in ("oui", "true", "1")
        self._se_mefier()

        async def une(c):
            r = await asyncio.to_thread(courriel.lister, c, a.get("recherche", ""), non_lus, jours)
            return {"boite": c["nom"], **r}
        lues, erreurs = await self._tous(une(c) for c in boites)
        return {"reponse": {"boites": lues, "erreurs": erreurs}}

    async def _lire_courriel(self, a):
        ident, _, uid = a["id"].rpartition("-")
        compte = next((c for c in self._relies("courriel", "Aucune boîte reliée")
                       if c["id"] == ident), None)
        if compte is None or not (uid.isascii() and uid.isdigit()):
            raise CompteErreur("Identifiant inconnu : appelle d'abord lister_courriels.")
        self._se_mefier()
        return {"reponse": await asyncio.to_thread(courriel.lire, compte, uid)}

    async def _trier_messages(self, _a):
        if not (self.comptes and self.comptes.de_type("courriel")) and self.messages.vu is None:
            raise CompteErreur("Rien n'est relié : ajouter une boîte mail (bouton Comptes), ou activer « Lire mes messages » "
                               "dans l'appli CCS du téléphone Android, écran Jarvis.")
        self.discret = True
        self._se_mefier()
        tri, erreurs = await self.brief.trier()
        return {"reponse": {**tri, "messages": tri["messages"][:12], "erreurs": erreurs,
                            **({} if self.messages.vu else {"pas_relie": "messages du téléphone"})}}

    async def _lire_messages(self, a):
        if self.messages.vu is None:
            raise CompteErreur("Le téléphone n'a rien envoyé : activer « Lire mes messages » dans l'appli CCS Android, écran Jarvis.")
        self.discret = True
        self._se_mefier()
        de, appli = plat(a.get("de", "")), plat(a.get("appli", ""))
        fils = [f for f in self.messages.liste(lus=True)
                if appli in plat(f["appli"]) and (de in plat(f["nom"]) or any(de in plat(m["de"]) for m in f["messages"]))]
        return {"reponse": {"total": len(fils), "conversations": [
            {"appli": f["appli"], "nom": f["nom"], "groupe": f["groupe"], "lu": f["lu"], "messages": [
                {"de": m["de"], "texte": m["texte"],
                 "heure": dt.datetime.fromtimestamp(m["quand"], self.fuseau).strftime("%d/%m %H:%M")}
                for m in f["messages"][-10:]]} for f in fils[:10]]}}

    async def _changer_voix(self, a):
        nom = self.voix.choisir(a["voix"])
        return {"reponse": {"voix": nom, "quand": "dès la prochaine conversation"},
                "carte": {"titre": f"Voix : {nom}", "texte": " ".join(VOIX[nom])}}

    async def _lire_agenda(self, a):
        agendas = self._relies("agenda", "Aucun agenda relié")
        try:
            du = dt.date.fromisoformat(a["du"][:10]) if "du" in a else dt.datetime.now(self.fuseau).date()
            au = dt.date.fromisoformat(a["au"][:10]) if "au" in a else du
            fin = dt.datetime.combine(au + dt.timedelta(days=1), dt.time(), self.fuseau)
        except (ValueError, OverflowError):
            raise CompteErreur("Date illisible : attendu AAAA-MM-JJ.") from None
        if not 0 <= (au - du).days <= 31:
            raise CompteErreur("Période de 31 jours au plus.")
        debut = dt.datetime.combine(du, dt.time(), self.fuseau)
        self._se_mefier()
        lus, erreurs = await self._tous(self.agenda.entre(c, debut, fin, self.fuseau) for c in agendas)
        tout = sorted((e for liste in lus for e in liste), key=lambda e: e["debut"])
        return {"reponse": {"du": str(du), "au": str(au), "agendas": [c["nom"] for c in agendas],
                            "total": len(tout), "evenements": tout[:MAX_EVENEMENTS],
                            "erreurs": erreurs}}

    async def _brief(self, _a):
        if self.brief.externe:
            self._se_mefier()
        return {"reponse": await self.brief.rassembler()}

    @staticmethod
    def _regler_heure(quoi, a):
        actif = a.get("actif", "").lower()
        return {"reponse": quoi.regler(
            actif in ("oui", "true", "1") if actif else True if "heure" in a else None, a.get("heure"))}

    async def _regler_brief(self, a):
        return self._regler_heure(self.brief, a)

    async def _bilan(self, _a):
        if self.comptes and self.comptes.de_type("agenda"):
            self._se_mefier()
        return {"reponse": await self.bilan.rassembler()}

    async def _regler_bilan(self, a):
        return self._regler_heure(self.bilan, a)

    async def _arreter_session(self, a):
        params = self._cible(a)
        return await self._destructeur("jarvis.stop_session", params)

    async def _arreter_sous_agent(self, a):
        params = self._cible(a)
        if "rang" in a:
            params["index"] = a["rang"]
        return await self._destructeur("jarvis.stop_subagent", params)

    async def _chercher_internet(self, a):
        texte, sources = await self.chercher(self.cle, a["question"])
        return {"reponse": {"resultat": texte, "sources": list(sources)[:5]},
                "carte": {"titre": a["question"][:120], "texte": "\n".join([texte, "", *list(sources)[:5]]).strip(),
                          "lien": next((u for u in sources.values() if u.startswith("https://")), "")}}

    async def _mettre_en_veille(self, _a):
        return {"reponse": {"fait": True}}           # la page et l'appli s'en chargent elles-mêmes

    async def _chercher_echanges(self, a):
        lignes = self.echanges.chercher(a["texte"], self.nom) if self.echanges else []
        if lignes:
            self._se_mefier()         # d'anciennes réponses peuvent citer un contenu extérieur
        return {"reponse": {"echanges": lignes}}

    async def _memoriser(self, a):
        self.memoire.ajouter(a["texte"])
        return {"reponse": {"retenu": True}}

    async def _oublier(self, a):
        return {"reponse": {"effaces": self.memoire.oublier(a["texte"])}}

    async def _afficher(self, a):
        # après un courriel, un lien pourrait emporter son contenu vers un inconnu
        lien = "" if self._mefiant() else a.get("lien", "")
        return {"reponse": {"affiche": True},
                "carte": {"titre": a["titre"], "texte": a.get("texte", ""),
                          "lien": lien if lien.startswith("https://") else ""}}
