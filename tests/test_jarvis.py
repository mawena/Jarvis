import asyncio
import tempfile
import time
import unittest
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from jarvis import ccs, config, gemini, serveur
from jarvis.annonces import Annonces
from jarvis.outils import Memoire, Outils
from jarvis.rappels import RappelErreur, Rappels
from jarvis.suivi import Suivi


class FauxPont:
    def __init__(self):
        self.appels = []

    async def __call__(self, methode, **params):
        self.appels.append((methode, params))
        if methode == "jarvis.stop_session" and not params.get("confirme"):
            return {"confirm_needed": True, "question": "Arrêter GliGli ?",
                    "target": {"chat_id": "c-1", "machine": "vps"}}
        return {"message": "Arrêtée.", "summary": "1 session", "sessions": []}


class OutilsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self.dossier.cleanup)
        self.memoire = Memoire(Path(self.dossier.name) / "m.json")
        self.pont, self.temps = FauxPont(), 0
        self.outils = Outils(self.memoire, self.pont, lambda: self.temps)

    async def test_destructeur_attend_le_bouton(self):
        r = await self.outils.executer("arreter_session", {"session": "gligli", "confirme": "true"})
        self.assertEqual(len(self.pont.appels), 1)
        self.assertNotIn("confirme", self.pont.appels[0][1])
        ident = r["confirmation"]["id"]
        self.assertEqual((await self.outils.confirmer(ident, True))["message"], "Arrêtée.")
        self.assertEqual(self.pont.appels[1][1],
                         {"session": "c-1", "machine": "vps", "confirme": True})
        self.assertIn("expirée", (await self.outils.confirmer(ident, True))["message"])

    async def test_refus_et_expiration(self):
        a = await self.outils.executer("arreter_session", {"session": "x"})
        r = await self.outils.confirmer(a["confirmation"]["id"], False)
        self.assertEqual(r["message"], "Annulé.")
        b = await self.outils.executer("arreter_session", {"session": "x"})
        self.temps = 1000
        r = await self.outils.confirmer(b["confirmation"]["id"], True)
        self.assertIn("expirée", r["message"])
        self.assertEqual(len(self.pont.appels), 2)

    async def test_memoire_et_droits(self):
        await self.outils.executer("memoriser", {"texte": "Aime le café noir"})
        self.assertEqual(self.memoire.lire(), ["Aime le café noir"])
        self.assertEqual(self.memoire.chemin.stat().st_mode & 0o777, 0o600)
        r = await self.outils.executer("oublier", {"texte": "CAFÉ"})
        self.assertEqual(r["reponse"], {"effaces": 1})

    async def test_erreurs_rendues_au_modele(self):
        async def panne(*_a, **_k):
            raise ccs.CcsErreur("Pont CCS injoignable")
        r = await Outils(self.memoire, panne).executer("etat_du_reseau", {})
        self.assertIn("injoignable", r["reponse"]["erreur"])
        r = await self.outils.executer("_ecrire", {})
        self.assertIn("inconnu", r["reponse"]["erreur"])
        r = await self.outils.executer("lancer_claude", {})
        self.assertIn("manque", r["reponse"]["erreur"])

    async def test_carte_sans_lien_dangereux(self):
        r = await self.outils.executer("afficher", {"titre": "t", "lien": "javascript:alert(1)"})
        self.assertEqual(r["carte"]["lien"], "")


class ServeurTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        cfg = {**config.DEFAUTS, "memoire": str(Path(self.dossier.name) / "m.json"),
               "rappels": str(Path(self.dossier.name) / "r.json")}
        self.echec = False

        async def jeton(_cle):
            if self.echec:
                raise gemini.GeminiErreur("Gemini injoignable.")
            return "auth_tokens/essai"

        self.app = serveur.application(cfg, jeton=jeton, diffuser=None)
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.dossier.cleanup()

    async def test_session_protegee_contre_les_autres_sites(self):
        self.assertEqual((await self.client.post("/api/session")).status, 403)
        r = await self.client.post("/api/session", headers={"X-Jarvis": "1"})
        d = await r.json()
        self.assertEqual(d["jeton"], "auth_tokens/essai")
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertIn("Jarvis", d["setup"]["systemInstruction"]["parts"][0]["text"])

    async def test_panne_de_gemini(self):
        self.echec = True
        r = await self.client.post("/api/session", headers={"X-Jarvis": "1"})
        self.assertEqual(r.status, 502)

    async def test_annonces_une_seule_voix(self):
        async def post(chemin, **corps):
            return await (await self.client.post(chemin, json=corps, headers={"X-Jarvis": "1"})).json()
        depart = await post("/api/annonces")
        self.assertEqual(depart["annonces"], [])
        attente = asyncio.create_task(post("/api/annonces", serie=depart["serie"], n=depart["n"]))
        await asyncio.sleep(0.05)
        await self.app[serveur.ANNONCES].publier("Rappel", "le thé")
        a = (await asyncio.wait_for(attente, 2))["annonces"][0]
        self.assertEqual(a["texte"], "le thé")
        self.assertTrue((await post("/api/prendre", id=a["id"]))["parle"])
        self.assertFalse((await post("/api/prendre", id=a["id"]))["parle"])
        self.assertFalse((await post("/api/prendre", id="inconnu"))["parle"])

    async def test_socket_reservee(self):
        cfg = {**config.DEFAUTS, "memoire": self.dossier.name + "/m", "rappels": self.dossier.name + "/r",
               "socket": self.dossier.name + "/j.sock"}
        runner = await serveur.ecouter(cfg)
        self.assertEqual(Path(cfg["socket"]).stat().st_mode & 0o777, 0o660)
        await runner.cleanup()


class RappelsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self.dossier.cleanup)
        self.t = 1_800_000_000.0                       # 2027-01-15 08:00 UTC
        self.annonces = Annonces(horloge=lambda: self.t)
        self.rappels = self.neufs()

    def neufs(self):
        return Rappels(Path(self.dossier.name) / "r.json", self.annonces, horloge=lambda: self.t)

    async def test_minuteur_garde_puis_sonne_une_fois(self):
        self.rappels.ajouter("les pâtes", dans_minutes="10")
        self.rappels = self.neufs()                    # redémarrage
        await self.rappels.sonner()
        self.assertEqual(len(self.annonces.liste), 0)
        self.t += 601
        await self.rappels.sonner()
        await self.rappels.sonner()
        self.assertEqual([a["texte"] for a in self.annonces.liste], ["les pâtes"])
        self.assertEqual(self.neufs().liste, [])

    async def test_heure_locale_repetition_et_retard(self):
        r = self.rappels.ajouter("sport", quand="2027-01-16T07:00", repeter="jour")
        self.assertEqual(r["quand"], "2027-01-16 07:00")
        self.t += 3 * 86400                            # serveur éteint trois jours
        await self.rappels.sonner()
        self.assertEqual([a["titre"] for a in self.annonces.liste], ["Rappel (en retard)"])
        self.assertEqual(self.rappels.vue(self.rappels.liste[0])["quand"], "2027-01-19 07:00")

    async def test_refus_et_annulation(self):
        for mauvais in ({}, {"quand": "demain"}, {"quand": "2020-01-01T00:00"},
                        {"dans_minutes": "nan"}, {"dans_minutes": "-3"},
                        {"dans_minutes": "5", "repeter": "heure"}):
            with self.assertRaises(RappelErreur):
                self.rappels.ajouter("x", **mauvais)
        self.rappels.ajouter("Appeler maman", dans_minutes="5")
        self.assertEqual(self.rappels.annuler("rien"), [])
        self.assertEqual(len(self.rappels.annuler("MAMAN")), 1)

    async def test_boucle_reveillee_par_un_ajout(self):
        self.rappels.horloge = self.annonces.horloge = time.time
        boucle = asyncio.create_task(self.rappels.tourner())
        await asyncio.sleep(0.02)
        self.rappels.ajouter("vite", dans_minutes="0.003")
        await asyncio.sleep(0.6)
        boucle.cancel()
        self.assertEqual([a["texte"] for a in self.annonces.liste], ["vite"])


class SuiviTest(unittest.IsolatedAsyncioTestCase):
    async def test_question_puis_fin(self):
        etat, t = {"v": "idle"}, {"v": 0}

        async def pont(methode, **_p):
            if methode == "jarvis.last":
                return {"text": "C'est fait."}
            return {"sessions": [{"chat_id": "c1", "state": etat["v"]}] if etat["v"] else []}
        annonces = Annonces()
        suivi = Suivi(annonces, pont, lambda: t["v"])

        async def voir(v):
            etat["v"] = v
            await suivi.verifier()
            return [a["titre"] for a in annonces.liste]
        suivi.suivre("c1", "GliGli")
        self.assertEqual(await voir("idle"), [])       # pas encore partie
        await voir("working")
        await voir(None)                               # machine injoignable un instant
        self.assertEqual(await voir("waiting"), ["Claude attend une réponse sur GliGli"])
        self.assertEqual(len(await voir("waiting")), 1)
        await voir("working")
        self.assertEqual((await voir("idle"))[-1], "Claude a terminé sur GliGli")
        self.assertEqual(annonces.liste[-1]["texte"], "C'est fait.")
        self.assertEqual(suivi.travaux, {})


if __name__ == "__main__":
    unittest.main()
