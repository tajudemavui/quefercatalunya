"""Connectors d'entitats culturals (federacions i xarxes). Revisió legal: 2026-11-18 (fonts_no_aptes.xlsx).

- XTAC i SomSardana: sense avís legal (criteri del projecte: es poden llegir; cal revisar-ho a mà abans de publicar).
- Joventuts Musicals de Catalunya: l'avís autoritza l'ús no comercial citant-la i enllaçant-ne la portada.
  És a FONTS_NO_COMERCIALS (recull.py): s'ha de treure si la web té ús comercial.
"""
from __future__ import annotations

import re
import urllib.parse
from datetime import date, timedelta

from comu import avui, descarrega, hora_de, net, normal

MESOS = {"gen": 1, "feb": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "ag": 8,
         "set": 9, "oct": 10, "nov": 11, "des": 12}


def _text(url: str) -> str:
    return descarrega(url, timeout=40).decode("utf-8", "replace")


def _mes(abreviat: str) -> int | None:
    a = normal(abreviat)
    for k in sorted(MESOS, key=len, reverse=True):
        if a.startswith(k):
            return MESOS[k]
    return None


# ---------- XTAC: Xarxa de Teatres d'Ateneus de Catalunya ----------

XTAC = "https://xtac.ateneus.cat"
TIPUS_XTAC = {"teatre": "Espectacle", "dansa": "Espectacle", "musica": "Concert", "circ": "Espectacle"}


def xtac(desde, fins):
    """La pàgina «Activitats XTAC» porta les dades de cada funció en atributs (data-city, data-start…)."""
    html_ = _text(f"{XTAC}/activitats-xtac/")
    for bloc in re.findall(r'<div class="af-col[^"]*"\s+data-title=.*?(?=<div class="af-col|\Z)', html_, re.S):
        atr = dict(re.findall(r'data-(\w+)="([^"]*)"', bloc[:600]))
        titol = re.search(r'card-title[^"]*">(.*?)</div>', bloc, re.S)
        enllac = re.search(r"href=['\"](/activitat\?activitat_id=\d+)['\"]", bloc)
        hora = re.search(r"A les (\d{1,2}:\d{2})", net(bloc))
        entitat = re.search(r'agenda-title-entity-site">(.*?)</div>', bloc, re.S)
        etiqueta = re.search(r'card-label__text">(.*?)</span>', bloc, re.S)
        inici, fi = atr.get("start"), atr.get("end") or atr.get("start")
        if not titol or not inici:
            continue
        categoria = normal(net(etiqueta[1]) if etiqueta else atr.get("category", ""))
        yield {
            "titol": net(titol[1]), "etiquetes": categoria, "descripcio": "",
            "tipus": TIPUS_XTAC.get(categoria, ""),
            "inici": date.fromisoformat(inici), "fi": date.fromisoformat(fi),
            "hora": hora[1] if hora else "", "lloc": net(entitat[1]) if entitat else "", "adreca": "",
            "municipi": net(re.search(r'city-container">(.*?)</div>', bloc, re.S)[1]) if "city-container" in bloc else atr.get("city", ""),
            "lat": None, "lon": None,
            "url": XTAC + enllac[1] if enllac else f"{XTAC}/activitats-xtac/",
        }


# ---------- SomSardana: Confederació Sardanista de Catalunya ----------

SOMSARDANA = "https://somsardana.cat/sardanisme/agenda"


def _fitxa_sardana(tros: str):
    """Camps d'una fitxa, en l'ordre dels paràgrafs: dia de la setmana, dia, «Nov. 2026», hora, títol, cobla, lloc - MUNICIPI."""
    tipus = re.search(r'capitalize text-white[^"]*">([^<]+)</div>', tros)
    ps = [net(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", tros, re.S)]
    ps = [p for p in ps if p]
    if len(ps) < 5 or not tipus:
        return None
    dia = next((p for p in ps[:3] if re.fullmatch(r"\d{1,2}", p)), None)
    mes_any = next((p for p in ps[:4] if re.fullmatch(r"\w+\.? \d{4}", p)), None)
    hora = next((re.search(r"\d{1,2}:\d{2}", p)[0] for p in ps[:5] if re.search(r"\d{1,2}:\d{2}", p)), "")
    resta = [p for p in ps if p not in (dia, mes_any) and not re.fullmatch(r"\w{1,3}\.|[\d:, ]+h?", p)]
    lloc_mun = next((p for p in reversed(resta) if " - " in p), None)
    cobla = next((p for p in resta if re.match(r"Cobles?:", p)), "")
    titols = [p for p in resta if p not in (lloc_mun, cobla)]
    if not (dia and mes_any and lloc_mun and titols):
        return None
    lloc, _, municipi = lloc_mun.rpartition(" - ")
    postal = re.search(r"\b\d{5}\s+(.+)$", municipi)  # alguna fitxa hi posa l'adreça sencera
    if postal:
        municipi = postal[1]
    return net(tipus[1]), dia, mes_any, hora, titols[0], cobla, lloc, municipi


def somsardana(desde, fins):
    """L'agenda es consulta per setmanes: cada consulta torna com a màxim unes 50 activitats."""
    vistes = set()
    dia = max(desde, avui())
    final = min(fins, avui() + timedelta(days=60))
    while dia <= final:
        fi_tram = min(dia + timedelta(days=6), final)
        html_ = _text(f"{SOMSARDANA}?dateFrom={dia.isoformat()}&dateTo={fi_tram.isoformat()}")
        trossos = re.split(r'(?=<a\b[^>]*href="(?:https://somsardana\.cat)?/sardanisme/agenda/\d+")', html_)
        for tros in trossos:
            ident = re.match(r'<a\b[^>]*href="(?:https://somsardana\.cat)?/sardanisme/agenda/(\d+)"', tros)
            if not ident or ident[1] in vistes:
                continue
            camps = _fitxa_sardana(tros)
            if not camps:
                continue
            vistes.add(ident[1])
            tipus_acte, d, mes_any, hora, titol, cobla, lloc, municipi = camps
            mes, any_ = mes_any.split(" ")
            mes_n = _mes(mes)
            if not mes_n:
                continue
            try:
                data = date(int(any_), mes_n, int(d))
            except ValueError:
                continue
            tipus_acte = tipus_acte.strip().capitalize()
            if not re.search(r"sardan|aplec|ballada|cobla", normal(titol)):
                titol = f"{tipus_acte} de sardanes: {titol}"
            yield {
                "titol": titol, "etiquetes": "sardanes cultura popular", "descripcio": cobla,
                "tipus": "Concert" if tipus_acte == "Concert" else "Cultura popular",
                "inici": data, "fi": data, "hora": hora or "", "lloc": lloc[:120], "adreca": "",
                "municipi": municipi.strip(), "lat": None, "lon": None,
                "url": f"{SOMSARDANA}/{ident[1]}",
            }
        dia = fi_tram + timedelta(days=1)


# ---------- Joventuts Musicals de Catalunya (només ús no comercial) ----------

JM = "https://federacio.joventutsmusicals.cat/ca/"
RE_CONCERT_JM = re.compile(r"(\d{2})/(\d{2})/(\d{2})\s+(\d{1,2}:\d{2})\s*h\s+(.+?)\s+–\s+(?:-->\s*)?(.+?)\s+-->")


def joventuts_musicals(desde, fins):
    """L'agenda llista les gires; cada fitxa té els concerts amb data, hora, població i sala."""
    agenda = _text(JM + "agenda.html")
    gires = {}
    for url, titol in re.findall(r'<a class="imatge" href="([^"]*/programas/c/\d+-[^"]+\.html)" title="([^"]+)"', agenda):
        gires.setdefault(urllib.parse.urljoin(JM, url), net(titol))
    for url, titol in gires.items():
        try:
            fitxa = net(re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", _text(url)))
        except Exception:
            continue
        concerts = fitxa[fitxa.find(" Concerts "):] if " Concerts " in fitxa else fitxa
        for d, m, a, hora, poble, sala in RE_CONCERT_JM.findall(concerts):
            try:
                data = date(2000 + int(a), int(m), int(d))
            except ValueError:
                continue
            yield {
                "titol": titol, "etiquetes": "musica concerts", "descripcio": "", "tipus": "Concert",
                "inici": data, "fi": data, "hora": hora_de(hora), "lloc": sala.strip(" -")[:120], "adreca": "",
                "municipi": poble.strip(), "lat": None, "lon": None, "url": url,
            }
