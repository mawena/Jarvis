import tempfile
import unittest
from pathlib import Path

from jarvis import config, recherche
from jarvis.erreurs import ActionErreur
from jarvis.outils import Memoire, Outils
from jarvis.serveur import mise_en_route


class RechercheTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dossier = Path(d.name)
        self.cle = self.dossier / "cle"
        self.cle.write_text("x")

    def test_la_conversation_ne_porte_plus_la_recherche(self):
        s = mise_en_route(config.DEFAUTS, Memoire(self.dossier / "m.json"), "Charon")
        self.assertEqual([list(t) for t in s["tools"]], [["functionDeclarations"]])

    async def test_secours_puis_erreur_claire(self):
        async def vide(*_a):
            return "", {}

        async def lente(*_a):
            raise TimeoutError

        async def bonne(_s, _c, q):
            return f"réponse à {q}", {"site": "https://exemple.tg"}
        r = await recherche.chercher(self.cle, "météo", (vide, lente, bonne))
        self.assertEqual(r, ("réponse à météo", {"site": "https://exemple.tg"}))
        with self.assertRaises(ActionErreur):
            await recherche.chercher(self.cle, "météo", (vide, lente))

    async def test_outil(self):
        async def chercher(_cle, _q):
            return "Il fait 30 °C.", {"meteo.tg": "https://meteo.tg"}

        async def panne(_cle, _q):
            raise ActionErreur("Recherche internet indisponible")
        m = Memoire(self.dossier / "m.json")
        r = await Outils(m, chercher=chercher).executer("chercher_internet", {"question": "météo"})
        self.assertEqual(r["reponse"], {"resultat": "Il fait 30 °C.", "sources": ["meteo.tg"]})
        self.assertEqual(r["carte"]["lien"], "https://meteo.tg")
        r = await Outils(m, chercher=panne).executer("chercher_internet", {"question": "météo"})
        self.assertIn("indisponible", r["reponse"]["erreur"])


if __name__ == "__main__":
    unittest.main()
