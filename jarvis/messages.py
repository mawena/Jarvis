"""Messages du téléphone (WhatsApp, Telegram, Gmail…), tirés de ses notifications par l'appli CCS.

Gardés en mémoire vive seulement, 48 heures au plus : rien n'est écrit sur le disque. Après un
redémarrage, le téléphone renvoie les notifications encore affichées.
"""
import time

GARDE = 48 * 3600
MAX_FILS, MAX_PAR_FIL, MAX_TEXTE = 150, 30, 1000


def _mot(v, limite):
    return " ".join(v.split())[:limite] if isinstance(v, str) else ""


class Messages:
    def __init__(self, heure=time.time):
        self.heure = heure
        self.fils = {}            # identifiant → {"appli", "nom", "groupe", "lu", "messages": [{de, texte, quand}]}
        self.vu = None            # dernière nouvelle du téléphone

    def recevoir(self, d):
        """`fils` : notifications nouvelles ou changées ; `lus` : ouvertes sur le téléphone ; `oublier` : tout effacer."""
        self.vu = self.heure()
        if d.get("oublier") is True:
            self.fils.clear()
            return
        for f in d.get("fils") if isinstance(d.get("fils"), list) else ():
            self._ajouter(f)
        for i in d.get("lus") if isinstance(d.get("lus"), list) else ():
            if isinstance(i, str) and i in self.fils:
                self.fils[i]["lu"] = True
        self._menage()

    def _ajouter(self, f):
        if not isinstance(f, dict) or not isinstance(f.get("messages"), list):
            return
        ident, appli = _mot(f.get("id"), 200), _mot(f.get("appli"), 30)
        if not ident or not appli:
            return
        fil = self.fils.get(ident) or {"messages": [], "lu": False}
        # Android remplit l'heure de façon peu sûre pour un même message renvoyé : elle identifie, avec le texte
        connus = {(m["de"], m["texte"], int(m["quand"])) for m in fil["messages"]}
        nouveaux = []
        for m in f["messages"][-MAX_PAR_FIL:]:
            if not isinstance(m, dict) or not (texte := _mot(m.get("texte"), MAX_TEXTE)):
                continue
            quand = m.get("quand")
            quand = min(float(quand), self.heure()) if type(quand) in (int, float) and quand > 0 else self.heure()
            m = {"de": _mot(m.get("de"), 80), "texte": texte, "quand": quand}
            if (m["de"], texte, int(quand)) not in connus:
                nouveaux.append(m)
        if not nouveaux and ident in self.fils:
            return
        if fil["lu"]:                                 # lu, puis un nouveau message : seul celui-ci est à lire
            fil["messages"] = []
        fil.update(appli=appli, nom=_mot(f.get("nom"), 80), groupe=f.get("groupe") is True, lu=False,
                   messages=sorted(fil["messages"] + nouveaux, key=lambda m: m["quand"])[-MAX_PAR_FIL:])
        self.fils.pop(ident, None)
        if fil["messages"]:
            self.fils[ident] = fil

    def _menage(self):
        limite = self.heure() - GARDE
        for i, f in list(self.fils.items()):
            f["messages"] = [m for m in f["messages"] if m["quand"] >= limite]
            if not f["messages"]:
                del self.fils[i]
        for i in list(self.fils)[:-MAX_FILS]:
            del self.fils[i]

    def liste(self, lus=False, sans=()):
        """Conversations, de la plus récente à la plus ancienne. `sans` : applis à laisser de côté."""
        self._menage()
        return sorted(({"id": i, **f} for i, f in self.fils.items()
                       if (lus or not f["lu"]) and f["appli"] not in sans),
                      key=lambda f: f["messages"][-1]["quand"], reverse=True)

    def vue(self):
        """Pour la page : des nombres, jamais un texte."""
        applis = {}
        for f in self.liste():
            applis[f["appli"]] = applis.get(f["appli"], 0) + len(f["messages"])
        return {"vu": self.vu, "applis": applis}
