import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from jarvis import ccs, config, gemini, serveur
from jarvis.outils import Memoire, Outils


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
        cfg = {**config.DEFAUTS, "memoire": str(Path(self.dossier.name) / "m.json")}
        self.echec = False

        async def jeton(_cle):
            if self.echec:
                raise gemini.GeminiErreur("Gemini injoignable.")
            return "auth_tokens/essai"

        self.client = TestClient(TestServer(serveur.application(cfg, jeton=jeton)))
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


if __name__ == "__main__":
    unittest.main()
