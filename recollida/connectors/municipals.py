"""Connectors d'agendes municipals publicades en canals o pàgines públiques.

Abans d'afegir-ne un de nou cal revisar l'avís legal del web i anotar-ne el resultat a FONTS.md.
Els canals RSS només mostren una part de les activitats futures: per això aquestes fonts són
«parcials» i, si una activitat desapareix del canal, no es considera retirada (vegeu recull.py).
"""
from __future__ import annotations

import json
import re
from datetime import date

from comu import data_de, descarrega, hora_de, hora_de_text, net

MESOS = {"gener": 1, "febrer": 2, "març": 3, "abril": 4, "maig": 5, "juny": 6, "juliol": 7, "agost": 8,
         "setembre": 9, "octubre": 10, "novembre": 11, "desembre": 12}


def _text(url: str, timeout: int = 60) -> str:
    return descarrega(url, timeout=timeout).decode("utf-8", "replace")


def _data_curta(text: str) -> date | None:
    """Converteix dd/mm/aa o dd/mm/aaaa."""
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", text)
    if not m:
        return None
    any_ = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
    try:
        return date(any_, int(m[2]), int(m[1]))
    except ValueError:
        return None


def _base(municipi: str, url: str, **camps) -> dict:
    return {"titol": "", "etiquetes": "", "descripcio": "", "inici": None, "fi": None, "hora": "",
            "lloc": "", "adreca": "", "municipi": municipi, "lat": None, "lon": None, "url": url, **camps}


def girona(desde, fins):
    dades = json.loads(_text("https://web2.girona.cat/agenda/cat/sql.php"))
    for li in re.findall(r'<li id="[a-z]+\d+">.*?</li>', dades["contingut"], re.S):
        enllac = re.search(r'href="([^"]+)"', li)
        titol = re.search(r"<h3>(.*?)</h3>", li, re.S)
        dada = dict(re.findall(r'glyphicon-(tag|calendar|map-marker)"></span>(.*?)</p>', li, re.S))
        if not enllac or not titol or "calendar" not in dada:
            continue
        lloc = net(dada.get("map-marker"))
        if lloc.upper() == "VIRTUAL":
            continue
        quan = net(dada["calendar"])
        dates = [d for d in map(_data_curta, re.findall(r"\d{1,2}/\d{1,2}/\d{2,4}", quan)) if d]
        if not dates:
            continue
        inici = desde if quan.startswith("Fins") else dates[0]  # «Fins al…»: ja ha començat
        yield _base("Girona", "https://web2.girona.cat/agenda/cat/" + enllac[1].replace("&amp;", "&"),
                    titol=re.sub(r"\s*\[…\]$", "", net(titol[1])), etiquetes=net(dada.get("tag")),
                    inici=inici, fi=dates[-1], hora=hora_de_text(quan), lloc=lloc)


def olot(desde, fins):
    for item in re.findall(r"<item>(.*?)</item>", _text("https://www.olot.cat/rss/pl319/rss.xml"), re.S):
        camp = lambda nom: re.search(rf"<{nom}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{nom}>", item, re.S)  # noqa: E731
        titol, enllac, inici = camp("title"), camp("link"), camp("ev:startdate")
        if not titol or not enllac or not inici:
            continue
        url = net(enllac[1])
        data = data_de(inici[1])
        descripcio = camp("description")
        categoria = camp("category")
        yield _base("Olot", url if url.startswith("http") else "https://www.olot.cat" + url,
                    titol=net(titol[1]), etiquetes=net(categoria[1]) if categoria else "",
                    descripcio=net(descripcio[1])[:1500] if descripcio else "", inici=data, fi=data)


def lloret(desde, fins):
    canal = _text("https://www.lloret.cat/ca/el-municipi/agenda/agenda/RSS")
    for url, item in re.findall(r'<item rdf:about="([^"]+)">(.*?)</item>', canal, re.S):
        moment = re.search(r"(\d{2})-(\d{2})-(\d{4})-(\d{2})-(\d{2})$", url)
        titol = re.search(r"<title>(.*?)</title>", item, re.S)
        if not moment or not titol:
            continue
        lloc = re.search(r"<dc:location>(.*?)</dc:location>", item, re.S)
        data = date(int(moment[3]), int(moment[2]), int(moment[1]))
        yield _base("Lloret de Mar", url, titol=net(titol[1]), inici=data, fi=data,
                    hora=hora_de(f"{moment[4]}:{moment[5]}"), lloc=net(lloc[1]) if lloc else "")


def _plone(municipi: str, canal: str, desde, fins):
    """Webs municipals amb la mateixa plataforma: la data és a la fitxa de cada activitat."""
    for url, item in re.findall(r'<item rdf:about="([^"]+)">(.*?)</item>', _text(canal), re.S):
        titol = re.search(r"<title>(.*?)</title>", item, re.S)
        pagina = _text(url)
        inici = re.search(r'class="\s*dtstart"\s+title="([^"]+)"', pagina)
        fi = re.search(r'class="\s*dtend"\s+title="([^"]+)"', pagina)
        if not titol or not inici:
            continue
        lloc = re.search(r'class="location"[^>]*>(.*?)</td>', pagina, re.S)
        temes = re.findall(r"<dc:subject>(.*?)</dc:subject>", item)
        yield _base(municipi, url, titol=net(titol[1]), etiquetes=" ".join(temes),
                    descripcio=net(re.search(r"<description>(.*?)</description>", item, re.S)[1])[:1500]
                    if "<description>" in item else "",
                    inici=data_de(inici[1]), fi=data_de(fi[1]) if fi else data_de(inici[1]),
                    hora=hora_de(inici[1]), lloc=net(lloc[1])[:120] if lloc else "")


def tarrega(desde, fins):
    return _plone("Tàrrega", "https://www.tarrega.cat/esdeveniments/aggregator/RSS", desde, fins)


def sort(desde, fins):
    canal = _text("https://sort.cat/esdeveniments/feed/")
    for item in re.findall(r"<item>(.*?)</item>", canal, re.S):
        titol = re.search(r"<title>(.*?)</title>", item, re.S)
        enllac = re.search(r"<link>(.*?)</link>", item, re.S)
        if not titol or not enllac:
            continue
        pagina = net(_text(net(enllac[1])))
        m = re.search(rf"\bData\s+(\d{{1,2}})\s+({'|'.join(MESOS)})\s+(\d{{4}})(?:\s+Hora\s+(\d{{1,2}}[:.]\d{{2}}))?", pagina)
        if m:
            data = date(int(m[3]), MESOS[m[2]], int(m[1]))
            yield _base("Sort", net(enllac[1]), titol=net(titol[1]), inici=data, fi=data, hora=hora_de(m[4] or ""))


def amposta(desde, fins):
    for pagina in range(1, 9):
        url = "https://amposta.cat/agenda/" + (f"page/{pagina}/" if pagina > 1 else "")
        try:
            html_ = _text(url)
        except Exception:
            return
        articles = re.findall(r'<article class="activitat">(.*?)</article>', html_, re.S)
        if not articles:
            return
        for a in articles:
            titol = re.search(r'entry-title"><a href="([^"]+)">(.*?)</a>', a, re.S)
            dates = [d for d in map(_data_curta, re.findall(r"\b\d{2}/\d{2}/\d{4}\b", a)) if d]
            if not titol or not dates:
                continue
            hora = re.search(r"Hora:</strong></td><td>\s*(\d{2}:\d{2})", a)
            lloc = re.search(r"Lloc:</strong></td><td>(.*?)</td>", a, re.S)
            yield _base("Amposta", titol[1], titol=net(titol[2]), inici=dates[0], fi=dates[-1],
                        hora=hora_de(hora[1]) if hora else "", lloc=net(lloc[1]) if lloc else "")


def cervera(desde, fins):
    html_ = _text("https://cervera.cat/actualitat/agenda/")
    # Calendari del mes: cada dia porta la data i la llista d'activitats.
    for etiqueta, bloc in re.findall(r'aria-label="(\d{1,2} de \w+ de \d{4})">(.*?)(?=<div class="tb-day |\Z)', html_, re.S):
        m = re.fullmatch(rf"(\d{{1,2}}) de ({'|'.join(MESOS)}) de (\d{{4}})", etiqueta)
        if not m:
            continue
        data = date(int(m[3]), MESOS[m[2]], int(m[1]))
        for url, contingut in re.findall(r'<li class="tb-day-event"><a href="([^"]+)">(.*?)</a>', bloc, re.S):
            hora = re.search(r'tb-time">(\d{1,2}:\d{2})', contingut)
            titol = net(re.sub(r'<span class="tb-time">.*?</span>', "", contingut))
            titol = re.sub(r"\s*\.\s*\d{1,2} de \w+ de \d{4}$", "", titol)
            yield _base("Cervera", url, titol=titol, inici=data, fi=data, hora=hora_de(hora[1]) if hora else "")
