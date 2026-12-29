"""Écriture dans l'agenda : rien sans le bouton, et seulement ce qui a été montré."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

import icalendar

from jarvis.agenda import Agenda
from jarvis.caldav import CalDAV, permise
from jarvis.comptes import CompteErreur, Comptes
from jarvis.erreurs import ActionErreur, AgendaErreur
from jarvis.outils import Memoire, Outils
from jarvis.rendezvous import _heure, dire

BASE = "https://mail.mawena.cloud/SOGo/dav/a@mawena.cloud/Calendar/personal/"
JOUR = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=10)


class FauxServeur:
    """Un agenda CalDAV en mémoire : {adresse: (version, iCal)}."""

    def __init__(self):
        self.objets, self.ecritures, self.n = {}, [], 0

    async def __call__(self, _compte, methode, url, corps=None, entetes=None):
        if methode == "REPORT":
            r = "".join(f"<d:response><d:href>{u.removeprefix('https://mail.mawena.cloud')}</d:href><d:propstat><d:prop>"
                        f"<d:getetag>{e}</d:getetag><c:calendar-data><![CDATA[{i.decode()}]]></c:calendar-data></d:prop>"
                        "</d:propstat></d:response>" for u, (e, i) in self.objets.items())
            return 207, (f'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">{r}'
                         "</d:multistatus>").encode(), ""
        self.ecritures.append((methode, url))
        if "If-Match" in entetes and self.objets.get(url, ("",))[0] != entetes["If-Match"]:
            raise AgendaErreur("Ce rendez-vous vient de changer : redemande.")
        if methode == "DELETE":
            del self.objets[url]
        else:
            self.n += 1
            self.objets[url] = (f'"{self.n}"', corps)
        return 201, b"", ""

    def evenement(self):
        (_, ical), = self.objets.values()
        return icalendar.Calendar.from_ical(ical).walk("VEVENT")[0]


class RendezVousTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.comptes = Comptes(Path(dossier.name) / "c.json")
        c = Comptes.preparer({"type": "agenda", "nom": "Perso", "adresse": "a@mawena.cloud", "mdp": "x"})
        self.comptes.ajouter({**c, "url": BASE})
        self.serveur, self.temps = FauxServeur(), 0

        async def pont(*_a, **_k):
            return {}
        self.outils = Outils(Memoire(Path(dossier.name) / "m.json"), pont, lambda: self.temps, comptes=self.comptes,
                             agenda=Agenda(caldav=CalDAV(self.serveur)), fuseau="Europe/Paris")

    async def oui(self, r):
        return (await self.outils.confirmer(r["confirmation"]["id"], True))["message"]

    async def creer(self, **a):
        return await self.outils.executer("creer_rendez_vous", {"titre": "Dentiste", "date": str(JOUR), **a})

    async def test_rien_sans_le_bouton(self):
        r = await self.creer(heure="15:00", lieu="Tokoin", rappel="30")
        self.assertIn("en_attente", r["reponse"])
        self.assertEqual(self.serveur.ecritures, [])
        for morceau in ("Perso", "Dentiste", "de 15 h à 16 h", str(JOUR.year), "Tokoin", "30 min"):
            self.assertIn(morceau, r["confirmation"]["question"])
        await self.outils.confirmer(r["confirmation"]["id"], False)
        self.assertEqual(self.serveur.ecritures, [])
        r = await self.creer(heure="15:00")
        self.temps = 1000
        self.assertIn("expirée", await self.oui(r))
        self.assertEqual(self.serveur.ecritures, [])

    async def test_creer_deplacer_annuler(self):
        self.assertIn("Ajouté", await self.oui(await self.creer(heure="15h", duree="30", rappel="10")))
        v = self.serveur.evenement()
        paris = ZoneInfo("Europe/Paris")
        self.assertEqual(v["DTSTART"].dt.astimezone(paris).hour, 15)
        self.assertEqual(v["DTEND"].dt - v["DTSTART"].dt, dt.timedelta(minutes=30))
        self.assertEqual(len(v.walk("VALARM")), 1)
        lu = (await self.outils.executer("lire_agenda", {"du": str(JOUR)}))["reponse"]["evenements"]
        self.assertEqual([(e["titre"], e["debut"]) for e in lu], [("Dentiste", f"{JOUR} 15:00")])

        r = await self.outils.executer("modifier_rendez_vous", {"rendez_vous": "le dentiste", "nouvelle_heure": "17:15"})
        self.assertIn("Avant : ", r["confirmation"]["question"])
        self.assertEqual(self.serveur.evenement()["DTSTART"].dt.astimezone(paris).hour, 15)
        self.assertIn("Modifié", await self.oui(r))
        v = self.serveur.evenement()
        self.assertEqual((v["DTSTART"].dt.astimezone(paris).hour, v["DTEND"].dt - v["DTSTART"].dt),
                         (17, dt.timedelta(minutes=30)))
        self.assertEqual(len(v.walk("VALARM")), 1)

        r = await self.outils.executer("annuler_rendez_vous", {"rendez_vous": "dentiste", "date": str(JOUR)})
        self.assertEqual(len(self.serveur.objets), 1)
        self.assertIn("Supprimé", await self.oui(r))
        self.assertEqual(self.serveur.objets, {})

    async def test_version_montree_seulement(self):
        await self.oui(await self.creer(heure="15:00"))
        r = await self.outils.executer("annuler_rendez_vous", {"rendez_vous": "dentiste"})
        url, (_, ical), = next(iter(self.serveur.objets.items()))
        self.serveur.objets[url] = ('"autre"', ical)
        self.assertIn("vient de changer", await self.oui(r))
        self.assertEqual(len(self.serveur.objets), 1)

    async def test_repete_ou_avec_invites_intouchable(self):
        await self.oui(await self.creer(heure="15:00"))
        (url, (etag, ical)), = self.serveur.objets.items()
        for ligne, mot in ((b"RRULE:FREQ=WEEKLY", "répète"), (b"ATTENDEE:mailto:b@example.org", "invités")):
            self.serveur.objets[url] = (etag, ical.replace(b"END:VEVENT", ligne + b"\r\nEND:VEVENT"))
            for outil, plus in (("annuler_rendez_vous", {}), ("modifier_rendez_vous", {"nouveau_titre": "X"})):
                r = await self.outils.executer(outil, {"rendez_vous": "dentiste", "date": str(JOUR), **plus})
                self.assertIn(mot, r["reponse"]["erreur"])

    async def test_journee_entiere_et_chevauchement(self):
        r = await self.creer()
        self.assertIn("journée entière", r["confirmation"]["question"])
        await self.oui(r)
        self.assertEqual(self.serveur.evenement()["DTSTART"].dt, JOUR)
        self.assertNotIn("Attention", (await self.creer(heure="9:00"))["confirmation"]["question"])
        await self.oui(await self.creer(heure="9:00", titre="Réunion"))
        r = await self.creer(heure="9:30", titre="Appel")
        self.assertIn("déjà à cette heure : Réunion", r["confirmation"]["question"])
        self.assertNotIn("Réunion", str(r["reponse"]))

    async def test_demandes_refusees(self):
        for mauvais in ({"date": "demain"}, {"heure": "25:00"}, {"heure": "9:00", "duree": "-5"}, {"date": "2020-01-01"},
                        {"titre": "x " * 60, "lieu": "y " * 60, "note": "z " * 100}):
            self.assertIn("erreur", (await self.creer(**mauvais))["reponse"], mauvais)
        self.assertIn("Pas trouvé", (await self.outils.executer(
            "annuler_rendez_vous", {"rendez_vous": "coiffeur"}))["reponse"]["erreur"])

    async def test_agenda_en_lecture_seule(self):
        self.comptes.liste = [Comptes.preparer({"type": "agenda", "url": "https://calendar.google.com/x"})]
        self.assertIn("lecture seule", (await self.creer())["reponse"]["erreur"])

    def test_dits(self):
        d = dt.datetime(2027, 1, 1, 9, 5)
        self.assertEqual(dire(d, d + dt.timedelta(hours=1)), "vendredi 1er janvier 2027, de 9 h 05 à 10 h 05")
        self.assertEqual([_heure(x) for x in ("9h", "9h30", "09:30")], [dt.time(9), dt.time(9, 30), dt.time(9, 30)])
        for x in ("9", "midi", "9:7"):
            self.assertRaises(ActionErreur, _heure, x)


class CompteTest(unittest.IsolatedAsyncioTestCase):
    def test_mot_de_passe_seulement_chez_le_fournisseur(self):
        for bon in (BASE, "https://p42-caldav.icloud.com:443/1/calendars/home/"):
            self.assertTrue(permise(bon))
        for mauvais in ("http://mail.mawena.cloud/", "https://icloud.com.pirate.fr/", "https://pirateicloud.com/",
                        "https://mail.mawena.cloud:8443/", "https://x@mail.mawena.cloud/", "https://127.0.0.1/"):
            self.assertFalse(permise(mauvais), mauvais)
        for adresse in ("a@gmail.com", "a@inconnu.fr"):
            with self.assertRaises(CompteErreur):
                Comptes.preparer({"type": "agenda", "adresse": adresse, "mdp": "x"})

    async def relier(self, maison, voulu=""):
        async def serveur(_c, _m, _url, corps, _e):
            if "principal/>" in corps:
                r = "<d:response><d:current-user-principal><d:href>/p/</d:href></d:current-user-principal></d:response>"
            elif "home-set" in corps:
                r = f"<d:response><c:calendar-home-set><d:href>{maison}</d:href></c:calendar-home-set></d:response>"
            else:
                r = "".join(
                    f"<d:response><d:href>{h}</d:href><d:displayname>{n}</d:displayname><d:resourcetype><c:calendar/>"
                    f'</d:resourcetype><c:comp name="{t}"/><d:current-user-privilege-set><d:{p}/>'
                    "</d:current-user-privilege-set></d:response>"
                    for h, n, t, p in (("/c/taches/", "Tâches", "VTODO", "write"), ("/c/feries/", "Fériés", "VEVENT", "read"),
                                       ("/c/equipe/", "Équipe", "VEVENT", "write"), ("/c/home/", "Perso", "VEVENT", "write")))
            return 207, f'<d:m xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">{r}</d:m>'.encode(), ""
        c = Comptes.preparer({"type": "agenda", "adresse": "a@icloud.com", "mdp": "x"})
        return await CalDAV(serveur).relier(c, c["url"], voulu)

    async def test_choix_de_l_agenda(self):
        self.assertEqual((await self.relier("/c/"))["url"], "https://caldav.icloud.com/c/home/")
        self.assertEqual((await self.relier("https://p1-caldav.icloud.com/c/", "équipe"))["url"],
                         "https://p1-caldav.icloud.com/c/equipe/")
        with self.assertRaisesRegex(AgendaErreur, "Équipe, Perso"):
            await self.relier("/c/", "Fériés")
        with self.assertRaises(AgendaErreur):
            await self.relier("https://pirate.fr/c/")


if __name__ == "__main__":
    unittest.main()
