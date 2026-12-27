"""Voix de Jarvis : celles de Gemini Live, gratuites et sans service de plus. Un extrait de chacune est dans `web/voix`."""
import re
from pathlib import Path

from . import fichier
from .erreurs import ActionErreur
from .noms import sans_accent

VOIX = {
    "Charon": ("homme", "grave et posée"), "Orus": ("homme", "ferme"), "Algenib": ("homme", "rocailleuse"),
    "Iapetus": ("homme", "claire"), "Sadaltager": ("homme", "savante"), "Puck": ("homme", "enjouée"),
    "Kore": ("femme", "assurée"), "Aoede": ("femme", "légère"), "Sulafat": ("femme", "chaleureuse"),
    "Leda": ("femme", "jeune"), "Vindemiatrix": ("femme", "douce"), "Despina": ("femme", "fluide"),
}


class Voix:
    def __init__(self, chemin=None, defaut="Charon"):
        self.chemin = Path(chemin).expanduser() if chemin else None
        choix = fichier.lire(self.chemin, {}).get("voix") if self.chemin else None
        self.nom = choix if choix in VOIX else defaut

    def choisir(self, demande):
        """Un nom exact, ou une description (« une femme », « plus grave ») : la première autre voix qui convient."""
        mots = re.sub(r"[^a-z]+", " ", sans_accent(demande))
        nom = next((n for n in VOIX if sans_accent(n) in mots.split()), None)
        if nom is None:
            genre = "femme" if "femme" in mots or "feminin" in mots else "homme" if "homme" in mots or "masculin" in mots else None
            timbre = [n for n, (_, t) in VOIX.items() if any(len(x) > 3 and x in mots for x in sans_accent(t).split())]
            permis = [n for n in (timbre or (VOIX if genre else ())) if genre in (None, VOIX[n][0])]
            nom = next((n for n in permis if n != self.nom), None)
        if nom is None:
            raise ActionErreur("Voix possibles : " + ", ".join(f"{n} ({g}, {t})" for n, (g, t) in VOIX.items()))
        self.nom = nom
        if self.chemin:
            fichier.ecrire(self.chemin, {"voix": nom})
        return nom

    def vue(self):
        return {"voix": self.nom, "liste": [{"nom": n, "genre": g, "timbre": t} for n, (g, t) in VOIX.items()]}
