"""Revisa la web de tots els ajuntaments de Catalunya i en deixa constància a dades/directori_fonts.json.

Per a cada municipi anota: web oficial, plataforma, canal d'agenda, si robots.txt el permet i què
diu l'avís legal. Només consulta adreces permeses pel robots.txt i fa poques peticions per web.
La classificació legal és una ajuda automàtica: els casos dubtosos es deixen sense activar.

Ús: python recollida/descobreix.py         (reprèn: només els webs encara no revisats)
    python recollida/descobreix.py --tot   (ho revisa tot de nou, perquè els avisos legals canvien)
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comu import DADES, USER_AGENT, avui, descarrega, net, normal  # noqa: E402

DIRECTORI = DADES / "directori_fonts.json"
ENS = "https://analisi.transparenciacatalunya.cat/resource/6nei-4b44.json?"
FILS = 6

RUTES_RSS = ("/actualitat/agenda/agenda/RSS", "/ca/actualitat/agenda/agenda/RSS", "/esdeveniments/aggregator/RSS",
             "/agenda/agenda/RSS", "/ca/agenda/agenda/RSS", "/agenda/RSS")
RUTES_ICAL = ("/events/?ical=1", "/agenda/?ical=1", "/activitats/?ical=1", "/esdeveniments/?ical=1")
RUTES_LEGAL = ("/avis-legal", "/ca/avis-legal", "/avis-legal/", "/legal", "/nota-legal", "/aviso-legal")

PERMET = re.compile(r"\bcc0\b|\bcc[ -]by\b|creative commons|(?:permet|podeu|es pot|poden)\b[^.]{0,60}reutilitz|reutilitz[^.]{0,40}(?:permes|permet|lliure)", re.I)
NO_COMERCIAL = re.compile(r"(?:no es (?:podran|poden|pot)|prohibi\w*)[^.]{0,90}(?:usos? comercials?|finalitats? comercials?|obres derivades)", re.I)
PROHIBEIX = re.compile(r"prohibi\w*[^.]{0,120}(?:reproducc|distribuci|c[òo]pi|explotaci)"
                       r"|no (?:poden|podran) ser objecte d.\w*\s*explotaci"
                       r"|(?:reproducc|distribuci|explotaci)[^.]{0,140}(?:autoritzaci[óo]|consentiment)"
                       r"|sense (?:la )?autoritzaci[óo] (?:pr[èe]via|expressa|escrita)[^.]{0,60}(?:contingut|reprodu)", re.I)


def consulta(url: str, rp, timeout: int = 12) -> tuple[str, str] | None:
    """Retorna (text, adreça final) si robots.txt ho permet i la resposta és correcta."""
    if rp is not None and not rp.can_fetch(USER_AGENT, url):
        return None
    time.sleep(0.4)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(700000).decode("utf-8", "replace"), r.geturl()


def intenta(url: str, rp, timeout: int = 12):
    try:
        return consulta(url, rp, timeout)
    except (urllib.error.URLError, OSError, ValueError, UnicodeError):
        return None


def robots_de(base: str):
    rp = urllib.robotparser.RobotFileParser()
    r = intenta(base + "/robots.txt", None)
    rp.parse(r[0].splitlines() if r else [])
    if not r:
        rp.allow_all = True
    return rp


def plataforma(html_: str, web: str) -> str:
    gen = re.search(r'<meta name="generator" content="([^"]+)', html_, re.I)
    g = (gen[1] if gen else "").lower()
    for nom in ("plone", "wordpress", "drupal", "joomla"):
        if nom in g or (nom == "wordpress" and "wp-content" in html_):
            return nom
    return "altra"


def avis_legal(base: str, html_: str, rp) -> dict:
    enllacos = [urllib.parse.urljoin(base + "/", e) for e in re.findall(r'href=["\']([^"\'#]+)', html_)
                if re.search(r"avis[-_]?legal|aviso[-_]?legal|nota[-_]?legal|condicions[-_]d", e, re.I)]
    for url in list(dict.fromkeys(enllacos))[:2] + [base + r for r in RUTES_LEGAL]:
        r = intenta(url, rp)
        if not r:
            continue
        text = net(r[0])
        if not re.search(r"propietat intel|reutilitz|reproducc|condicions d.?\s*[úu]s|avís legal", text, re.I):
            continue
        for estat, regla in (("no_comercial", NO_COMERCIAL), ("prohibeix", PROHIBEIX), ("permet", PERMET)):
            m = regla.search(text)
            if m:
                return {"estat": estat, "url": r[1], "prova": text[max(0, m.start() - 60):m.end() + 60]}
        return {"estat": "sense_restriccio", "url": r[1], "prova": ""}
    return {"estat": "sense_avis", "url": "", "prova": ""}


def canal_agenda(base: str, html_: str, rp) -> dict:
    enllacos = [urllib.parse.urljoin(base + "/", e.replace("&amp;", "&")) for e in re.findall(r'href=["\']([^"\'#]+)', html_)]
    rss = [e for e in enllacos if re.search(r"agenda[^\"']*/(?:RSS|rss\.xml|feed)|esdeveniments[^\"']*(?:RSS|feed)", e)]
    for url in list(dict.fromkeys(rss))[:3] + [base + r for r in RUTES_RSS]:
        r = intenta(url, rp)
        if r and re.search(r"<(?:rss|rdf:RDF|feed)\b", r[0][:1500]):
            return {"tipus": "rss", "url": r[1], "elements": len(re.findall(r"<item[ >]|<entry[ >]", r[0]))}
    for url in [e for e in enllacos if "ical=1" in e][:1] + [base + r for r in RUTES_ICAL]:
        r = intenta(url, rp)
        if r and "BEGIN:VCALENDAR" in r[0][:300]:
            return {"tipus": "ical", "url": r[1], "elements": r[0].count("BEGIN:VEVENT")}
    pagines = [e for e in enllacos if re.search(r"/agenda|/esdeveniments|/activitats", e, re.I) and base.split("//")[1] in e]
    return {"tipus": "pagina" if pagines else "cap", "url": pagines[0] if pagines else "", "elements": 0}


def revisa(ens: dict) -> dict:
    fitxa = {**ens, "revisat": avui().isoformat(), "estat": "sense_web"}
    web = ens["web"].split(" ")[0]  # el directori té alguna adreça amb comentaris afegits
    if not web:
        return fitxa
    if not web.startswith("http"):
        web = "https://" + web
    r = intenta(web, None, 30)
    if not r:
        try:
            consulta(web, None, 15)
            error = "?"
        except Exception as e:
            error = str(e)[:90]
        return {**fitxa, "estat": "no_respon", "error": error}
    html_, final = r
    parts = urllib.parse.urlsplit(final)
    base = f"{parts.scheme}://{parts.netloc}"
    rp = robots_de(base)
    return {**fitxa, "estat": "revisat", "web_final": final, "plataforma": plataforma(html_, final),
            "canal": canal_agenda(base, html_, rp), "legal": avis_legal(base, html_, rp)}


def llista_ajuntaments() -> list[dict]:
    """Ajuntaments, consells comarcals i entitats municipals descentralitzades."""
    consulta_ens = {"$limit": "3000", "$select": ":*, *",
                    "$where": "nomtipus in('Municipis','Comarques','Entitats municipals descentralitzades')"}
    files = json.loads(descarrega(ENS + urllib.parse.urlencode(consulta_ens)))
    sortida = []
    for f in files:
        web = f.get("web")
        web = (web.get("url") if isinstance(web, dict) else web) or ""
        ens = "" if f.get("nomtipus") == "Municipis" else net(f.get("nom_complert"))
        sortida.append({"municipi": net(f.get("municipi") or f.get("nom_complert")), "ens": ens,
                        "comarca": f.get("comarca", ""), "provincia": f.get("provincia", ""), "web": web.strip()})
    return sortida


def clau(ens: dict) -> str:
    return normal(ens.get("ens") or ens["municipi"])


def main() -> None:
    previ = json.loads(DIRECTORI.read_text("utf-8")) if DIRECTORI.exists() else {}
    ajuntaments = llista_ajuntaments()
    print(f"{len(ajuntaments)} ajuntaments al directori oficial; {sum(bool(a['web']) for a in ajuntaments)} amb web", flush=True)
    pendents = [a for a in ajuntaments
                if "--tot" in sys.argv or previ.get(clau(a), {}).get("estat") != "revisat"]
    resultats = dict(previ)
    with ThreadPoolExecutor(FILS) as ex:
        tasques = [ex.submit(revisa, a) for a in pendents]
        for i, t in enumerate(as_completed(tasques), 1):
            r = t.result()
            resultats[clau(r)] = r
            if i % 50 == 0 or i == len(tasques):
                DIRECTORI.write_text(json.dumps(resultats, ensure_ascii=False, indent=0, sort_keys=True), "utf-8")
                print(f"{i}/{len(tasques)}", flush=True)


if __name__ == "__main__":
    main()
