"""Serveur web, derrière nginx et Portier (il n'écoute que sur 127.0.0.1)."""
import logging
from pathlib import Path

from aiohttp import web

from . import __version__, config, gemini
from .outils import DECLARATIONS, Memoire, Outils

WEB = Path(__file__).resolve().parent.parent / "web"
CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; "
       "connect-src 'self' wss://generativelanguage.googleapis.com; img-src 'self' data:; "
       "style-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")


def mise_en_route(cfg, memoire):
    """Le message `setup` de Gemini Live ; le navigateur y ajoute le modèle et l'heure."""
    faits = memoire.lire()
    consigne = config.CONSIGNE.format(
        nom=cfg["nom"],
        memoire="Ce que tu sais de lui :\n- " + "\n- ".join(faits) if faits else "")
    return {
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"languageCode": cfg["langue"],
                             "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": cfg["voix"]}}},
        },
        "systemInstruction": {"parts": [{"text": consigne}]},
        "tools": [{"functionDeclarations": DECLARATIONS}, {"googleSearch": {}}],
        "inputAudioTranscription": {},
        "outputAudioTranscription": {},
        "contextWindowCompression": {"slidingWindow": {}},
        "sessionResumption": {},
    }


@web.middleware
async def protection(request, handler):
    # Un autre site ne peut pas poser cet en-tête sans pré-vérification CORS, que rien n'accorde.
    if request.method == "POST" and request.headers.get("X-Jarvis") != "1":
        raise web.HTTPForbidden(text="Requête refusée.")
    reponse = await handler(request)
    reponse.headers["Content-Security-Policy"] = CSP
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Referrer-Policy"] = "no-referrer"
    reponse.headers.setdefault("Cache-Control", "no-cache")
    return reponse


async def _corps(request):
    try:
        data = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text="JSON attendu.") from None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text="Objet attendu.")
    return data


def application(cfg, outils=None, jeton=gemini.jeton):
    memoire = Memoire(cfg["memoire"])
    outils = outils or Outils(memoire)

    async def session(_request):
        try:
            t = await jeton(cfg["cle"])
        except gemini.GeminiErreur as e:
            return web.json_response({"erreur": str(e)}, status=502)
        return web.json_response({"jeton": t, "modeles": cfg["modeles"],
                                  "silence_s": cfg["silence_s"], "version": __version__,
                                  "setup": mise_en_route(cfg, memoire)},
                                 headers={"Cache-Control": "no-store"})

    async def outil(request):
        d = await _corps(request)
        args = d.get("args") if isinstance(d.get("args"), dict) else {}
        return web.json_response(await outils.executer(str(d.get("nom", "")), args))

    async def confirmer(request):
        d = await _corps(request)
        return web.json_response(await outils.confirmer(str(d.get("id", "")),
                                                        d.get("accepte") is True))

    async def accueil(_request):
        return web.FileResponse(WEB / "index.html")

    app = web.Application(middlewares=[protection], client_max_size=64 * 1024)
    app.router.add_post("/api/session", session)
    app.router.add_post("/api/outil", outil)
    app.router.add_post("/api/confirmer", confirmer)
    app.router.add_get("/", accueil)
    app.router.add_static("/", WEB)
    return app


def lancer():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = config.charger()
    web.run_app(application(cfg), host="127.0.0.1", port=cfg["port"], access_log=None)
