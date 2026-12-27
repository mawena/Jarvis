"""Noms dits à voix haute : « gli gli » → « GliGli »."""
import difflib
import re
import unicodedata


def plat(texte):
    t = unicodedata.normalize("NFKD", str(texte or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", t)


def sans_accent(texte):
    """Minuscules sans accent, espaces et ponctuation gardés."""
    return unicodedata.normalize("NFKD", str(texte or "").replace("’", "'")).encode("ascii", "ignore").decode().lower()


def choisir(dit, elements, noms):
    """Éléments qui ressemblent le plus à ce qui a été dit (aucun, un, ou plusieurs à égalité)."""
    q = plat(dit)

    def note(nom):
        n = plat(nom)
        if not q or not n:
            return 0
        if q == n:
            return 100
        if n.startswith(q):
            return 85
        if q in n or (len(n) > 2 and n in q):
            return 70
        r = difflib.SequenceMatcher(None, q, n).ratio()
        return int(r * 60) if r >= 0.7 else 0
    notes = [(max((note(x) for x in noms(e)), default=0), e) for e in elements]
    haut = max((n for n, _ in notes), default=0)
    return [e for n, e in notes if haut and n == haut]
