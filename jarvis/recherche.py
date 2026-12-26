"""Recherche sur internet, à part de la conversation.

`googleSearch` branché sur la conversation a son propre quota gratuit : une fois vide, Gemini ferme
toute la conversation (code 1011) et Jarvis devient muet. Ici, seule la recherche échoue. Le quota
des modèles 3 et suivants est commun ; celui de la voix 2.5 est séparé et sert de secours.
"""
import asyncio
import json

import aiohttp

from . import gemini
from .erreurs import ActionErreur

ECRIT = "gemini-3.5-flash-lite"
VOCAL = "gemini-2.5-flash-native-audio-latest"
URL_VOCAL = ("wss://generativelanguage.googleapis.com/ws/"
             "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent")
CONSIGNE = ("Cherche toujours sur internet avant de répondre. Réponds en français, en trois phrases au plus, "
            "avec les chiffres et les dates. Si tu ne trouves pas, dis-le.")
DELAI = 20
MAX_TEXTE = 1500


def _sources(meta):
    vues = {}
    for x in (meta or {}).get("groundingChunks") or []:
        w = x.get("web") or {}
        if w.get("title"):
            vues.setdefault(w["title"][:80], w.get("uri", ""))
    return vues


async def _par_ecrit(session, cle, question):
    corps = {"systemInstruction": {"parts": [{"text": CONSIGNE}]}, "tools": [{"googleSearch": {}}],
             "contents": [{"role": "user", "parts": [{"text": question}]}]}
    async with session.post(f"{gemini.API}models/{ECRIT}:generateContent", json=corps,
                            headers={"x-goog-api-key": cle}) as r:
        if r.status != 200:
            return "", {}
        c = ((await r.json(content_type=None)).get("candidates") or [{}])[0]
    texte = "".join(p.get("text", "") for p in (c.get("content") or {}).get("parts") or [])
    return texte.strip(), _sources(c.get("groundingMetadata"))


async def _par_la_voix(session, cle, question):
    texte, sources = "", {}
    async with session.ws_connect(URL_VOCAL, headers={"x-goog-api-key": cle}) as ws:
        await ws.send_json({"setup": {
            "model": f"models/{VOCAL}", "generationConfig": {"responseModalities": ["AUDIO"]},
            "outputAudioTranscription": {}, "tools": [{"googleSearch": {}}],
            "systemInstruction": {"parts": [{"text": CONSIGNE}]}}})
        async for m in ws:
            if m.type not in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
                break
            d = json.loads(m.data)
            if "setupComplete" in d:
                await ws.send_json({"clientContent": {"turnComplete": True, "turns": [
                    {"role": "user", "parts": [{"text": question}]}]}})
            c = d.get("serverContent") or {}
            texte += (c.get("outputTranscription") or {}).get("text", "")
            sources.update(_sources(c.get("groundingMetadata")))
            # `turnComplete` attend la durée de la lecture à voix haute : la réponse est déjà là
            if c.get("generationComplete") or c.get("turnComplete"):
                return texte.strip(), sources
    return "", {}                                # coupée en route : une moitié de réponse tromperait


async def chercher(chemin_cle, question, voies=(_par_ecrit, _par_la_voix)):
    """(réponse, {titre: adresse}) ; `ActionErreur` si aucune voie ne répond."""
    try:
        cle = gemini.lire_cle(chemin_cle)
    except gemini.GeminiErreur as e:
        raise ActionErreur(str(e)) from None
    async with aiohttp.ClientSession() as session:
        for voie in voies:
            try:
                texte, sources = await asyncio.wait_for(voie(session, cle, question[:500]), DELAI)
            except (aiohttp.ClientError, TimeoutError, ValueError):
                continue
            if texte:
                return texte[:MAX_TEXTE], sources
    raise ActionErreur("Recherche internet indisponible (quota gratuit de Google épuisé ou réseau). "
                       "Dis-le, et précise que ce que tu sais peut dater.")
