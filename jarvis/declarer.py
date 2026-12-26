"""Déclaration d'un outil pour Gemini."""


def outil(nom, description, proprietes=None, requis=()):
    d = {"name": nom, "description": description}
    if proprietes:
        d["parameters"] = {"type": "OBJECT",
                           "properties": {k: {"type": "STRING", "description": v}
                                          for k, v in proprietes.items()},
                           "required": list(requis)}
    return d
