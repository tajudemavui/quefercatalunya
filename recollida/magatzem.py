"""Les dues bases de dades del projecte.

GLOBAL (dades/global/activitats_global.json.xz)
    Ho guarda tot: activitats passades, presents i futures, comprimit al màxim.
    Una activitat no se n'esborra mai. La web no la fa servir.

ACTIVA (dades/activitats.json)
    La que llegeix la web. Es regenera cada dia a partir de la global, sense les dates
    passades i només amb el que cau dins de la finestra de DIES_ACTIVA. Així, una activitat
    recollida amb mesos d'antelació s'activa sola quan li toca.
"""
from __future__ import annotations

import json
import lzma
from pathlib import Path

GLOBAL = Path(__file__).resolve().parent.parent / "dades" / "global" / "activitats_global.json.xz"
DIES_ACTIVA = 45

# Si una font retorna menys d'aquesta fracció del que tenia previst, es considera una
# fallada de la font i no es marca res com a retirat.
FRACCIO_MINIMA = 0.5


def carrega(ruta: Path = GLOBAL) -> dict[str, dict]:
    if not ruta.exists():
        return {}
    return {a["id"]: a for a in json.loads(lzma.decompress(ruta.read_bytes()))}


def desa(activitats: dict[str, dict], ruta: Path = GLOBAL) -> None:
    """Desa de manera determinista: si res no canvia, el fitxer resultant és idèntic."""
    ruta.parent.mkdir(exist_ok=True)
    llista = [activitats[k] for k in sorted(activitats)]
    text = json.dumps(llista, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    ruta.write_bytes(lzma.compress(text.encode("utf-8"), preset=9 | lzma.PRESET_EXTREME))


def _te_futur(a: dict, avui: str) -> bool:
    return any(s[1] >= avui for s in a["sessions"])


def fusiona(activitats: dict[str, dict], noves: list[dict], fonts_correctes: set[str],
            avui: str) -> dict[str, int]:
    """Incorpora les activitats recollides avui a la base global.

    - Una activitat nova s'hi afegeix.
    - Una de coneguda s'actualitza: les sessions passades es conserven i les futures
      passen a ser les que publica ara la font (pot haver canviat dates).
    - Una activitat futura que la font ja no publica es marca com a «retirada»: pot estar
      anul·lada. No s'esborra i torna a estar activa si reapareix. Només es fa quan la
      font ha funcionat bé avui; si ha fallat, no es toca res.
    """
    resum = {"noves": 0, "actualitzades": 0, "retirades": 0}
    ids_avui = {a["id"] for a in noves}

    previstes: dict[str, int] = {}
    for a in activitats.values():
        if _te_futur(a, avui) and not a.get("retirada"):
            previstes[a["font"]] = previstes.get(a["font"], 0) + 1
    rebudes: dict[str, int] = {}
    for a in noves:
        rebudes[a["font"]] = rebudes.get(a["font"], 0) + 1

    for nova in noves:
        antiga = activitats.get(nova["id"])
        registre = {**nova, "vist_darrer": avui}
        if antiga:
            passades = [s for s in antiga["sessions"] if s[1] < avui]
            registre["sessions"] = sorted(passades + [s for s in nova["sessions"] if s not in passades])
            registre["vist_primer"] = antiga["vist_primer"]
            resum["actualitzades"] += 1
        else:
            registre["vist_primer"] = avui
            resum["noves"] += 1
        activitats[nova["id"]] = registre

    fiables = {f for f in fonts_correctes
               if rebudes.get(f, 0) >= FRACCIO_MINIMA * previstes.get(f, 0)}
    for ident, a in activitats.items():
        if ident not in ids_avui and a["font"] in fiables and _te_futur(a, avui) and not a.get("retirada"):
            a["retirada"] = avui
            resum["retirades"] += 1
    return resum


def activa(activitats: dict[str, dict], avui: str, fins: str) -> list[dict]:
    """Activitats que ha de mostrar la web, sense sessions passades ni camps interns."""
    sortida = []
    for a in activitats.values():
        if a.get("retirada"):
            continue
        sessions = [s for s in a["sessions"] if s[1] >= avui and s[0] <= fins]
        if sessions:
            copia = {k: v for k, v in a.items() if k not in ("vist_primer", "vist_darrer")}
            copia["sessions"] = sessions
            sortida.append(copia)
    return sortida
