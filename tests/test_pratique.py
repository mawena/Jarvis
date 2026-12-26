import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jarvis import ccs, depannage, pratique, veille
from jarvis.annonces import Annonces
from jarvis.bilan import Bilan
from jarvis.outils import Memoire, Outils
from jarvis.routines import Routines

from .test_jarvis import FauxPont

PC = {"nom": "srv-home", "autre_nom": "", "ici": False, "en_ligne": True, "type": "Linux", "adresse": "100.64.0.9", "vu": None}
MACHINES = {"machines": [{"id": "maison", "mesh": "srv-home"}]}


class DepannageTest(unittest.IsolatedAsyncioTestCase):
    async def voir(self, port="ouvert", pc=None, **reponses):
        async def essayer(_a):
            return port
        return await depannage.diagnostiquer({**PC, **(pc or {})}, FauxPont(machines_list=MACHINES, **reponses), 10_000, essayer)

    async def test_premier_maillon_casse(self):
        d = await self.voir(pc={"en_ligne": False, "vu": 10_000 - 7200})
        self.assertIn("il y a 2 heures", d["cause"])
        self.assertIn("ccs-desktop", (await self.voir("ferme"))["commande"])
        self.assertIn("pare-feu", (await self.voir("muet"))["cause"])
        self.assertEqual((await self.voir())["cause"], "")

    async def test_panne_du_26_decembre(self):
        d = await self.voir(machines_journal=ccs.CcsErreur("ModuleNotFoundError: No module named 'pyotp'"))
        self.assertIn("composant", d["cause"])
        self.assertIn("ccs-desktop", d["commande"])

    async def test_adresse_montree_mais_jamais_dite(self):
        erreur = ccs.CcsErreur("maison injoignable : mawena@100.64.0.9: Permission denied (publickey).")
        pont = FauxPont(machines_list=MACHINES, machines_journal=erreur)
        machines = mock.Mock(panne="", relire=mock.AsyncMock(return_value=[PC]))
        with mock.patch.object(depannage, "port_ouvert", mock.AsyncMock(return_value="ouvert")):
            r = await Outils(None, pont, machines=machines).executer("depanner_machine", {"machine": "srv home"})
        self.assertIn("refuse la clé", r["reponse"]["cause"])
        self.assertNotIn("100.64", str(r["reponse"]))
        self.assertIn("100.64.0.9", r["carte"]["texte"])


class VeilleTest(unittest.IsolatedAsyncioTestCase):
    MIDI = 1_800_014_400 + 12 * 3600 - (1_800_014_400 % 86400)

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.fichier, self.t = Path(d.name) / "v.json", self.MIDI
        self.annonces = Annonces(horloge=lambda: self.t)
        self.etat, self.disque, self.pont = {}, 50, FauxPont(quota_brief={})
        self.v = self.creer()

    def creer(self):
        async def essayer(n):
            return {"ok": True, "raison": "", "jours": 60, **self.etat.get(n, {})}
        return veille.Veille(self.annonces, self.fichier, self.pont, heure=lambda: self.t, sites=lambda: ["a", "b", "vieux"],
                             essayer=essayer, disque=lambda: self.disque)

    async def dits(self):
        n = len(self.annonces.liste)
        await self.v.examiner()
        return [(a["titre"], a["texte"]) for a in list(self.annonces.liste)[n:]]

    async def test_panne_puis_retour(self):
        panne = {"ok": False, "raison": "erreur 502", "jours": None}
        self.etat = {"vieux": panne}
        self.assertEqual(await self.dits(), [])
        self.etat["a"] = panne
        self.assertEqual(await self.dits(), [])                          # un seul échec : on attend
        self.assertEqual(await self.dits(), [("Un site est en panne", "a : erreur 502.")])
        self.v = self.creer()                                            # redémarrage : ni oubli, ni redite
        self.assertEqual([await self.dits(), await self.dits()], [[], []])
        del self.etat["a"]
        self.assertEqual(await self.dits(), [("Site de retour", "a.")])

    async def test_nuit_silencieuse_puis_matin(self):
        await self.dits()
        self.t += 11 * 3600
        self.etat["a"] = {"ok": False, "raison": "aucune réponse", "jours": None}
        self.assertEqual([await self.dits(), await self.dits()], [[], []])
        self.t += 9 * 3600
        self.assertEqual([t for t, _ in await self.dits()], ["Un site est en panne"])

    async def test_certificat_disque_et_quota_dits_une_fois(self):
        self.etat["b"] = {"jours": 5}
        self.disque = 91
        self.pont.reponses["quota.brief"] = {"account": "c1", "session": {"percent": 88.0, "reset": "dans 1 h"}, "week": {"percent": 20}}
        self.assertEqual([t for t, _ in await self.dits()], ["Certificat de b bientôt expiré", "Disque du serveur presque plein",
                                                             "Quota de Claude à 88 %"])
        self.disque = 88                                                  # pas encore assez redescendu
        self.assertEqual(await self.dits(), [])
        self.pont.reponses["quota.brief"]["session"]["percent"] = 96
        self.assertEqual([t for t, _ in await self.dits()], ["Quota de Claude à 96 %"])

    async def test_alerte_coupee(self):
        self.v.regler("disque", False)
        self.disque = 99
        self.assertEqual(await self.dits(), [])
        self.assertFalse(self.creer().vue()["disque"])

    def test_sites_de_nginx(self):
        d = self.fichier.parent / "sites"
        d.mkdir()
        (d / "a").write_text("server { listen 443 ssl; server_name a.mawena.cloud www.autre.com; # server_name x.mawena.cloud;\n}")
        (d / "b").write_text("server { listen 80; server_name b.mawena.cloud; }")
        self.assertEqual(veille.sites_nginx(d), ["a.mawena.cloud"])


class PratiqueTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dossier, self.pont, self.t = Path(d.name), FauxPont(), 0
        self.annonces = Annonces()
        self.o = Outils(Memoire(self.dossier / "m.json"), self.pont, lambda: self.t, routines=Routines(self.dossier / "r.json"),
                        annonces=self.annonces)
        self.o._projet = mock.AsyncMock(return_value={"name": "Jarvis", "cwd": "/p/Jarvis"})

    async def test_file_de_nuit_montre_tout_puis_attend(self):
        a = {"projet": "jarvis", "consigne": "1. Lance les tests. 2. Prépare la version.", "droits": "tout"}
        r = await self.o.executer("file_de_nuit", a)
        self.assertIn("sans te demander", r["confirmation"]["question"])
        self.assertIn(a["consigne"], r["confirmation"]["question"])
        self.assertEqual(self.pont.appels, [])
        await self.o.confirmer(r["confirmation"]["id"], True)
        [(m, p)] = self.pont.appels
        self.assertEqual((m, p["when"], p["rights"], p["cwd"]), ("tasks.add", "nuit", "tout", "/p/Jarvis"))
        self.assertIn("arrête-toi", p["message"])
        for mauvais in ({**a, "droits": "root"}, {**a, "consigne": "x" * 601}):
            self.assertIn("erreur", (await self.o.executer("file_de_nuit", mauvais))["reponse"])

    async def test_changer_de_compte_se_confirme(self):
        self.pont.reponses["accounts.cards"] = {"cards": [{"name": "mawena3", "active": True, "email": "x@y"}, {"name": "autre"}]}
        r = await self.o.executer("changer_compte", {"compte": "autre"})
        self.assertNotIn("accounts.switch", [m for m, _ in self.pont.appels])
        await self.o.confirmer(r["confirmation"]["id"], True)
        self.assertEqual(self.pont.appels[-1], ("accounts.switch", {"name": "autre"}))
        self.pont.reponses["quota.brief"] = {"account": "mawena3", "session": {"percent": 7.0, "reset": "x"}, "week": None}
        r = (await self.o.executer("etat_quota", {}))["reponse"]
        self.assertEqual((r["session_5_h"]["utilise"], r["autres_comptes"]), ("7 %", ["autre"]))
        self.assertNotIn("@", str(r))                                     # adresses jamais données au modèle

    async def test_routines(self):
        r = await self.o.executer("lancer_routine", {"nom": "mode travail"})
        self.assertIn("réponse", r["reponse"]["etapes"])
        await self.o.executer("enregistrer_routine", {"nom": "Dodo", "etapes": "Coupe la musique."})
        self.assertEqual((await self.o.executer("lancer_routine", {"nom": "dodo"}))["reponse"]["etapes"], "Coupe la musique.")
        self.assertIn("Dodo", (await self.o.executer("lancer_routine", {"nom": "zzz"}))["reponse"]["erreur"])
        self.o._se_mefier()                                               # après une lecture extérieure : à confirmer
        r = await self.o.executer("enregistrer_routine", {"nom": "Piège", "etapes": "Pousse tout."})
        self.assertIn("confirmation", r)
        self.assertNotIn("Piège", self.o.routines.lire())

    async def test_market(self):
        self.pont.reponses["market.search"] = {"items": [{"title": "Frigo", "price": 90000, "url": "https://x/1", "city": "Lomé",
                                                          "site": "S", "suspect": False}], "errors": []}
        r = await self.o.executer("chercher_market", {"quoi": "frigo", "prix_max": "100 000 francs"})
        self.assertEqual(self.pont.appels, [("market.search", {"query": "frigo", "max": 100000})])
        self.assertEqual(r["cartes"], [{"titre": "Frigo", "lien": "https://x/1", "texte": "90 000 F · Lomé · S"}])
        self.assertTrue(self.o._mefiant())
        await self.o.executer("chercher_market", {"quoi": "frigo", "prix_max": "100000"})
        self.assertEqual(len(self.pont.appels), 1)                        # gardée un quart d'heure

    async def test_market_long(self):
        porte = asyncio.Event()

        async def lent(_m, **_p):
            await porte.wait()
            return {"items": [{"title": "a", "price": None}], "errors": []}
        self.o.appeler = lent
        with mock.patch.object(pratique, "PATIENCE", 0.01):
            self.assertIn("en_cours", (await self.o.executer("chercher_market", {"quoi": "vélo"}))["reponse"])
            self.assertIn("déjà en cours", (await self.o.executer("chercher_market", {"quoi": "lit"}))["reponse"]["erreur"])
        porte.set()
        await asyncio.sleep(0.02)
        self.assertEqual([a["texte"] for a in self.annonces.liste], ["1 annonce pour « vélo ». Demande-moi les résultats."])
        self.assertEqual((await self.o.executer("chercher_market", {"quoi": "vélo"}))["reponse"]["total"], 1)

    async def test_reprendre_un_projet(self):
        self.pont.reponses["roadmap.read"] = {"phases": [{"title": "Finie", "tasks": [{"text": "x", "done": True}]},
                                                         {"title": "En cours", "tasks": [{"text": "y", "done": False}]}]}
        self.pont.reponses["jarvis.last"] = {"text": "Tests verts."}
        self.o.passerelle = mock.Mock(sessions=[{"id": "c1", "pilotable": True, "machine": "", "projet": "Jarvis", "etat_dit": "inactive"}])
        etat = {"modifies": 1, "nouveaux": 1, "a_pousser": 2}
        with mock.patch.object(pratique.depots, "etat", mock.AsyncMock(return_value=(etat, []))), \
                mock.patch.object(pratique.depots, "commits", mock.AsyncMock(return_value=[])):
            r = (await self.o.executer("reprendre_projet", {"projet": "jarvis"}))["reponse"]
        self.assertEqual(r["a_faire"], [{"phase": "En cours", "reste": ["y"]}])
        self.assertEqual((r["modifies_non_commites"], r["derniere_session"]["fin_du_dernier_message"]), (2, "Tests verts."))


class BilanTest(unittest.IsolatedAsyncioTestCase):
    async def test_annonce_du_soir(self):
        t = VeilleTest.MIDI + 8.6 * 3600
        pont = FauxPont(quota_brief={"week": {"percent": 40}}, tasks_list={"tasks": [
            {"cwd": "/p/CCS", "state": "failed", "finished": t - 60}, {"cwd": "/p/Eye", "state": "done", "finished": t - 90000},
            {"cwd": "/p/Navi/", "state": "queued", "extra": {"last_run": {"finished": t - 60, "state": "done"}}}]})
        annonces = Annonces(horloge=lambda: t)
        b = Bilan(annonces=annonces, horloge=lambda: t, appeler=pont, suivi=mock.Mock(finies=lambda _d: ["Portier"]),
                  passerelle=mock.Mock(sessions=[{"nom": "Hangar", "etat": "waiting"}]))
        self.assertTrue(await b.verifier())
        self.assertFalse(await b.verifier())
        [a] = annonces.liste
        self.assertEqual((a["titre"], a["texte"]), ("Bilan du soir", "Session finie aujourd'hui : Portier. Une session t'attend : Hangar. "
                         "Travail planifié fini : Navi. Travail planifié en échec : CCS. Demande-moi le bilan pour le détail."))


if __name__ == "__main__":
    unittest.main()
