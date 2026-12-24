"""État et mesures des dépôts git de cette machine, en lecture seule.

Seuls des chiffres, des noms de fichiers et des titres de commits en sortent : le code lui-même
n'est jamais donné au modèle vocal (Google), c'est Claude qui le lit.
"""
import asyncio
import json
import os
import re
import time
from pathlib import Path

from .erreurs import ActionErreur

LANGAGES = {".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
            ".vue": "Vue", ".php": "PHP", ".kt": "Kotlin", ".java": "Java", ".swift": "Swift", ".rs": "Rust",
            ".go": "Go", ".dart": "Dart", ".css": "CSS", ".html": "HTML", ".sh": "Shell", ".c": "C",
            ".cpp": "C++", ".cs": "C#", ".rb": "Ruby", ".sql": "SQL"}
IGNORES = re.compile(r"(^|/)(vendor|node_modules|dist|build|third_party)/|\.min\.")
FICHIERS_MAX, OCTETS_MAX = 5000, 1 << 20
GRAND = 800               # lignes


async def lancer(*commande, cwd, delai=20):
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C.UTF-8",
           "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    p = await asyncio.create_subprocess_exec(*commande, cwd=cwd, env=env, stdin=asyncio.subprocess.DEVNULL,
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        async with asyncio.timeout(delai):
            sortie, erreur = await p.communicate()
    except TimeoutError:
        p.kill()
        await p.wait()
        raise ActionErreur(f"{commande[0]} : délai dépassé.") from None
    if p.returncode:
        raise ActionErreur(f"{commande[0]} : {erreur.decode(errors='replace').strip()[:200] or 'échec'}")
    return sortie.decode(errors="replace")


def est_depot(cwd):
    return (Path(cwd) / ".git").exists()


async def etat(cwd):
    """Branche, avance et retard sur le dépôt distant connu, fichiers modifiés."""
    e = {"branche": "", "a_pousser": 0, "a_recuperer": 0, "modifies": 0, "nouveaux": 0, "conflits": 0}
    fichiers = []
    for ligne in (await lancer("git", "status", "--porcelain=v2", "--branch", cwd=cwd)).splitlines():
        if ligne.startswith("# branch.head "):
            e["branche"] = ligne[14:]
        elif ligne.startswith("# branch.ab "):
            plus, moins = ligne[12:].split()
            e["a_pousser"], e["a_recuperer"] = int(plus), -int(moins)
        elif ligne[:1] in "12u?":
            e[{"?": "nouveaux", "u": "conflits"}.get(ligne[0], "modifies")] += 1
            n = {"1": 8, "2": 9, "u": 10, "?": 1}[ligne[0]]
            fichiers.append(ligne.split(" ", n)[-1].split("\t")[0])
    return e, fichiers


async def commits(cwd, n=8):
    try:
        brut = await lancer("git", "log", f"-{n}", "--format=%h%x09%cr%x09%s", cwd=cwd)
    except ActionErreur:
        return []                       # dépôt sans commit
    return [dict(zip(("id", "quand", "titre"), x.split("\t", 2))) for x in brut.splitlines()]


def _mesurer(cwd, noms):
    langages, grands, reperes, taches = {}, [], 0, 0
    code = [n for n in noms if not IGNORES.search(n)]
    for nom in code[:FICHIERS_MAX]:
        chemin = Path(cwd) / nom
        if nom == "ROADMAP.md":
            try:
                taches = len(re.findall(r"^\s*- \[ \]", chemin.read_text(errors="replace"), re.M))
            except OSError:
                pass
        langage = LANGAGES.get(chemin.suffix.lower())
        try:
            if langage is None or chemin.is_symlink() or chemin.stat().st_size > OCTETS_MAX:
                continue
            brut = chemin.read_bytes()
        except OSError:
            continue
        lignes = brut.count(b"\n") + 1
        langages[langage] = langages.get(langage, 0) + lignes
        reperes += len(re.findall(rb"\b(?:TODO|FIXME|XXX|HACK)\b", brut))
        if lignes > GRAND:
            grands.append((lignes, nom))
    grands.sort(reverse=True)
    return {"fichiers": len(noms), "lignes_par_langage": dict(sorted(langages.items(), key=lambda x: -x[1])[:6]),
            "todo_fixme": reperes, "fichiers_de_plus_de_800_lignes": len(grands),
            "plus_gros_fichiers": [f"{n} ({nb} lignes)" for nb, n in grands[:5]],
            "fichiers_de_tests": sum(bool(re.search(r"(^|[/_.])(tests?|spec)([/_.]|$)", n, re.I)) for n in code),
            "taches_ouvertes_roadmap": taches,
            "manquent": [n for n in ("README.md", "CHANGELOG.md", "ROADMAP.md", ".gitignore") if n not in noms],
            "fichiers_sensibles_suivis": [n for n in noms if re.search(
                r"(^|/)(\.env(\.(?!example|sample|dist)[\w.]+)?|id_rsa|id_ed25519|credentials\.json)$|\.(pem|p12|keystore|jks)$",
                n)][:10]}


async def mesures(cwd):
    noms = [n for n in (await lancer("git", "ls-files", "-z", cwd=cwd)).split("\0") if n]
    r = await asyncio.to_thread(_mesurer, cwd, noms)
    try:
        r["commits_30_jours"] = int(await lancer("git", "rev-list", "--count", "--since=30.days", "HEAD", cwd=cwd))
        r["dernier_tag"] = (await lancer("git", "describe", "--tags", "--abbrev=0", cwd=cwd)).strip()
    except ActionErreur:
        pass                            # ni commit ni tag
    return r


async def github(cwd):
    url = (await lancer("git", "remote", "get-url", "origin", cwd=cwd)).strip()
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?$", url)
    if not m:
        raise ActionErreur("Ce projet n'est pas sur GitHub.")

    async def gh(*a):
        try:
            return json.loads(await lancer("gh", *a, "-R", m[1], cwd=cwd, delai=25))
        except (ActionErreur, ValueError) as e:
            return {"erreur": str(e)[:200]}
    prs, runs, issues, releases = await asyncio.gather(
        gh("pr", "list", "-L", "10", "--json", "number,title,isDraft,headRefName"),
        gh("run", "list", "-L", "5", "--json", "workflowName,headBranch,status,conclusion,createdAt"),
        gh("issue", "list", "-L", "10", "--json", "number,title"),
        gh("release", "list", "-L", "1", "--json", "tagName,publishedAt"))
    return {"depot": m[1], "demandes_de_fusion": prs, "verifications": runs, "tickets": issues,
            "derniere_release": releases}


class Cache:
    """Liste des projets, gardée une minute : le pont la relit sur le disque à chaque appel."""

    def __init__(self, appeler, horloge=time.monotonic):
        self.appeler, self.horloge, self.a, self.liste = appeler, horloge, None, []

    async def projets(self):
        if self.a is None or self.horloge() - self.a > 60:
            tous = (await self.appeler("jarvis.projects")).get("projects") or []
            self.liste = [p for p in tous if est_depot(p["cwd"])]
            self.a = self.horloge()
        return self.liste
