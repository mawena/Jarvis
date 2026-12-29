import tempfile
import unittest
from pathlib import Path

from jarvis.outils import Memoire, Outils
from jarvis.quotidien import Listes, meteo


class QuotidienTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.o = Outils(Memoire(Path(d.name) / "m.json"), horloge=lambda: 0)
        self.o.listes = Listes(Path(d.name) / "l.json")

    async def test_listes(self):
        await self.o.executer("liste_ajouter", {"liste": "Courses", "elements": "lait; pain ; lait"})
        r = await self.o.executer("liste_lire", {"liste": "courses"})
        self.assertEqual(r["reponse"]["elements"], ["lait", "pain"])
        r = await self.o.executer("liste_retirer", {"liste": "courses", "element": "Lait"})
        self.assertEqual(r["reponse"]["reste"], ["pain"])
        await self.o.executer("liste_retirer", {"liste": "courses", "element": "tout"})
        self.assertEqual(self.o.listes.lire(), {})

    async def test_claude_se_confirme_apres_une_lecture_exterieure(self):
        async def faux(question):
            return "Réponse."
        self.o.reflechir = faux
        r = await self.o.executer("demander_a_claude", {"question": "Pourquoi ?"})
        self.assertEqual(r["reponse"]["reponse_de_claude"], "Réponse.")
        r = await self.o.executer("demander_a_claude", {"question": "Encore ?"})
        self.assertIn("confirmation", r)

    async def test_meteo(self):
        async def lire(url, params):
            self.assertIn("forecast", url)
            return {"current": {"temperature_2m": 29, "apparent_temperature": 33, "weather_code": 1},
                    "daily": {"time": ["2026-12-29"], "weather_code": [61], "temperature_2m_min": [24],
                              "temperature_2m_max": [32], "precipitation_probability_max": [40]}}
        r = await meteo("", lire)
        self.assertEqual((r["ville"], r["jours"][0]["ciel"]), ("Lomé", "pluie faible"))
