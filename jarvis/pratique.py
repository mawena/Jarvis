"""Outils du quotidien : dépannage d'un PC, veille, quota, file de nuit, reprise d'un projet, routines, Market."""
import asyncio
import time

from . import ccs, depannage, depots
from .declarer import outil
from .erreurs import ActionErreur
from .noms import choisir, plat

DECLARATIONS = [
    outil("depanner_machine", "Cherche pourquoi un PC ne répond pas (réseau, SSH, CCS) : cause et commande à lancer, "
          "affichée à l'écran.", {"machine": "nom du PC"}, ("machine",)),
    outil("etat_sites", "Sites de l'utilisateur : en panne ou non, certificats, place sur le disque du serveur."),
    outil("regler_veille", "Active ou coupe les alertes de Jarvis.",
          {"sujet": "sites, disque ou quota", "actif": "oui ou non"}, ("sujet", "actif")),
    outil("etat_quota", "Quota de Claude utilisé (session de 5 h et semaine), réinitialisation, autres comptes."),
    outil("changer_compte", "Passe Claude sur un autre compte. À confirmer à l'écran.",
          {"compte": "nom du compte"}, ("compte",)),
    outil("file_de_nuit", "Garde un travail pour Claude, fait seul cette nuit ou à une heure donnée ; le brief du matin "
          "dit s'il a fini. Plusieurs étapes : elles s'enchaînent, et une étape ratée arrête la suite. À confirmer à l'écran.",
          {"projet": "nom du projet", "consigne": "demande complète, étapes numérotées s'il y en a plusieurs",
           "heure": "facultatif : HH:MM ; sans heure, la nuit",
           "droits": "lecture ; modifications (écrire des fichiers) ; tout (lancer des commandes : tests, commit, version)"},
          ("projet", "consigne", "droits")),
    outil("reprendre_projet", "Où en était un projet : feuille de route, derniers commits, dernière session.",
          {"projet": "nom du projet"}, ("projet",)),
    outil("lancer_routine", "Donne les étapes d'une routine (« mode travail »…), à faire aussitôt.",
          {"nom": "nom de la routine"}, ("nom",)),
    outil("enregistrer_routine", "Crée ou remplace une routine dictée par l'utilisateur.",
          {"nom": "nom court", "etapes": "ce que Jarvis devra faire, dans l'ordre"}, ("nom", "etapes")),
    outil("chercher_market", "Cherche un article d'occasion à Lomé (Facebook et sites d'annonces). Peut durer : rappelle "
          "l'outil avec la même demande quand la fin est annoncée. Jarvis ne contacte jamais un vendeur.",
          {"quoi": "article", "prix_max": "facultatif, en francs CFA", "prix_min": "facultatif"}, ("quoi",)),
]
SENSIBLES = {
    "enregistrer_routine": lambda a: f"Enregistrer la routine « {a['nom']} » ?\n\n{a['etapes']}",
}
DROITS = {"lecture": "lecture seule", "modifications": "peut modifier les fichiers",
          "tout": "peut tout faire, sans te demander"}
FIN_FILE = (" Fais les étapes dans l'ordre ; si l'une échoue, arrête-toi et dis pourquoi. Personne n'est là pour répondre : "
            "dans le doute, n'agis pas et explique.")
PATIENCE = 20            # secondes avant de rendre la main pendant une recherche
GARDE = 900              # une recherche finie sert un quart d'heure


def oui(texte):
    return texte.lower() in ("oui", "true", "1")


class Pratique:
    recherches = None         # demande → (fin, tâche)

    async def _depanner_machine(self, a):
        liste = await self.machines.relire()
        if self.machines.panne:
            raise ActionErreur(self.machines.panne)
        trouves = choisir(a["machine"], liste, lambda m: (m["nom"], m["autre_nom"]))
        if len(trouves) != 1:
            raise ActionErreur("Machines : " + ", ".join(m["nom"] for m in trouves or liste))
        m = trouves[0]
        d = await depannage.diagnostiquer(m, self.appeler, time.time())
        r = {"machine": m["nom"], "etapes": d["etapes"], "cause": d["cause"] or "Tout répond : aucune panne trouvée."}
        if not d["cause"]:
            return {"reponse": r}
        if d["commande"]:
            r["commande"] = "affichée à l'écran, à lancer sur ce PC"
        texte = "\n\n".join(x for x in (d["cause"], d["commande"] and f"Sur ce PC :\n{d['commande']}",
                                        d["detail"] and f"Détail : {d['detail'][:300]}") if x)
        return {"reponse": r, "carte": {"titre": f"{m['nom']} : dépannage", "texte": texte}}

    async def _etat_sites(self, _a):
        v = self.veille
        if v.a is None or v.heure() - v.a > 60:
            await v.lire_sites()
        pannes = {n: r["raison"] for n, r in v.sites.items() if not r["ok"] and n in v.vivants}
        jours = {n: r["jours"] for n, r in v.sites.items() if r["jours"] is not None}
        proche = min(jours, key=jours.get, default=None)
        return {"reponse": {"sites_surveilles": len(v.vivants), "en_panne": pannes, "disque_du_serveur": f"{v._disque()} %",
                            **({"prochain_certificat": f"{proche}, {jours[proche]} jours"} if proche else {}),
                            "alertes": v.vue()}}

    async def _regler_veille(self, a):
        sujet = plat(a["sujet"])
        if sujet not in self.veille.vue():
            raise ActionErreur("Alertes : " + ", ".join(self.veille.vue()))
        return {"reponse": {"alertes": self.veille.regler(sujet, oui(a["actif"]))}}

    async def _cartes(self):
        return (await self.appeler("accounts.cards")).get("cards") or []

    async def _etat_quota(self, _a):
        q, cartes = await asyncio.gather(self.appeler("quota.brief"), self._cartes())
        fen = {dite: {"utilise": f"{q[k]['percent']:.0f} %", "reinitialisation": q[k].get("reset") or ""}
               for k, dite in (("session", "session_5_h"), ("week", "semaine"))
               if isinstance((q.get(k) or {}).get("percent"), (int, float))}
        return {"reponse": {"compte": q.get("account"), **fen, "prevision": (q.get("status") or {}).get("text", ""),
                            "autres_comptes": [c["name"] for c in cartes if not c.get("active")]}}

    async def _changer_compte(self, a):
        cartes = await self._cartes()
        trouves = choisir(a["compte"], cartes, lambda c: (c["name"],))
        if len(trouves) != 1:
            raise ActionErreur("Comptes : " + ", ".join(c["name"] for c in cartes))
        nom = trouves[0]["name"]
        if trouves[0].get("active"):
            return {"reponse": {"message": f"{nom} est déjà le compte utilisé."}}

        async def agir():
            await self.appeler("accounts.switch", name=nom)
            return {"message": f"Claude utilise maintenant {nom}."}
        return self._a_confirmer(f"Passer Claude sur le compte {nom} ?", agir)

    async def _file_de_nuit(self, a):
        droits = plat(a["droits"])
        if droits not in DROITS:
            raise ActionErreur("Droits : lecture, modifications ou tout.")
        p, consigne = await self._projet(a["projet"]), a["consigne"].strip()
        if len(consigne) > 600:
            raise ActionErreur("Trop long à relire à l'écran : 600 caractères au plus.")
        quand, dit = "nuit", "cette nuit"
        if "heure" in a:
            quand = self.creneau(a["heure"], None, self.fuseau)[0]
            dit = f"à {a['heure']}"

        async def agir():
            await self.appeler("tasks.add", cwd=p["cwd"], message=consigne + FIN_FILE, when=quand, rights=droits)
            return {"message": f"Gardé pour {dit} : {p['name']}."}
        return self._a_confirmer(f"{p['name']}, {dit}. Claude {DROITS[droits]} :\n\n{consigne}", agir)

    async def _reprendre_projet(self, a):
        p = await self._projet(a["projet"])

        async def feuille():
            try:
                r = await self.appeler("roadmap.read", cwd=p["cwd"])
            except ccs.CcsErreur:
                return []
            return [{"phase": x["title"], "reste": [t["text"][:160] for t in x["tasks"] if not t.get("done")][:6]}
                    for x in r.get("phases") or [] if any(not t.get("done") for t in x["tasks"])][-5:]
        feuille_, (etat, _), commits = await asyncio.gather(feuille(), depots.etat(p["cwd"]), depots.commits(p["cwd"], 6))
        r = {"projet": p["name"], "a_faire": feuille_, "derniers_commits": commits,
             "modifies_non_commites": etat["modifies"] + etat["nouveaux"], "a_pousser": etat["a_pousser"]}
        s = next((s for s in (self.passerelle.sessions if self.passerelle else [])
                  if s["pilotable"] and not s["machine"] and plat(s["projet"]) == plat(p["name"])), None)
        if s:
            try:
                r["derniere_session"] = {"etat": s["etat_dit"],
                                         "fin_du_dernier_message": (await self.appeler("jarvis.last", session=s["id"])).get("text", "")[-2000:]}
            except ccs.CcsErreur:
                pass
        return {"reponse": r}

    async def _lancer_routine(self, a):
        nom, etapes = self.routines.trouver(a["nom"])
        return {"reponse": {"routine": nom, "etapes": etapes, "a_faire": "Exécute ces étapes maintenant, avec tes outils."}}

    async def _enregistrer_routine(self, a):
        nom = self.routines.ajouter(a["nom"], a["etapes"])
        return {"reponse": {"enregistree": nom}, "carte": {"titre": f"Routine : {nom}", "texte": a["etapes"]}}

    # ---- Market ----

    async def _chercher_market(self, a):
        demande = {"query": a["quoi"][:100]}
        for cle, sens in (("prix_max", "max"), ("prix_min", "min")):
            if cle in a:
                chiffres = "".join(c for c in a[cle] if c.isdigit())
                if not chiffres:
                    raise ActionErreur("Prix illisible : attendu un nombre de francs.")
                demande[sens] = int(chiffres)
        self.recherches = {k: v for k, v in (self.recherches or {}).items()
                           if not v[1].done() or self.horloge() - v[0] < GARDE}
        cle = (plat(a["quoi"]), demande.get("min"), demande.get("max"))
        if cle not in self.recherches:
            if any(not t.done() for _, t in self.recherches.values()):
                raise ActionErreur("Une recherche est déjà en cours : attends sa fin.")
            self.recherches[cle] = (self.horloge(), asyncio.create_task(self.appeler("market.search", **demande)))
        tache = self.recherches[cle][1]
        try:
            r = await asyncio.wait_for(asyncio.shield(tache), PATIENCE)
        except TimeoutError:
            if not getattr(tache, "annonce", None):
                tache.annonce = asyncio.create_task(self._annoncer_market(tache, a["quoi"]))
            return {"reponse": {"en_cours": "La recherche continue ; sa fin sera annoncée."}}
        except ccs.CcsErreur:
            del self.recherches[cle]
            raise
        self._se_mefier()                        # titres écrits par des inconnus
        items = r.get("items") or []
        vues = [{k: v for k, v in {"titre": i.get("title", "")[:100], "prix": i.get("price"), "ville": i.get("city"),
                                   "site": i.get("site"), "etat": i.get("condition"),
                                   "prix_suspect": i.get("suspect") or None}.items() if v} for i in items[:8]]
        cartes = [{"titre": i.get("title", "")[:100], "lien": i.get("url", ""),
                   "texte": " · ".join(x for x in (f"{i['price']:,} F".replace(",", " ") if i.get("price") else "Prix à demander",
                                                   i.get("city"), i.get("site"), i.get("condition")) if x)}
                  for i in items[:6]]
        return {"reponse": {"total": len(items), "annonces": vues, "sites_en_erreur": r.get("errors") or []},
                "carte": {"titre": f"Market : {a['quoi']}", "texte": "\n".join(f"{c['titre']} — {c['texte']}" for c in cartes)
                          or "Aucune annonce.", "lien": "https://ccs.mawena.cloud/#/market"}, "cartes": cartes}

    async def _annoncer_market(self, tache, quoi):
        try:
            n = len((await asyncio.shield(tache)).get("items") or [])
            texte = f"{n} annonce{'s' if n > 1 else ''} pour « {quoi} ». Demande-moi les résultats." if n else f"Rien pour « {quoi} »."
        except ccs.CcsErreur:
            texte = f"La recherche de « {quoi} » a échoué."
        if self.annonces:
            await self.annonces.publier("Recherche du Market finie", texte)
