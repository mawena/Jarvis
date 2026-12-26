"""Phrases qui remettent Jarvis en veille ; les mêmes cas sont essayés dans l'appli Android (JarvisTest.kt)."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
OUI = ["Merci.", "merci Jarvis", " Non merci, c'est bon.", "OK, merci beaucoup !", "Merci, bonne nuit.", "Arrête de m'écouter.",
       "Jarvis, arrête de m'écouter maintenant", "Tu peux arrêter d'écouter", "Ne m'écoute plus", "Mets-toi en veille", "Au revoir Jarvis",
       "C'est tout, merci", "Tais-toi."]
NON = ["", "Jarvis", "Merci de lancer les tests", "Merci, et lance les tests", "Arrête la session CCS", "Arrête la musique", "C'est bon",
       "Dis-lui merci", "Écoute", "Remercie Awa", "Arrête d'écouter la session CCS"]


@unittest.skipUnless(shutil.which("node"), "node absent")
class CongeTest(unittest.TestCase):
    def test_phrases(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(WEB / "conge.js", Path(d) / "conge.mjs")
            (Path(d) / "t.mjs").write_text('import { conge } from "./conge.mjs";\n'
                                           f'console.log(JSON.stringify({json.dumps(OUI + NON)}.map(conge)));')
            r = json.loads(subprocess.run(["node", str(Path(d) / "t.mjs")], capture_output=True, text=True, check=True).stdout)
        self.assertEqual([p for p, x in zip(OUI + NON, r) if x], OUI)


if __name__ == "__main__":
    unittest.main()
