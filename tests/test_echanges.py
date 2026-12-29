import tempfile
import unittest
from pathlib import Path

from jarvis.echanges import DISCRET, Echanges


class EchangesTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.t = 1_800_000_000
        self.e = Echanges(Path(d.name) / "e.json", horloge=lambda: self.t)

    def test_reprise_dans_l_ordre(self):
        self.assertEqual(self.e.reprise("Charles"), ("", False))
        self.e.ajouter("Je prépare un voyage à Kara.", "Noté.")
        texte, externe = self.e.reprise("Charles")
        self.assertLess(texte.index("Charles : Je prépare"), texte.index("Toi : Noté."))
        self.assertFalse(externe)
        self.assertEqual(self.e.chemin.stat().st_mode & 0o777, 0o600)

    def test_externe_discret_et_oubli(self):
        self.e.ajouter("Mes messages ?", "Awa dit bonjour.", externe=True, discret=True)
        texte, externe = self.e.reprise("Charles")
        self.assertTrue(externe)
        self.assertNotIn("Awa", texte)
        self.assertIn(DISCRET, texte)
        self.t += 3 * 86400
        self.assertEqual(self.e.reprise("Charles"), ("", False))
        self.assertEqual(len(self.e.chercher("mes messages ?", "Charles")), 1)
        self.e.retirer(self.e.lire()[0]["id"])
        self.assertEqual(len(self.e.lire()), 1)
        self.t += 31 * 86400
        self.assertEqual(self.e.lire(), [])
