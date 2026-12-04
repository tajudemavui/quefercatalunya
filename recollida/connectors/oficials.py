"""Connectors de fonts oficials amb llicència oberta.

Cada connector retorna diccionaris amb: titol, etiquetes, descripcio, inici (date),
fi (date), hora, lloc, adreca, municipi, lat, lon, url. La resta la fa recull.py.
"""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
from datetime import date, timedelta

from comu import DADES, data_de, descarrega, hora_de, hora_de_text, net

SEUE = "https://dadesobertes.seu-e.cat"


def generalitat(desde, fins):
    consulta = {
        "$limit": "20000",
        "$where": (f"permanent='No' AND data_fi>='{desde}T00:00:00' "
                   f"AND data_inici<='{fins}T00:00:00'"),
    }
    url = ("https://analisi.transparenciacatalunya.cat/resource/rhpv-yr4f.json?"
           + urllib.parse.urlencode(consulta))
    for r in json.loads(descarrega(url)):
        if "fora-de-catalunya" in (r.get("comarca_i_municipi") or ""):
            continue
        yield {
            "titol": " – ".join(p for p in (net(r.get("denominaci")), net(r.get("subt_tol"))) if p),
            "etiquetes": " ".join(filter(None, (r.get("tags_categor_es"), r.get("tags_altres_categor_es"),
                                                r.get("tags_mbits")))).replace("agenda:", " ")
                         .replace("-", " ").replace("/", " ").replace(",", " "),
            "descripcio": net(r.get("descripcio"))[:8000],  # sencera: els programes de cicles són llargs
            "inici": data_de(r.get("data_inici")),
            "fi": data_de(r.get("data_fi")),
            "hora": hora_de_text(r.get("horari")),
            "horari": net(r.get("horari"))[:500],  # dies de la setmana: només per desglossar els cicles
            "lloc": net(r.get("espai")),
            "adreca": net(r.get("adre_a")),
            "municipi": _municipi_generalitat(r),
            "lat": r.get("latitud"),
            "lon": r.get("longitud"),
            "url": _url_generalitat(r),
            "gratuit": net(r.get("gratuita")).lower() == "si" or net(r.get("gratuita")).lower() == "sí",
        }


def _url_generalitat(r) -> str:
    """Fitxa de l'activitat: la web de l'Agenda hi arriba amb el codi complet."""
    codi = net(r.get("codi"))
    if codi.isdigit():
        return f"https://agenda.cultura.gencat.cat/ca/activitat.html/{codi}"
    return "https://agenda.cultura.gencat.cat/"


def _municipi_generalitat(r) -> str:
    """El camí «província/comarca/municipi» és més fiable que el text lliure de localitat."""
    camins = (r.get("comarca_i_municipi") or "").split(",")[0].split("/")
    if len(camins) == 4:  # agenda:ubicacions / província / comarca / municipi
        return camins[3].replace("-", " ")
    return net(r.get("localitat") or r.get("municipi"))


SECTORS_PROFESSIONALS = ("indústria", "química", "automoció", "serveis personals")


def fires(desde, fins):
    """Calendari oficial de fires. Es deixen fora els salons professionals grans."""
    consulta = {"$limit": "5000", "$where": f"data_fi>='{desde}T00:00:00'"}
    url = ("https://analisi.transparenciacatalunya.cat/resource/vm32-przc.json?"
           + urllib.parse.urlencode(consulta))
    for r in json.loads(descarrega(url)):
        sector = net(r.get("sector")).lower()
        if net(r.get("mbit")) not in ("Local", "Comarcal", "Intercomarcal") or sector.startswith(SECTORS_PROFESSIONALS):
            continue
        web = net(r.get("p_gina_web"))
        if web and not web.startswith("http"):
            web = "https://" + web
        yield {
            "titol": net(r.get("nom")), "etiquetes": "fires", "descripcio": net(r.get("oferta"))[:1500],
            "inici": data_de(r.get("data_inici")), "fi": data_de(r.get("data_fi")), "hora": "",
            "lloc": net(r.get("ubicaci")), "adreca": "", "municipi": net(r.get("municipi")),
            "lat": None, "lon": None,
            "url": web or "https://analisi.transparenciacatalunya.cat/d/vm32-przc",
        }


def diba(conjunt: str, desde, fins, marge_dies: int = 120):
    """Agendes de la Diputació de Barcelona, ordenades de més a menys recents."""
    tall = desde - timedelta(days=marge_dies)
    ini, mida = 1, 500
    while True:
        url = (f"https://do.diba.cat/api/dataset/{conjunt}/format/json/"
               f"pag-ini/{ini}/pag-fi/{ini + mida - 1}/ord-data_inici/desc/")
        dades = json.loads(descarrega(url))
        elements = dades.get("elements") or []
        if not elements:
            return
        for e in elements:
            inici = data_de(e.get("data_inici"))
            fi = data_de(e.get("data_fi")) or inici
            if not inici:
                continue
            if inici < tall:
                return
            if inici > fins or fi < desde:
                continue
            adr = e.get("grup_adreca") or {}
            adr = adr[0] if isinstance(adr, list) and adr else adr
            mun = e.get("rel_municipis") or {}
            mun = mun[0] if isinstance(mun, list) and mun else mun
            loc = (adr.get("localitzacio") or ",").split(",")
            yield {
                "titol": net(e.get("titol")),
                "etiquetes": conjunt + " " + net(e.get("tipologia") or e.get("tipus")),
                "descripcio": net(e.get("descripcio"))[:1500],
                "inici": inici,
                "fi": fi,
                "hora": hora_de(e.get("data_inici")),
                "lloc": net(adr.get("adreca_nom")),
                "adreca": net(adr.get("adreca")),
                "municipi": net(mun.get("municipi_nom") or adr.get("municipi_nom")),
                "lat": loc[0] if len(loc) == 2 else None,
                "lon": loc[1] if len(loc) == 2 else None,
                "url": net(e.get("acte_url") or e.get("url_general")) or "https://dadesobertes.diba.cat/",
            }
        if len(elements) < mida:
            return
        ini += mida


def _csv(url: str):
    text = descarrega(url).decode("utf-8-sig", "replace")
    return csv.DictReader(io.StringIO(text))


def tarragona(desde, fins):
    for r in _csv(f"{SEUE}/datastore/dump/5368e11e-cfe3-4a8d-b3e9-936df0550d5b"):
        yield {
            "titol": net(r.get("TITOL")), "etiquetes": net(r.get("categories")), "descripcio": "",
            "inici": data_de(r.get("inici")), "fi": data_de(r.get("fi")), "hora": hora_de(r.get("inici")),
            "lloc": net(r.get("ADRECA")), "adreca": "", "municipi": "Tarragona",
            "lat": r.get("latitud"), "lon": r.get("longitud"),
            "url": net(r.get("URL")) or f"{SEUE}/dataset/tarragona-activitats-culturals-a-tarragona",
        }


def sant_feliu(desde, fins):
    for r in _csv(f"{SEUE}/datastore/dump/6353e8e8-53ea-47d9-b121-c4bdeac915a5"):
        tipus = net(r.get("TIPUS_ACTE"))
        if "esport" in tipus.lower() or "confirmat" not in net(r.get("ESTAT")).lower():
            continue
        yield {
            "titol": net(r.get("TITOL")), "etiquetes": tipus, "descripcio": net(r.get("DESCRIPCIO"))[:1500],
            "inici": data_de(r.get("DATA_HORA_INICI_ACTE")), "fi": data_de(r.get("DATA_HORA_FINAL_ACTE")),
            "hora": hora_de(r.get("DATA_HORA_INICI_ACTE")), "lloc": net(r.get("NOM_LLOC")),
            "adreca": net(r.get("ADREÇA_COMPLETA")), "municipi": "Sant Feliu de Llobregat",
            "lat": r.get("LATITUD"), "lon": r.get("LONGITUD"),
            "url": net(r.get("URL")) or f"{SEUE}/dataset/sant-feliu-de-llobregat-llistat-d-esdeveniments-diaris",
        }


def gava(desde, fins):
    for r in _csv(f"{SEUE}/datastore/dump/f2caf121-c752-4347-8f70-9f633954be5e"):
        seccio = net(r.get("seccio"))
        if "esports" in seccio.lower():
            continue
        yield {
            "titol": net(r.get("Titol")), "etiquetes": seccio, "descripcio": net(r.get("descripcio"))[:1500],
            "inici": data_de(r.get("Data_inici")), "fi": data_de(r.get("Data_fi")),
            "hora": hora_de(r.get("hora_inici")), "lloc": net(r.get("ubicacio")), "adreca": "",
            "municipi": "Gavà", "lat": None, "lon": None,
            "url": f"{SEUE}/dataset/gava-agenda-de-la-ciutat-agenda-de-la-ciudad",
        }


MESOS_CA = {"gener": 1, "febrer": 2, "març": 3, "abril": 4, "maig": 5, "juny": 6, "juliol": 7, "agost": 8,
            "setembre": 9, "octubre": 10, "novembre": 11, "desembre": 12}
CAU_CASTELLAR = DADES / "cau_castellar.json"


def _data_fitxa_castellar(url: str, any_: int) -> date | None:
    """Data de la fitxa de l'acte («Dissabte 12 de setembre»), o None si no es pot llegir."""
    try:
        h = descarrega(url, timeout=40).decode("utf-8", "replace")
    except Exception:
        return None
    text = net(re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h))
    m = re.search(r"(?:Dilluns|Dimarts|Dimecres|Dijous|Divendres|Dissabte|Diumenge) (\d{1,2}) (?:de |d')(\w+)", text)
    mes = MESOS_CA.get(m[2].lower()) if m else None
    try:
        return date(any_, mes, int(m[1])) if mes else None
    except ValueError:
        return None


def castellar(desde, fins):
    # Les dades obertes de Castellar de vegades inverteixen el dia i el mes (12-09 surt com a 09-12).
    # Quan el dia és de l'1 al 12 no es pot saber: es confirma a la fitxa de l'acte, i si no es pot, no es mostra.
    cau = json.loads(CAU_CASTELLAR.read_text("utf-8")) if CAU_CASTELLAR.exists() else {}
    try:
        for r in _csv(f"{SEUE}/datastore/dump/a43451c8-a27a-42dd-91ff-28538de892f7"):
            inici, fi = data_de(r.get("DATA_INICI")), data_de(r.get("DATA_FI"))
            fitxa = net(r.get("RUTA"))
            if not inici or inici > fins or (fi or inici) < desde:
                continue
            if inici.day <= 12 and inici.day != inici.month and not fi:
                if not fitxa:
                    continue
                clau = f"{fitxa}|{inici.isoformat()}"
                if clau not in cau:
                    confirmada = _data_fitxa_castellar(fitxa, inici.year)
                    if confirmada is None:
                        continue  # no es desa: es tornarà a provar
                    cau[clau] = confirmada.isoformat()
                inici = date.fromisoformat(cau[clau])
            yield {
                "titol": net(r.get("TITOL")), "etiquetes": "", "descripcio": net(r.get("DESCRIPCIO"))[:1500],
                "inici": inici, "fi": fi or inici,
                "hora": hora_de(r.get("HORA")), "lloc": net(r.get("EQUIPAMENT") or r.get("LLOC")),
                "adreca": net(r.get("LLOC")), "municipi": "Castellar del Vallès", "lat": None, "lon": None,
                "url": fitxa or f"{SEUE}/dataset/castellardelvalles-agenda-d-activitats-realitzades",
            }
    finally:
        CAU_CASTELLAR.write_text(json.dumps(cau, ensure_ascii=False, indent=0, sort_keys=True), "utf-8")


def pla_urgell(desde, fins):
    for recurs in ("c49378f3-3b8b-4506-b0e7-7dff80ee9e10", "008f0e20-d2ae-41f1-8ade-0061bd28395f"):
        for r in _csv(f"{SEUE}/datastore/dump/{recurs}"):
            yield {
                "titol": net(r.get("TITOL_EVENT")), "etiquetes": "", "descripcio": net(r.get("DESCRIP_EVENT"))[:1500],
                "inici": data_de(r.get("DATA_INICI")), "fi": data_de(r.get("DATA_FI")),
                "hora": hora_de(r.get("HORA_INICI")), "lloc": net(r.get("ADRECA") or r.get("ADREÇA")),
                "adreca": "", "municipi": net(r.get("NOM_ENS")), "lat": None, "lon": None,
                "url": net(r.get("URL_EVENT")) or f"{SEUE}/dataset/ccpladurgell-agenda-cultural",
            }
