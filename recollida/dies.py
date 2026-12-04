"""Converteix un període («del 2 d'octubre al 29 de gener») en els dies que realment hi ha activitat.

Moltes fonts només donen la primera i l'última data d'un cicle. Si el text diu quins dies són,
es fan servir aquests dies; si no, es manté el període.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from comu import normal

MESOS = {"gener": 1, "febrer": 2, "marc": 3, "abril": 4, "maig": 5, "juny": 6, "juliol": 7, "agost": 8,
         "setembre": 9, "octubre": 10, "novembre": 11, "desembre": 12}
DIES = {"dilluns": 0, "dimarts": 1, "dimecres": 2, "dijous": 3, "divendres": 4, "dissabte": 5, "dissabtes": 5,
        "diumenge": 6, "diumenges": 6}
NOM_DIA = "|".join(sorted(DIES, key=len, reverse=True))
# Tipus continus: un període és el que toca (una exposició està oberta tots els dies d'horari).
CONTINUS = {"Exposició", "Fira", "Festa major"}
MAX_SESSIONS = 150

RE_DATA = re.compile(rf"\b(\d{{1,2}})((?:\s*,\s*\d{{1,2}})*(?:\s+i\s+\d{{1,2}})?)\s+(?:de\s+|d\s+)({'|'.join(MESOS)})\b(?:\s+(?:de\s+)?(\d{{4}}))?")
RE_RANG_DIES = re.compile(rf"\bde ({NOM_DIA}) a ({NOM_DIA})\b")
# «divendres 2 d'octubre» és una data, no una regla setmanal; «dimarts 19 30 h» sí que ho és.
RE_DIA = re.compile(rf"\b({NOM_DIA})\b(?!\s+\d{{1,2}}\s+(?:de\s+|d\s+)(?:{'|'.join(MESOS)})\b)")


def _dates_explicites(text: str, inici: date, fi: date) -> list[date]:
    sortida = set()
    for m in RE_DATA.finditer(text):
        dies = [int(m[1])] + [int(n) for n in re.findall(r"\d{1,2}", m[2] or "")]
        mes = MESOS[m[3]]
        anys = [int(m[4])] if m[4] else sorted({inici.year, fi.year})
        for dia in dies:
            for any_ in anys:
                try:
                    d = date(any_, mes, dia)
                except ValueError:
                    continue
                if inici <= d <= fi:
                    sortida.add(d)
    return sorted(sortida)


def _dies_setmana(horari: str) -> set[int]:
    dies: set[int] = set()
    for a, b in RE_RANG_DIES.findall(horari):
        i, j = DIES[a], DIES[b]
        dies.update(range(i, j + 1) if i <= j else list(range(i, 7)) + list(range(0, j + 1)))
    sense_rangs = RE_RANG_DIES.sub(" ", horari)
    dies.update(DIES[d] for d in RE_DIA.findall(sense_rangs))
    if re.search(r"\bcaps? de setmana\b", horari):
        dies.update({5, 6})
    return dies


def dies_concrets(inici: date, fi: date, tipus: str, horari: str = "", descripcio: str = "") -> list[date] | None:
    """Dies amb activitat dins del període, o None si el text no ho diu (es manté el període)."""
    if not inici or not fi or (fi - inici).days < 1 or tipus in CONTINUS:
        return None
    text = normal(f"{horari} . {descripcio}")
    explicites = _dates_explicites(text, inici, fi)
    # Les dates han de coincidir amb l'inici o el final: si no, poden ser d'inscripcions o d'una altra cosa.
    if len(explicites) >= 2 and (inici in explicites or fi in explicites):
        # L'inici i el final del cicle sempre hi són, encara que el text arribi tallat.
        return sorted(set(explicites) | {inici, fi})[:MAX_SESSIONS]
    setmana = _dies_setmana(normal(horari))
    if setmana and len(setmana) < 7:
        dies = [inici + timedelta(days=n) for n in range((fi - inici).days + 1)]
        dies = [d for d in dies if d.weekday() in setmana]
        if dies:
            return dies[:MAX_SESSIONS]
    return None
