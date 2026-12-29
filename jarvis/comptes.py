"""Boîtes (en lecture seule) et agendas reliés.

Les secrets (mot de passe d'application, adresse iCal secrète) restent dans un fichier 600 : ni la
page ni le modèle ne peuvent les relire.
"""
import secrets
from pathlib import Path
from urllib.parse import quote, urlsplit

from . import fichier
from .caldav import DEPARTS

GMAIL = "imap.gmail.com"
ICLOUD = "imap.mail.me.com"
SERVEURS = {"gmail.com": GMAIL, "googlemail.com": GMAIL, "icloud.com": ICLOUD, "me.com": ICLOUD,
            "mac.com": ICLOUD, "yahoo.fr": "imap.mail.yahoo.com", "yahoo.com": "imap.mail.yahoo.com",
            "mawena.cloud": "mail.mawena.cloud"}
# liste fermée : le serveur ne va chercher que chez un fournisseur d'agenda connu
HOTES_ICAL = ("calendar.google.com", "outlook.live.com", "outlook.office365.com")


class CompteErreur(ValueError):
    pass


def adresse_ical(url):
    url = url.strip()
    if url.startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    try:
        u = urlsplit(url)
        hote, port = u.hostname or "", u.port
    except ValueError:
        raise CompteErreur("Adresse illisible.") from None
    connu = hote in HOTES_ICAL or hote.endswith(".icloud.com")
    if u.scheme != "https" or not connu or port not in (None, 443) or u.username:
        raise CompteErreur("Adresse iCal attendue : Google Agenda, iCloud ou Outlook.")
    return url


class Comptes:
    def __init__(self, chemin):
        self.chemin = Path(chemin).expanduser()
        self.liste = [c for c in fichier.lire(self.chemin, [])
                      if isinstance(c, dict) and {"id", "type", "nom"} <= c.keys()]

    def de_type(self, genre):
        return [c for c in self.liste if c["type"] == genre]

    def vue(self):
        return [{**{k: c[k] for k in ("id", "type", "nom")}, "ecriture": c["type"] == "agenda" and "mdp" in c}
                for c in self.liste]

    @staticmethod
    def _mdp(adresse, mdp):
        if not mdp or not (adresse + mdp).isascii() or not (adresse + mdp).isprintable():
            raise CompteErreur("Mot de passe d'application manquant ou illisible.")
        return mdp

    @staticmethod
    def preparer(d):
        """Compte vérifié sur la forme, pas encore essayé ni gardé."""
        d = {k: v.strip() for k, v in d.items() if isinstance(v, str)}
        if d.get("type") == "agenda" and "adresse" in d:
            adresse = d["adresse"].lower()
            depart = DEPARTS.get(adresse.rpartition("@")[2])
            if not depart:
                raise CompteErreur("Agenda modifiable : iCloud ou mawena.cloud. Google ne l'autorise pas ainsi.")
            return {"id": secrets.token_hex(3), "type": "agenda", "nom": (d.get("nom") or "Agenda")[:60],
                    "identifiant": adresse, "mdp": Comptes._mdp(adresse, d.get("mdp", "")),
                    "url": depart.format(quote(adresse))}
        if d.get("type") == "agenda":
            return {"id": secrets.token_hex(3), "type": "agenda",
                    "nom": (d.get("nom") or "Agenda")[:60], "url": adresse_ical(d.get("url", ""))}
        if d.get("type") != "courriel":
            raise CompteErreur("Type de compte inconnu.")
        adresse, mdp = d.get("adresse", "").lower(), d.get("mdp", "")
        serveur = SERVEURS.get(adresse.rpartition("@")[2])
        if not serveur:
            raise CompteErreur("Fournisseur non pris en charge : Gmail, iCloud, Yahoo ou mawena.cloud.")
        if serveur == GMAIL:
            mdp = mdp.replace(" ", "")     # Google l'affiche par groupes de quatre
        mdp = Comptes._mdp(adresse, mdp)
        return {"id": secrets.token_hex(3), "type": "courriel", "nom": adresse,
                "serveur": serveur, "mdp": mdp}

    def ajouter(self, compte):
        cle = "url" if compte["type"] == "agenda" else "nom"
        self.liste = [c for c in self.liste
                      if (c["type"], c.get(cle)) != (compte["type"], compte[cle])] + [compte]
        fichier.ecrire(self.chemin, self.liste)

    def retirer(self, ident):
        reste = [c for c in self.liste if c["id"] != ident]
        if len(reste) == len(self.liste):
            return False
        self.liste = reste
        fichier.ecrire(self.chemin, reste)
        return True
