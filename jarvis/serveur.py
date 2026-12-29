"""Serveur web, derrière nginx et Portier.

Il n'écoute que sur une socket Unix (`/run/jarvis/jarvis.sock`, 660, groupe de nginx) : aucun autre
compte de la machine ne peut lui parler sans passer par Portier. Le pont CCS du même utilisateur
s'en sert aussi (`jarvis.live`, applis du téléphone).
"""
import asyncio
import contextlib
import logging
import os
import time
from pathlib import Path

from aiohttp import web

from . import __version__, ccs, config, courriel, gemini
from .agenda import AgendaErreur, telecharger
from .annonces import Annonces
from .bilan import Bilan
from .brief import Brief, BriefErreur
from .comptes import CompteErreur, Comptes
from .courriel import CourrielErreur
from .erreurs import ActionErreur
from .guet import Guet
from .machines import Machines
from .messages import Messages
from .echanges import Echanges
from .quotidien import Listes
from .outils import DECLARATIONS, Memoire, Outils
from .passerelle import Passerelle
from .rappels import Rappels
from .routines import Routines
from .suivi import MODES, Suivi
from .veille import SUJETS, Veille
from .voix import Voix

ANNONCES = web.AppKey("annonces", Annonces)
CADRE = web.AppKey("cadre", str)          # seul site autorisé à afficher la page dans un cadre
FRAICHEUR_ACCUEIL = 120                   # secondes : brief de l'accueil de CCS
WEB = Path(__file__).resolve().parent.parent / "web"
CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; "
       "connect-src 'self' wss://generativelanguage.googleapis.com; img-src 'self' data:; media-src 'self' https:; "
       "style-src 'self'; base-uri 'none'; frame-ancestors {cadre}; form-action 'none'")


def mise_en_route(cfg, memoire, voix):
    """Le message `setup` de Gemini Live ; le navigateur y ajoute le modèle et l'heure."""
    faits = memoire.lire()
    consigne = config.CONSIGNE.format(
        nom=cfg["nom"],
        memoire="Ce que tu sais de lui :\n- " + "\n- ".join(faits) if faits else "")
    return {
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"languageCode": cfg["langue"],
                             "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voix}}},
        },
        "systemInstruction": {"parts": [{"text": consigne}]},
        "tools": [{"functionDeclarations": DECLARATIONS}],
        "inputAudioTranscription": {},
        "outputAudioTranscription": {},
        "contextWindowCompression": {"slidingWindow": {}},
        "sessionResumption": {},
    }


# bouton → méthode du pont et paramètres permis
PILOTE = {
    "lire": ("jarvis.last", ()), "ecrire": ("jarvis.message", ("text",)),
    "interrompre": ("jarvis.interrupt", ()), "arreter": ("jarvis.stop_session", ()),
    "repondre": ("jarvis.answer", ("request_id", "decision", "answers")),
    "agent": ("jarvis.agent", ("tool_id",)), "arreter_agent": ("jarvis.stop_subagent", ("tool_id",)),
}


@web.middleware
async def protection(request, handler):
    # Un autre site ne peut pas poser cet en-tête sans pré-vérification CORS, que rien n'accorde.
    if request.method == "POST" and request.headers.get("X-Jarvis") != "1":
        raise web.HTTPForbidden(text="Requête refusée.")
    reponse = await handler(request)
    reponse.headers["Content-Security-Policy"] = CSP.format(cadre=request.app[CADRE])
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


async def diffuser(annonce):
    """Prévient les applis CCS (événement `jarvis.annonce`), même sans page Jarvis ouverte."""
    try:
        await ccs.appeler("jarvis.announce", id=annonce["id"], titre=annonce["titre"],
                          texte=annonce["texte"])
    except ccs.CcsErreur as e:
        logging.warning("annonce non diffusée : %s", e)


def application(cfg, outils=None, jeton=gemini.jeton, diffuser=diffuser, passerelle=None, machines=None):
    memoire = Memoire(cfg["memoire"])
    annonces = Annonces(diffuser)
    echanges = Echanges(cfg["echanges"], cfg["fuseau"])
    rappels = Rappels(cfg["rappels"], annonces, cfg["fuseau"])
    suivi = Suivi(annonces, cfg["suivi"])
    passerelle = passerelle or Passerelle(suivi)
    machines = machines or Machines(lambda: passerelle.reseau.get("machines") or (), charges=passerelle.charges)
    guet = Guet(machines, annonces, cfg["machines"], cfg["machines_muettes"], cfg["fuseau"])
    comptes = Comptes(cfg["comptes"])
    messages, voix = Messages(), Voix(cfg["choix_voix"], cfg["voix"])
    brief = Brief(cfg["brief"], comptes, suivi=suivi, passerelle=passerelle, rappels=rappels,
                  annonces=annonces, fuseau=cfg["fuseau"], messages=messages, nom=cfg["nom"])
    bilan = Bilan(cfg["bilan"], comptes, agenda=brief.agenda, suivi=suivi, passerelle=passerelle, rappels=rappels,
                  annonces=annonces, fuseau=cfg["fuseau"])
    veille = Veille(annonces, cfg["veille"], fuseau=cfg["fuseau"], ignores=cfg["sites_ignores"])
    routines = Routines(cfg["routines"])
    outils = outils or Outils(memoire, rappels=rappels, suivi=suivi, comptes=comptes,
                              agenda=brief.agenda, fuseau=cfg["fuseau"], passerelle=passerelle, brief=brief,
                              machines=machines, guet=guet, bilan=bilan, veille=veille, routines=routines,
                              annonces=annonces, messages=messages, voix=voix, cle=cfg["cle"])

    outils.echanges, outils.nom = echanges, cfg["nom"]
    listes = outils.listes = Listes(cfg["listes"])

    async def fond(_app):
        taches = [asyncio.create_task(rappels.tourner()), asyncio.create_task(passerelle.tourner()),
                  asyncio.create_task(brief.tourner()), asyncio.create_task(machines.tourner()),
                  asyncio.create_task(guet.tourner()), asyncio.create_task(bilan.tourner()),
                  asyncio.create_task(veille.tourner())]
        yield
        for t in taches:
            t.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await t

    async def session(_request):
        try:
            t = await jeton(cfg["cle"])
        except gemini.GeminiErreur as e:
            return web.json_response({"erreur": str(e)}, status=502)
        return web.json_response({"jeton": t, "modeles": cfg["modeles"],
                                  "silence_s": cfg["silence_s"], "version": __version__,
                                  "voix": voix.nom,
                                  "setup": mise_en_route(cfg, memoire, voix.nom)},
                                 headers={"Cache-Control": "no-store"})

    async def contexte(_request):
        """Le fil des derniers échanges, demandé à chaque ouverture : toujours à jour, quel que soit
        l'appareil, même quand le jeton a été préparé d'avance."""
        texte, externe = echanges.reprise(cfg["nom"])
        if externe:
            outils._se_mefier()
        return web.json_response({"texte": texte})

    async def echange(request):
        d = await _corps(request)
        echanges.ajouter(d.get("moi"), d.get("jarvis"), externe=outils._mefiant(), discret=outils.discret)
        outils.discret = False
        return web.json_response({})

    async def outil(request):
        d = await _corps(request)
        args = d.get("args") if isinstance(d.get("args"), dict) else {}
        return web.json_response(await outils.executer(str(d.get("nom", "")), args))

    async def confirmer(request):
        d = await _corps(request)
        return web.json_response(await outils.confirmer(str(d.get("id", "")),
                                                        d.get("accepte") is True))

    async def suite(request):
        d = await _corps(request)
        n = d.get("n") if isinstance(d.get("n"), int) else 0
        return web.json_response(await annonces.apres(str(d.get("serie", "")), n))

    async def prendre(request):
        d = await _corps(request)
        return web.json_response({"parle": annonces.prendre(str(d.get("id", "")))})

    async def sessions(request):
        v = (await _corps(request)).get("v")
        return web.json_response(await passerelle.apres(v))

    async def suivre_machines(request):
        d = await _corps(request)
        if isinstance(d.get("annoncer"), bool):
            guet.regler(d["annoncer"])
            return web.json_response({"annoncer": guet.actif})
        return web.json_response({**await machines.apres(d.get("v")), "annoncer": guet.actif})

    async def piloter(request):
        """Boutons du panneau des sessions : un geste de l'utilisateur, jamais un choix du modèle."""
        d = await _corps(request)
        methode, permis = PILOTE.get(d.get("action"), (None, ()))
        try:
            if d.get("action") == "mode" and d.get("mode") in MODES:
                suivi.regler(d["mode"])
                await passerelle.signaler()
                return web.json_response({})
            if methode is None or not isinstance(d.get("session"), str):
                raise ccs.CcsErreur("Action inconnue.")
            params = {k: d[k] for k in (*permis, "session", "machine") if d.get(k) not in (None, "")}
            if d["action"] in ("arreter", "arreter_agent"):
                params["confirme"] = True          # la page a déjà demandé
            r = await ccs.appeler(methode, **params)
        except ccs.CcsErreur as e:
            return web.json_response({"erreur": str(e)}, status=400)
        passerelle.reveil.set()
        return web.json_response({"texte": r.get("text", ""), "journal": r.get("log") or [],
                                  "nom": r.get("name", "")})

    async def lister_comptes(_request):
        return web.json_response({"comptes": comptes.vue()})

    async def ajouter_compte(request):
        """Essaie le compte avant de le garder."""
        try:
            d = await _corps(request)
            c = comptes.preparer(d)
            if c["type"] == "agenda":
                if "mdp" in c:
                    c = await brief.agenda.caldav.relier(c, c["url"], str(d.get("calendrier", "")).strip())
                else:
                    await telecharger(c["url"])
            else:
                await asyncio.to_thread(courriel.essayer, c)
        except (CompteErreur, CourrielErreur, AgendaErreur) as e:
            return web.json_response({"erreur": str(e)}, status=400)
        comptes.ajouter(c)
        return web.json_response({"comptes": comptes.vue()})

    async def retirer_compte(request):
        comptes.retirer(str((await _corps(request)).get("id", "")))
        return web.json_response({"comptes": comptes.vue()})

    async def regler_brief(request):
        """Brief du matin et bilan du soir (`quoi`). Sans réglage dans la demande : l'état actuel."""
        d = await _corps(request)
        quoi = bilan if d.pop("quoi", "") == "bilan" else brief
        try:
            return web.json_response(quoi.regler(d.get("actif"), d.get("heure")) if d else quoi.vue())
        except BriefErreur as e:
            return web.json_response({"erreur": str(e)}, status=400)

    lu = {"a": -FRAICHEUR_ACCUEIL, "brief": None}
    lecture = asyncio.Lock()

    async def page_accueil(request):
        """Le brief pour l'accueil de CCS, à l'écran seulement : rien ne passe par le modèle. Gardé
        2 min (relire les boîtes à chaque ouverture serait lent) ; `frais` : relire maintenant."""
        frais = (await _corps(request)).get("frais") is True
        async with lecture:
            age = time.monotonic() - lu["a"]
            if age >= (10 if frais else FRAICHEUR_ACCUEIL) or lu["brief"] is None:
                lu["brief"], lu["a"] = await brief.rassembler(), time.monotonic()
        return web.json_response(lu["brief"])

    async def recevoir_messages(request):
        """Notifications de messages lues par l'appli Android, à la demande de l'utilisateur."""
        messages.recevoir(await _corps(request))
        return web.json_response({})

    async def etat_messages(_request):
        return web.json_response(messages.vue())

    async def choisir_voix(request):
        """Sans `voix` dans la demande : la liste et le choix actuel."""
        nom = (await _corps(request)).get("voix")
        try:
            if isinstance(nom, str):
                voix.choisir(nom)
        except ActionErreur as e:
            return web.json_response({"erreur": str(e)}, status=400)
        return web.json_response(voix.vue())

    async def regler_veille(request):
        d = await _corps(request)
        if d.get("sujet") in SUJETS and isinstance(d.get("actif"), bool):
            veille.regler(d["sujet"], d["actif"])
        return web.json_response(veille.vue())

    async def souvenirs(request):
        """Ce que Jarvis garde : faits, rappels, routines, échanges. `effacer` retire exactement celui qui est montré."""
        d = await _corps(request)
        quoi, ident = d.get("effacer"), str(d.get("id", ""))
        if quoi == "faits":
            memoire.retirer(ident)
        elif quoi == "rappels":
            rappels.retirer(ident)
        elif quoi == "routines":
            routines.effacer(ident)
        elif quoi == "echanges":
            echanges.effacer() if ident == "tout" else echanges.retirer(ident)
        elif quoi == "listes" and listes.trouver(ident):
            listes.retirer(ident, "tout")
        return web.json_response({
            "echanges": [{"id": x["id"], "texte": echanges.dire(x, cfg["nom"]).replace(" Toi : ", " Jarvis : ", 1)}
                         for x in reversed(echanges.lire()[-100:])],
            "listes": [{"id": n, "nom": n, "texte": ", ".join(e)} for n, e in listes.lire().items()],
            "faits": [{"id": f, "texte": f} for f in memoire.lire()],
            "rappels": [{"id": r["id"], **rappels.vue(r)} for r in rappels.liste],
            "routines": [{"id": n, "nom": n, "texte": t} for n, t in routines.lire().items()]})

    async def image(_request):
        """La page va montrer une image au modèle : son contenu peut venir de n'importe qui."""
        outils._se_mefier()
        return web.json_response({})

    async def accueil(_request):
        return web.FileResponse(WEB / "index.html")

    app = web.Application(middlewares=[protection], client_max_size=256 * 1024)
    app.router.add_post("/api/session", session)
    app.router.add_post("/api/outil", outil)
    app.router.add_post("/api/contexte", contexte)
    app.router.add_post("/api/echange", echange)
    app.router.add_post("/api/confirmer", confirmer)
    app.router.add_post("/api/annonces", suite)
    app.router.add_post("/api/prendre", prendre)
    app.router.add_post("/api/sessions", sessions)
    app.router.add_post("/api/machines", suivre_machines)
    app.router.add_post("/api/piloter", piloter)
    app.router.add_post("/api/comptes", lister_comptes)
    app.router.add_post("/api/comptes/ajouter", ajouter_compte)
    app.router.add_post("/api/comptes/retirer", retirer_compte)
    app.router.add_post("/api/brief", regler_brief)
    app.router.add_post("/api/accueil", page_accueil)
    app.router.add_post("/api/veille", regler_veille)
    app.router.add_post("/api/messages", recevoir_messages)
    app.router.add_post("/api/messages/etat", etat_messages)
    app.router.add_post("/api/voix", choisir_voix)
    app.router.add_post("/api/souvenirs", souvenirs)
    app.router.add_post("/api/image", image)
    app.router.add_get("/", accueil)
    app.router.add_static("/", WEB)
    app.cleanup_ctx.append(fond)
    app[ANNONCES] = annonces
    app[CADRE] = cfg["cadre"]
    return app


async def ecouter(cfg):
    runner = web.AppRunner(application(cfg), access_log=None, shutdown_timeout=3)
    await runner.setup()
    if cfg["port"]:
        await web.TCPSite(runner, "127.0.0.1", cfg["port"]).start()
    else:
        ancien = os.umask(0o117)               # 660 dès la création
        try:
            await web.UnixSite(runner, cfg["socket"]).start()
        finally:
            os.umask(ancien)
    return runner


def lancer():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = config.charger()

    async def principal():
        import signal
        fin = asyncio.Event()
        for s in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_running_loop().add_signal_handler(s, fin.set)
        runner = await ecouter(cfg)
        await fin.wait()
        await runner.cleanup()

    asyncio.run(principal())
