"""Recull les agendes de tots els ajuntaments que el directori marca com a aptes.

dades/directori_fonts.json el genera descobreix.py. Un web només s'hi llegeix si robots.txt ho permet
i l'avís legal no prohibeix la reutilització. Aquest connector reconeix tres formats:
  - calendari iCal (?ical=1),
  - canal RSS amb fitxes que inclouen les dates,
  - llista d'agenda de la plataforma compartida (/actualitat/agenda),
  - i, si cap dels anteriors funciona, qualsevol pàgina d'agenda: enllaços amb una data al costat.

Molts webs demanen 60 o 300 segons entre peticions (Crawl-delay). Es respecta sempre, i per això
dades/receptes_webs.json recorda on és l'agenda de cada web: la primera vegada se cerca i després
n'hi ha prou amb una sola petició. Els webs sense agenda es tornen a mirar cada DIES_REINTENT dies.
"""
from __future__ import annotations

import functools
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from urllib.parse import urljoin, urlsplit

from comu import DADES, SenseTemps, avui, data_de, descarrega, hora_de, net, normal

DIRECTORI = DADES / "directori_fonts.json"
CAU = DADES / "cau_fitxes.json"
RECEPTES = DADES / "receptes_webs.json"
LEGALS_APTES = {"permet", "sense_restriccio", "sense_avis"}
FILS = 16  # cada fil va a un web diferent; el retard de cada web es compleix igualment
DIES_REINTENT = 14
DIES_SENSE_ANY = 150  # una data sense any només es creu si és propera: podria ser d'un acte antic
SEGONS_PER_WEB = 960  # 300 s de retard: quatre peticions per trobar l'agenda
SEGONS_PER_LECTURA = 240
MINUTS_ETAPA = float(os.environ.get("MAPA_MINUTS_WEBS", "35"))  # la feina diària té 60 minuts en total
MESOS = {"gener": 1, "febrer": 2, "març": 3, "abril": 4, "maig": 5, "juny": 6, "juliol": 7, "agost": 8,
         "setembre": 9, "octubre": 10, "novembre": 11, "desembre": 12}
RE_DATA = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b"
                     rf"|\b(\d{{1,2}})\s+(?:de\s+|d['’])?({'|'.join(MESOS)})\b(?:\s+(?:de\s+)?(\d{{4}}))?", re.I)
RE_PAGINA = re.compile(r"agenda|esdeveniment|activitats|/events?\b|/actes", re.I)
RE_NO_PAGINA = re.compile(r"alcald|politic|instituc|plugins|wp-content|wp-json|\.pdf|\.xml|/rss|/feed|facebook|twitter|"
                          r"instagram|\.jpg|\.png|registre|economiques|esport|\?field_|/categor|/tag/|/page/|/author/", re.I)

# Ja tenen un connector propi.
AMB_CONNECTOR = {normal(n) for n in (
    "Girona", "Olot", "Lloret de Mar", "Tàrrega", "Sort", "Amposta", "Cervera", "Tarragona",
    "Sant Feliu de Llobregat", "Gavà", "Castellar del Vallès")}


MUNICIPIS_PER_COMARCA: dict[str, list[str]] = {}


_limit = threading.local()


def _text(url: str) -> str:
    return descarrega(url, timeout=25, fins=getattr(_limit, "fins", None)).decode("utf-8", "replace")


def _ical(url: str):
    text = re.sub(r"\r?\n[ \t]", "", _text(url))
    for bloc in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        camps = {}
        for linia in bloc.strip().splitlines():
            clau, _, valor = linia.partition(":")
            camps[clau.split(";")[0]] = (clau, valor.replace("\\,", ",").replace("\\;", ";").replace("\\n", " "))
        if "SUMMARY" not in camps or "DTSTART" not in camps:
            continue
        clau_ini, ini = camps["DTSTART"]
        clau_fi, fi = camps.get("DTEND", ("", ini))
        inici, final = data_de(ini), data_de(fi)
        if final and final > inici and "VALUE=DATE" in clau_fi:  # el final és exclusiu
            final -= timedelta(days=1)
        yield {"titol": net(camps["SUMMARY"][1]), "etiquetes": net(camps.get("CATEGORIES", ("", ""))[1]),
               "descripcio": net(camps.get("DESCRIPTION", ("", ""))[1])[:1500], "inici": inici, "fi": final or inici,
               "hora": hora_de(ini[9:11] + ":" + ini[11:13]) if "T" in ini else "",
               "lloc": net(camps.get("LOCATION", ("", ""))[1])[:120], "url": net(camps.get("URL", ("", ""))[1]) or url}


def _rss(url: str, cau: dict):
    """Les dates són a la fitxa: només es torna a llegir si la fitxa ha canviat."""
    for enllac, item in re.findall(r'<item rdf:about="([^"]+)">(.*?)</item>', _text(url), re.S):
        titol = re.search(r"<title>(.*?)</title>", item, re.S)
        if not titol:
            continue
        versio = (re.search(r"<dc:date>(.*?)</dc:date>", item) or [None, ""])[1]
        fitxa = cau.get(enllac)
        if not fitxa or fitxa["v"] != versio:
            try:
                pagina = _text(enllac)
            except SenseTemps:  # el que ja és al cau no es perd: demà continua
                return
            ini = re.search(r'class="\s*dtstart"\s+title="([^"]+)"', pagina)
            fi = re.search(r'class="\s*dtend"\s+title="([^"]+)"', pagina)
            lloc = re.search(r'class="location"[^>]*>(.*?)</td>', pagina, re.S)
            fitxa = {"v": versio, "i": ini[1] if ini else "", "f": fi[1] if fi else "", "l": net(lloc[1])[:120] if lloc else ""}
            cau[enllac] = fitxa
        if not fitxa["i"]:
            continue
        descripcio = re.search(r"<description>(.*?)</description>", item, re.S)
        yield {"titol": net(titol[1]), "etiquetes": " ".join(re.findall(r"<dc:subject>(.*?)</dc:subject>", item)),
               "descripcio": net(descripcio[1])[:1500] if descripcio else "", "inici": data_de(fitxa["i"]),
               "fi": data_de(fitxa["f"]) or data_de(fitxa["i"]), "hora": hora_de(fitxa["i"]), "lloc": fitxa["l"], "url": enllac}


def _llista(url: str):
    html_ = _text(url)
    for bloc in re.findall(r'<li class="article-item.*?(?=<li class="article-item|</ul>)', html_, re.S):
        enllac = re.search(r'href="([^"]+)"', bloc)
        titol = re.search(r'class="(?:subtitle|title)[^"]*"[^>]*>(.*?)</', bloc, re.S)
        data = re.search(r'class="date[^"]*"[^>]*>(.*?)</div>', bloc, re.S)
        if not enllac or not titol or not data:
            continue
        dates = []
        for d, m, a in re.findall(r"(\d{1,2})/(\d{1,2})/(\d{4})", data[1]):
            try:
                dates.append(date(int(a), int(m), int(d)))
            except ValueError:
                pass
        if dates:
            resum = re.search(r'class="entradeta[^"]*"[^>]*>(.*?)</div>', bloc, re.S)
            yield {"titol": net(titol[1]), "etiquetes": "", "descripcio": net(resum[1])[:1500] if resum else "",
                   "inici": dates[0], "fi": dates[-1], "hora": "", "lloc": "", "url": enllac[1]}


def _dates(text: str, referencia: date) -> list[date]:
    sortida = []
    for m in RE_DATA.finditer(text):
        try:
            if m[1]:
                sortida.append(date(int(m[3]), int(m[2]), int(m[1])))
            else:
                any_ = int(m[6]) if m[6] else referencia.year
                d = date(any_, MESOS[m[5].lower()], int(m[4]))
                if not m[6] and d < referencia - timedelta(days=60):  # sense any: la propera vegada
                    d = date(any_ + 1, d.month, d.day)
                if not m[6] and d > referencia + timedelta(days=DIES_SENSE_ANY):
                    continue
                sortida.append(d)
        except ValueError:
            pass
    return sortida


def _dates_codi(html_: str) -> list[date]:
    """Dates completes amagades al codi (content="2026-11-08T..."): valen més que el text visible."""
    return [date.fromisoformat(d) for d in re.findall(r'(?:content|datetime)=["\'](\d{4}-\d{2}-\d{2})', html_)]


def _titol_de(url: str, cau: dict) -> str:
    """Títol d'una fitxa, per als enllaços que només són un botó «+»."""
    clau = "t:" + url
    if clau not in cau:
        try:
            pagina = _text(url)
        except Exception:
            return ""
        nom = re.search(r"<h1[^>]*>(.*?)</h1>", pagina, re.S) or re.search(r"<title>(.*?)</title>", pagina, re.S)
        cau[clau] = re.split(r"\s[|–-]\s", net(nom[1]))[0] if nom else ""
    return cau[clau]


def _generic(url: str, cau: dict) -> list[dict]:
    """Enllaços a fitxes d'agenda amb una data al costat."""
    html_ = re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", _text(url))
    referencia = avui()
    vistes: dict[str, dict] = {}
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html_, re.S):
        titol = net(m[2])
        desti = urljoin(url, m[1].replace("&amp;", "&"))
        if len(titol) > 160 or desti.rstrip("/") == url.rstrip("/") or desti in vistes:
            continue
        if RE_NO_PAGINA.search(desti) or urlsplit(desti).netloc != urlsplit(url).netloc or not urlsplit(desti).path.strip("/"):
            continue
        fitxa_agenda = bool(RE_PAGINA.search(desti))
        if len(titol) < 8:
            if not fitxa_agenda:
                continue
            titol = ""  # botó «+»: el títol és a la fitxa
        any_titol = re.findall(r"\b(20\d\d)\b", titol)
        if any_titol and max(map(int, any_titol)) < referencia.year:  # acte d'un any passat
            continue
        brut_despres = html_[m.end():m.end() + 420]
        brut_abans = html_[max(0, m.start() - 420):m.start()]
        despres = net(brut_despres)[:170]
        abans = net(brut_abans)[-170:]
        dates = (_dates_codi(brut_despres) or _dates_codi(brut_abans)[-2:]) if fitxa_agenda else []
        # Si l'adreça no diu que és una activitat, la data ha de ser just al costat de l'enllaç.
        if not dates:
            dates = _dates(despres[:80] if not fitxa_agenda else despres, referencia)
        if not dates and fitxa_agenda:
            dates = _dates(abans, referencia)[-2:]
        if not dates:
            continue
        if not titol:
            titol = _titol_de(desti, cau)
            if len(titol) < 4:
                continue
        rang = dates[:2] if len(dates) > 1 and 0 <= (dates[1] - dates[0]).days <= 120 else dates[:1]
        hora = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\s*h?\b", despres)
        # La descripció acaba on comença l'enllaç següent: si no, s'hi cola l'acte del costat i el classifica malament.
        descripcio = net(re.split(r"<a\b", brut_despres, maxsplit=1)[0])[:170]
        vistes[desti] = {"titol": titol, "etiquetes": "", "descripcio": descripcio, "inici": rang[0], "fi": rang[-1],
                         "hora": f"{int(hora[1]):02d}:{hora[2]}" if hora else "", "lloc": "", "url": desti}
    return list(vistes.values())


def _pagines_agenda(fitxa: dict) -> list[str]:
    """Busca a la portada l'enllaç a l'agenda, també si és en un subdomini (agenda.tortosa.cat)."""
    html_ = _text(fitxa["web_final"])
    base = re.match(r"https?://[^/]+", fitxa["web_final"])[0]
    domini = ".".join(urlsplit(base).netloc.split(".")[-2:])
    enllacos = [urljoin(base + "/", e.replace("&amp;", "&")) for e in re.findall(r'href=["\']([^"\'#]+)', html_)]
    bons = []
    for e in enllacos:
        if domini in urlsplit(e).netloc and RE_PAGINA.search(e) and not RE_NO_PAGINA.search(e) and e not in bons:
            bons.append(e)
    # Primer les arrels d'agenda (agenda.x.cat, /agenda, /actualitat/agenda), no les fitxes soltes.
    bons.sort(key=lambda e: (urlsplit(e).netloc.startswith("agenda.") is False, len(urlsplit(e).path)))
    return bons[:3]


@functools.cache
def _noms_naturals() -> dict[str, str]:
    """«Esquirol» -> «l'Esquirol»: el directori té els noms sense l'article."""
    sortida = {}
    for m in json.loads((DADES / "municipis.json").read_text("utf-8")):
        sortida[re.sub(r"^(el|la|els|les|l) ", "", normal(m["nom"]))] = m["nom"]
    return sortida


def ajuntament_de(municipi: str) -> str:
    """Nom correcte de l'ajuntament: del Masnou, de l'Esquirol, d'Olot, de les Franqueses."""
    nom = _noms_naturals().get(re.sub(r"^(el|la|els|les|l) ", "", normal(municipi)), municipi)
    if nom.startswith("els "):
        return "Ajuntament dels " + nom[4:]
    if nom.startswith("el "):
        return "Ajuntament del " + nom[3:]
    if nom.startswith(("la ", "les ", "l'", "l’")):
        return "Ajuntament de " + nom
    return ("Ajuntament d'" if normal(nom)[0] in "aeiouh" else "Ajuntament de ") + nom


def _nom_ens(fitxa: dict) -> str:
    return fitxa.get("ens") or ajuntament_de(fitxa["municipi"])


def webs_per_font() -> dict[str, str]:
    """Web oficial de cada ajuntament o consell, per citar-lo amb enllaç."""
    if not DIRECTORI.exists():
        return {}
    sortida = {}
    for f in json.loads(DIRECTORI.read_text("utf-8")).values():
        web = f.get("web_final") or (f.get("web") or "").split(" ")[0]
        if web:
            sortida[_nom_ens(f)] = web
    return sortida


def _municipi_real(fitxa: dict, activitat: dict) -> str:
    """Un consell comarcal anuncia activitats de tota la comarca: el títol sol dir on són."""
    if not fitxa.get("ens"):
        return fitxa["municipi"]
    text = " " + normal(f'{activitat["titol"]} {activitat["lloc"]}') + " "
    candidats = [n for n in MUNICIPIS_PER_COMARCA.get(fitxa.get("comarca", ""), []) if f" {normal(n)} " in text]
    return max(candidats, key=len) if candidats else fitxa["municipi"]


def _llegeix(format_: str, url: str, cau: dict) -> list[dict]:
    if format_ == "ical":
        return list(_ical(url))
    if format_ == "rss":
        return list(_rss(url, cau))
    if format_ == "llista":
        return list(_llista(url))
    return _generic(url, cau)


def _busca_agenda(fitxa: dict, cau: dict) -> tuple[list[dict], str, str]:
    """Prova els formats per ordre, del més fiable al més genèric."""
    canal = fitxa["canal"]
    candidats = []
    if canal["tipus"] in ("ical", "rss") and canal["elements"] >= 2:
        candidats.append((canal["tipus"], canal["url"]))
    candidats.append(("llista", re.match(r"https?://[^/]+", fitxa["web_final"])[0] + "/actualitat/agenda"))
    for format_, url in candidats:
        try:
            activitats = _llegeix(format_, url, cau)
        except SenseTemps:
            raise
        except Exception:
            continue
        if activitats:
            return activitats, format_, url
    for pagina in _pagines_agenda(fitxa):  # últim recurs: qualsevol pàgina d'agenda del web
        try:
            activitats = _generic(pagina, cau)
        except SenseTemps:
            raise
        except Exception:
            continue
        if activitats:
            return activitats, "pagina", pagina
    return [], "cap", ""


def _un_web(fitxa: dict, cau: dict, receptes: dict, fi_etapa: float) -> tuple[list[dict], str]:
    clau = fitxa["web_final"]
    recepta = receptes.get(clau)
    if recepta and recepta["f"] == "cap":
        if (avui() - date.fromisoformat(recepta["d"])).days < DIES_REINTENT:
            return [], "sense_activitats"
        recepta = None
    _limit.fins = min(fi_etapa, time.monotonic() + (SEGONS_PER_LECTURA if recepta else SEGONS_PER_WEB))
    try:
        if recepta:
            format_ = recepta["f"]
            activitats = _llegeix(format_, recepta["u"], cau)
        else:
            activitats, format_, url = _busca_agenda(fitxa, cau)
            receptes[clau] = {"f": format_, "u": url} if activitats else {"f": "cap", "d": avui().isoformat()}
    except SenseTemps:
        return [], "sense_temps"
    except Exception:  # un web caigut no ha d'aturar la resta; si l'agenda ha canviat, es tornarà a buscar
        receptes.pop(clau, None)
        return [], "error"
    nom = _nom_ens(fitxa)
    for a in activitats:
        a.update(municipi=_municipi_real(fitxa, a), font=nom, adreca="", lat=None, lon=None)
    return activitats, format_ if activitats else "sense_activitats"


def aptes() -> list[dict]:
    if not DIRECTORI.exists():
        return []
    sortida = []
    for clau, f in json.loads(DIRECTORI.read_text("utf-8")).items():
        if f.get("estat") == "revisat" and clau not in AMB_CONNECTOR and f["legal"]["estat"] in LEGALS_APTES:
            sortida.append(f)
    return sortida


def _desa(cau: dict, receptes: dict) -> None:
    for fitxer, dades in ((CAU, cau), (RECEPTES, receptes)):
        fitxer.write_text(json.dumps(dict(dades), ensure_ascii=False, separators=(",", ":"), sort_keys=True), "utf-8")


def recull(desde, fins):
    MUNICIPIS_PER_COMARCA.clear()
    for m in json.loads((DADES / "municipis.json").read_text("utf-8")):
        MUNICIPIS_PER_COMARCA.setdefault(m["comarca"], []).append(m["nom"])
    cau = json.loads(CAU.read_text("utf-8")) if CAU.exists() else {}
    receptes = json.loads(RECEPTES.read_text("utf-8")) if RECEPTES.exists() else {}
    llista = aptes()
    inici = time.monotonic()
    fi_etapa = inici + MINUTS_ETAPA * 60
    formats: dict[str, int] = {}
    ex = ThreadPoolExecutor(FILS)
    futurs = [ex.submit(_un_web, f, cau, receptes, fi_etapa) for f in llista]
    fets = 0
    try:
        for futur in as_completed(futurs, timeout=MINUTS_ETAPA * 60 + 60):
            clau = futur.result()[1]
            formats[clau] = formats.get(clau, 0) + 1
            fets += 1
            if fets % 25 == 0:
                _desa(cau, receptes)
                print(f"  {fets}/{len(llista)} webs, {(time.monotonic() - inici) / 60:.0f} min, {formats}", flush=True)
    except TimeoutError:
        print(f"Límit de temps: {len(llista) - fets} webs queden per a la propera recollida.", flush=True)
    ex.shutdown(wait=False, cancel_futures=True)
    _desa(cau, receptes)
    print(f"Webs municipals: {fets} de {len(llista)} revisades, {formats}", flush=True)
    for futur in futurs:  # en ordre fix, perquè el resultat no depengui de quin web respon primer
        if futur.done() and not futur.cancelled():
            yield from futur.result()[0]
