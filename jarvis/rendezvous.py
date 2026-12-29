"""Écrire dans l'agenda : créer, déplacer ou annuler un rendez-vous.

Rien n'est jamais écrit sans le bouton « Confirmer », qui montre le rendez-vous en entier. Un
rendez-vous répété ou avec des invités n'est pas touché : l'agenda préviendrait d'autres personnes.
"""
import datetime as dt
import re

from .agenda import evenements
from .caldav import nouvel_uid
from .comptes import CompteErreur
from .declarer import outil
from .erreurs import ActionErreur
from .noms import choisir

QUEL = {"rendez_vous": "titre approché", "date": "facultatif : AAAA-MM-JJ, son jour actuel"}
DECLARATIONS = [
    outil("creer_rendez_vous", "Ajoute un rendez-vous à l'agenda. À confirmer à l'écran.",
          {"titre": "titre court", "date": "AAAA-MM-JJ", "heure": "HH:MM ; absent : journée entière",
           "duree": "facultatif, en minutes (60 par défaut)", "lieu": "facultatif", "note": "facultatif",
           "rappel": "facultatif : minutes avant", "agenda": "seulement s'il est nommé"}, ("titre", "date")),
    outil("modifier_rendez_vous", "Déplace ou corrige un rendez-vous de l'agenda. À confirmer à l'écran.",
          {**QUEL, "nouvelle_date": "facultatif : AAAA-MM-JJ", "nouvelle_heure": "facultatif : HH:MM",
           "nouvelle_duree": "facultatif, en minutes", "nouveau_titre": "facultatif", "nouveau_lieu": "facultatif"},
          ("rendez_vous",)),
    outil("annuler_rendez_vous", "Supprime un rendez-vous de l'agenda. À confirmer à l'écran.", QUEL, ("rendez_vous",)),
]
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
MAX_TEXTE = 380
HORIZON = 60             # jours où chercher un rendez-vous sans date


def _date(texte):
    try:
        return dt.date.fromisoformat(texte.strip()[:10])
    except ValueError:
        raise ActionErreur("Date illisible : attendu AAAA-MM-JJ.") from None


def _heure(texte):
    m = re.fullmatch(r"(\d{1,2})\s*[:h]\s*(\d{2})?(:\d{2})?", texte.strip().lower())
    try:
        return dt.time(int(m[1]), int(m[2] or 0))
    except (TypeError, ValueError):
        raise ActionErreur("Heure illisible : attendu HH:MM.") from None


def _minutes(texte, haut, quoi):
    try:
        n = int(texte)
    except ValueError:
        n = -1
    if not 0 < n <= haut:
        raise ActionErreur(f"{quoi} illisible : un nombre de minutes, {haut} au plus.")
    return n


def _jour(d):
    return f"{JOURS[d.weekday()]} {d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]} {d.year}"


def _h(t):
    return f"{t.hour} h {t.minute:02d}" if t.minute else f"{t.hour} h"


def dire(debut, fin):
    """« lundi 4 janvier 2027, de 15 h à 16 h »."""
    if not isinstance(debut, dt.datetime):
        dernier = fin - dt.timedelta(days=1)
        return f"{_jour(debut)}, journée entière" if dernier <= debut else f"du {_jour(debut)} au {_jour(dernier)}"
    if fin.date() == debut.date():
        return f"{_jour(debut)}, de {_h(debut)} à {_h(fin)}"
    return f"du {_jour(debut)} à {_h(debut)} au {_jour(fin)} à {_h(fin)}"


def _propre(texte, long):
    return " ".join(texte.split())[:long]


def _bornes(v, fuseau):
    """(début, fin) à l'heure de l'utilisateur ; des dates pour une journée entière."""
    d = v["DTSTART"].dt
    if "DTEND" in v:
        f = v["DTEND"].dt
    elif "DURATION" in v:
        f = d + v["DURATION"].dt
    else:
        f = d if isinstance(d, dt.datetime) else d + dt.timedelta(days=1)
    if not isinstance(d, dt.datetime):
        return d, f
    return tuple(x.astimezone(fuseau) if x.tzinfo else x.replace(tzinfo=fuseau) for x in (d, f))


def _poser(v, nom, valeur):
    if nom in v:
        del v[nom]
    if valeur not in (None, ""):
        v.add(nom, valeur)


def _dater(v, debut, fin):
    for nom, x in (("DTSTART", debut), ("DTEND", fin)):
        _poser(v, nom, x.astimezone(dt.UTC) if isinstance(x, dt.datetime) else x)
    if "DURATION" in v:
        del v["DURATION"]


def nouveau(titre, debut, fin, lieu, note, rappel):
    """(iCal, uid)"""
    import icalendar
    cal, v, uid = icalendar.Calendar(), icalendar.Event(), nouvel_uid()
    cal.add("PRODID", "-//Jarvis//mawena.cloud//FR")
    cal.add("VERSION", "2.0")
    v.add("UID", uid)
    v.add("DTSTAMP", dt.datetime.now(dt.UTC))
    v.add("SUMMARY", titre)
    _dater(v, debut, fin)
    _poser(v, "LOCATION", lieu)
    _poser(v, "DESCRIPTION", note)
    if rappel:
        a = icalendar.Alarm()
        a.add("ACTION", "DISPLAY")
        a.add("DESCRIPTION", titre)
        a.add("TRIGGER", -dt.timedelta(minutes=rappel))
        v.add_component(a)
    cal.add_component(v)
    return cal.to_ical(), uid


class RendezVous:
    def _modifiables(self, nomme=None):
        tous = self._relies("agenda", "Aucun agenda relié")
        agendas = [c for c in tous if "mdp" in c]
        if not agendas:
            raise CompteErreur("L'agenda relié est en lecture seule : ajouter un agenda modifiable (iCloud ou "
                               "mawena.cloud) sur jarvis.mawena.cloud, bouton Comptes.")
        if nomme:
            agendas = choisir(nomme, agendas, lambda c: (c["nom"],))
            if len(agendas) != 1:
                raise CompteErreur("Agendas modifiables : " + ", ".join(c["nom"] for c in tous if "mdp" in c))
        return agendas

    def _question(self, *lignes):
        q = "\n".join(x for x in lignes if x is not None)
        if len(q) > MAX_TEXTE:
            raise ActionErreur("Trop long à relire à l'écran : raccourcis le titre, le lieu ou la note.")
        return q

    async def _chevauche(self, debut, fin, sauf=None):
        """Titre d'un rendez-vous déjà pris à cette heure : montré à l'écran, jamais au modèle."""
        if not isinstance(debut, dt.datetime):
            return None
        lus, _ = await self._tous(self.agenda.entre(c, debut, fin, self.fuseau)
                                  for c in self.comptes.de_type("agenda"))
        pris = [e for liste in lus for e in liste if not e.get("journee_entiere") and e["titre"] != sauf]
        return f"Attention, déjà à cette heure : {_propre(pris[0]['titre'], 60)}" if pris else None

    def _futur(self, debut):
        maintenant = dt.datetime.now(self.fuseau)
        if (debut < maintenant) if isinstance(debut, dt.datetime) else (debut < maintenant.date()):
            raise ActionErreur(f"C'est déjà passé ({_jour(debut)}). Aujourd'hui : {_jour(maintenant)}, {_h(maintenant)}.")

    async def _creer_rendez_vous(self, a):
        compte = self._modifiables(a.get("agenda"))[0]
        titre, lieu, note = _propre(a["titre"], 120), _propre(a.get("lieu", ""), 120), _propre(a.get("note", ""), 200)
        if not titre:
            raise ActionErreur("Il manque le titre.")
        debut = _date(a["date"])
        if "heure" in a:
            debut = dt.datetime.combine(debut, _heure(a["heure"]), self.fuseau)
            fin = debut + dt.timedelta(minutes=_minutes(a.get("duree", "60"), 1440, "Durée"))
        else:
            fin = debut + dt.timedelta(days=1)
        self._futur(debut)
        rappel = _minutes(a["rappel"], 40320, "Rappel") if "rappel" in a else 0
        quand = dire(debut, fin)
        question = self._question(f"Ajouter à l'agenda {compte['nom']} ?", "", titre, quand,
                                  f"Lieu : {lieu}" if lieu else None, f"Note : {note}" if note else None,
                                  f"Rappel {rappel} min avant" if rappel else None, await self._chevauche(debut, fin))
        ical, uid = nouveau(titre, debut, fin, lieu, note, rappel)

        async def agir():
            await self.agenda.caldav.creer(compte, ical, uid)
            return {"message": f"Ajouté : {titre}, {quand}."}
        return self._a_confirmer(question, agir)

    async def _trouver(self, a):
        """Le rendez-vous désigné : (compte, adresse, etag, agenda iCal, événement)."""
        import icalendar
        jour = _date(a["date"]) if "date" in a else dt.datetime.now(self.fuseau).date()
        debut = dt.datetime.combine(jour, dt.time(), self.fuseau)
        fin = debut + dt.timedelta(days=1 if "date" in a else HORIZON)
        self._se_mefier()
        candidats = []
        for compte in self._modifiables():
            for url, etag, brut in await self.agenda.caldav.entre(compte, debut, fin):
                vus = evenements(brut, debut, fin, self.fuseau)
                if vus:
                    candidats.append((vus[0], compte, url, etag, brut))
        choix = choisir(a["rendez_vous"], candidats, lambda c: (c[0]["titre"],))
        if len(choix) != 1:
            liste = sorted(choix or candidats, key=lambda c: c[0]["debut"])[:8]
            raise ActionErreur(("Plusieurs rendez-vous, précise la date : " if choix else "Pas trouvé. Rendez-vous : ")
                               + ("; ".join(f"{c[0]['titre'][:60]} ({c[0]['debut']})" for c in liste) or "aucun"))
        _, compte, url, etag, brut = choix[0]
        cal = icalendar.Calendar.from_ical(brut)
        objets = cal.walk("VEVENT")
        if len(objets) != 1 or "RRULE" in objets[0] or "RDATE" in objets[0]:
            raise ActionErreur("Ce rendez-vous se répète : à changer dans l'agenda lui-même.")
        if "ATTENDEE" in objets[0] or "ORGANIZER" in objets[0]:
            raise ActionErreur("Ce rendez-vous a des invités, qui seraient prévenus : à changer dans l'agenda lui-même.")
        return compte, url, etag, cal, objets[0]

    async def _modifier_rendez_vous(self, a):
        if not any(k.startswith("nouve") for k in a):
            raise ActionErreur("Il manque ce qui doit changer.")
        compte, url, etag, cal, v = await self._trouver(a)
        ancien = str(v.get("SUMMARY", "Sans titre"))
        debut, fin = avant = _bornes(v, self.fuseau)
        duree, heure = fin - debut, isinstance(debut, dt.datetime)
        jour = _date(a["nouvelle_date"]) if "nouvelle_date" in a else debut.date() if heure else debut
        if "nouvelle_heure" in a:
            debut = dt.datetime.combine(jour, _heure(a["nouvelle_heure"]), self.fuseau)
            duree = duree if heure else dt.timedelta(hours=1)
        else:
            debut = dt.datetime.combine(jour, debut.timetz()) if heure else jour
        if "nouvelle_duree" in a:
            if not isinstance(debut, dt.datetime):
                raise ActionErreur("Journée entière : donne aussi l'heure.")
            duree = dt.timedelta(minutes=_minutes(a["nouvelle_duree"], 1440, "Durée"))
        fin = debut + duree
        if (debut, fin) != avant:
            self._futur(debut)
            _dater(v, debut, fin)
        titre = _propre(a.get("nouveau_titre", ""), 120)
        lieu = _propre(a.get("nouveau_lieu", ""), 120)
        if titre:
            _poser(v, "SUMMARY", titre)
        if lieu:
            _poser(v, "LOCATION", lieu)
        _poser(v, "SEQUENCE", int(v.get("SEQUENCE", 0)) + 1)
        _poser(v, "DTSTAMP", dt.datetime.now(dt.UTC))
        quand = dire(debut, fin)
        question = self._question(
            f"Modifier dans l'agenda {compte['nom']} ?", "", _propre(ancien, 120),
            f"Avant : {dire(*avant)}" if (debut, fin) != avant else dire(*avant),
            f"Après : {quand}" if (debut, fin) != avant else None,
            f"Nouveau titre : {titre}" if titre else None, f"Nouveau lieu : {lieu}" if lieu else None,
            await self._chevauche(debut, fin, ancien) if (debut, fin) != avant else None)
        ical = cal.to_ical()

        async def agir():
            await self.agenda.caldav.remplacer(compte, url, etag, ical)
            return {"message": f"Modifié : {titre or _propre(ancien, 120)}, {quand}."}
        return self._a_confirmer(question, agir)

    async def _annuler_rendez_vous(self, a):
        compte, url, etag, _, v = await self._trouver(a)
        titre = _propre(str(v.get("SUMMARY", "Sans titre")), 120)

        async def agir():
            await self.agenda.caldav.supprimer(compte, url, etag)
            return {"message": f"Supprimé de l'agenda : {titre}."}
        return self._a_confirmer(self._question(f"Supprimer de l'agenda {compte['nom']} ?", "", titre,
                                                dire(*_bornes(v, self.fuseau))), agir)
