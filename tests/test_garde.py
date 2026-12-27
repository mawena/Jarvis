"""Jarvis ne s'entend pas parler (web/garde.js), sur un écho simulé. Demande node."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

GARDE = Path(__file__).resolve().parent.parent / "web" / "garde.js"
ESSAI = """
import { Garde } from %s;
const bloc = (n) => new Int16Array(1280).fill(n), fort = (b) => b[0] !== 0;
let alea = 7; const hasard = () => (alea = (alea * 16807) %% 2147483647) / 2147483647;
// Jarvis parle de 0 à `duree` s ; son écho revient avec la part et le retard donnés ; l'utilisateur parle quand `moi(t)` est non nul
function jouer(part, retard, duree, moi = () => 0, g = new Garde(), t0 = 0) {
  const voix = [];
  for (let t = 0; t < duree; t += .08) { const n = hasard() < .2 ? 50 : 1500 + 5000 * hasard(); voix.push(n); g.sortie(n, t0 + t, t0 + t + .08); }
  let echo = 0, passes = 0, apres = 0;
  for (let t = 0; t < duree + 2; t += .08) {
    const e = voix[Math.floor((t - retard) / .08)] * part || 0, u = moi(t);
    const n = Math.round(Math.hypot(e, u, 30));
    const envoyes = g.filtrer(bloc(n), t0 + t).filter(fort).length;
    if (u) passes += envoyes; else if (e > 40) echo += envoyes; else if (t > duree + 1) apres += envoyes;
  }
  return { echo, passes, apres };
}
const g = new Garde(); jouer(.3, .15, 5, undefined, g);
const h = new Garde(); jouer(.02, .1, 5, undefined, h);
console.log(JSON.stringify({
  sans_annulation: jouer(.6, .2, 20), bluetooth: jouer(.3, .5, 20), casque: jouer(0, .1, 10),
  coupe: jouer(.02, .1, 10, (t) => t > 4 && t < 5 ? 3000 : 0, h, 100),
  coupe_fort: jouer(.3, .15, 10, (t) => t > 4 && t < 5 ? 12000 : 0, g, 100),
  silence: new Garde().filtrer(bloc(5), 0).filter(fort).length,
}));
"""


@unittest.skipUnless(shutil.which("node"), "node absent")
class GardeTest(unittest.TestCase):
    def test_echo_simule(self):
        with tempfile.TemporaryDirectory() as d:
            copie = Path(d) / "garde.mjs"                       # sans package.json, node lit un .js en CommonJS
            copie.write_text(GARDE.read_text())
            r = subprocess.run(["node", "--input-type=module", "-e", ESSAI % json.dumps(copie.as_uri())],
                               capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        for cas in ("sans_annulation", "bluetooth", "casque"):
            self.assertEqual(d[cas]["echo"], 0, (cas, d))       # rien de sa voix ne part
            self.assertGreater(d[cas]["apres"], 10, cas)        # puis on l'écoute de nouveau
        for cas in ("coupe", "coupe_fort"):
            self.assertGreaterEqual(d[cas]["passes"], 12, (cas, d))  # une seconde de parole, début compris
        self.assertEqual(d["silence"], 1)


if __name__ == "__main__":
    unittest.main()
