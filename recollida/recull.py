"""Recull activitats de totes les fonts, actualitza la base global i en genera l'activa.

Ús: python recollida/recull.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
import traceback
from collections import Counter, defaultdict
from datetime import timedelta
from difflib import SequenceMatcher
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import magatzem  # noqa: E402
from classifica import TIPUS, classifica, corregeix, descartable, es_infantil, es_servei  # noqa: E402
from comu import DADES, NoPermes, Territori, avui, normal  # noqa: E402
from dies import dies_concrets  # noqa: E402
from connectors import directori as dir_  # noqa: E402
from connectors import entitats as ent  # noqa: E402
from connectors import municipals as m  # noqa: E402
from connectors import oficials as o  # noqa: E402
from geocodifica import Geocodificador  # noqa: E402

DIES_ENTRE_ACTES = 7  # actes d'una festa major més separats són una altra festa
DIES_RECOLLIDA = 365  # es recull amb antelació; la web només en mostra una part
MAX_DIES_EXPOSICIO = 92  # decisió del projecte: exposicions de 3 mesos com a màxim

# (nom, funció, només_si_té_tipus): en les agendes barrejades es descarta el que queda
# a «Altres» per evitar visites fixes, cursos i activitats no culturals.
# "serveis": moltes fitxes municipals només tenen un nom («Colmado Pop»), i el títol no permet saber-ne
# el tipus. Es queden a «Altres» excepte si semblen un servei, un esport o un taller per a adults.
FONTS = [
    ("Agenda Cultural de Catalunya (Generalitat)", o.generalitat, False),
    ("Calendari de fires de Catalunya (Generalitat)", o.fires, False),
    ("Diputació de Barcelona · Teatres i auditoris", partial(o.diba, "escenari"), False),
    ("Diputació de Barcelona · Turisme", partial(o.diba, "actesturisme_ca"), True),
    ("Diputació de Barcelona · Biblioteques", partial(o.diba, "actesbiblioteques_ca"), True),
    ("Diputació de Barcelona · Museus", partial(o.diba, "actesmuseus"), True),
    ("Diputació de Barcelona · Parcs naturals", partial(o.diba, "actesparcs"), True),
    ("Diputació de Barcelona · Exposicions", partial(o.diba, "exposicions"), False),
    ("Ajuntament de Girona", m.girona, True),
    ("Ajuntament d'Olot", m.olot, True),
    ("Ajuntament de Lloret de Mar", m.lloret, True),
    ("Ajuntament de Tàrrega", m.tarrega, True),
    ("Ajuntament de Sort", m.sort, True),
    ("Ajuntament d'Amposta", m.amposta, True),
    ("Ajuntament de Cervera", m.cervera, True),
    ("Ajuntament de Tarragona", o.tarragona, True),
    ("Ajuntament de Sant Feliu de Llobregat", o.sant_feliu, True),
    ("Ajuntament de Gavà", o.gava, True),
    ("Ajuntament de Castellar del Vallès", o.castellar, True),
    ("Consell Comarcal del Pla d'Urgell", o.pla_urgell, True),
    ("Xarxa de Teatres d'Ateneus de Catalunya (XTAC)", ent.xtac, False),
    ("SomSardana (Confederació Sardanista de Catalunya)", ent.somsardana, False),
    ("Joventuts Musicals de Catalunya", ent.joventuts_musicals, False),
    ("Webs municipals (directori)", dir_.recull, "serveis"),
]

# Fonts que només permeten l'ús no comercial. Si la web té cap ús comercial (promocions, patrocinis),
# s'han de treure de FONTS i esborrar-ne les activitats de la base global.
FONTS_NO_COMERCIALS = {"Joventuts Musicals de Catalunya"}


# Mostren només una part del futur: que hi deixi de sortir una activitat no vol dir que s'anul·li.
# Les activitats del directori porten el nom de cada ajuntament, que mai no és a fonts_correctes.
# Fonts sense web al directori. Les altres agafen el web oficial de l'ajuntament o del consell.
WEBS_FONTS = {
    "Agenda Cultural de Catalunya (Generalitat)": "https://agenda.cultura.gencat.cat/",
    "Calendari de fires de Catalunya (Generalitat)": "https://analisi.transparenciacatalunya.cat/d/vm32-przc",
    # Dades obertes amb llicència pròpia: es cita el conjunt de dades.
    "Ajuntament de Tarragona": "https://dadesobertes.seu-e.cat/dataset/tarragona-activitats-culturals-a-tarragona",
    "Ajuntament de Sant Feliu de Llobregat": "https://dadesobertes.seu-e.cat/dataset/sant-feliu-de-llobregat-llistat-d-esdeveniments-diaris",
    "Ajuntament de Gavà": "https://dadesobertes.seu-e.cat/dataset/gava-agenda-de-la-ciutat-agenda-de-la-ciudad",
    "Ajuntament de Castellar del Vallès": "https://dadesobertes.seu-e.cat/dataset/castellardelvalles-agenda-d-activitats-realitzades",
    "Consell Comarcal del Pla d'Urgell": "https://dadesobertes.seu-e.cat/dataset/ccpladurgell-agenda-cultural",
    # Entitats culturals
    "Xarxa de Teatres d'Ateneus de Catalunya (XTAC)": "https://xtac.ateneus.cat/",
    "SomSardana (Confederació Sardanista de Catalunya)": "https://somsardana.cat/",
    "Joventuts Musicals de Catalunya": "https://federacio.joventutsmusicals.cat/",  # l'avís demana enllaçar la portada
}

FONTS_PARCIALS = {"Ajuntament d'Olot", "Ajuntament de Lloret de Mar", "Ajuntament de Tàrrega",
                  "Ajuntament de Sort", "Ajuntament d'Amposta", "Ajuntament de Cervera"}


def processa(brut: dict, font: str, nomes_amb_tipus: bool | str, territori: Territori, desde, fins):
    titol = corregeix(brut["titol"])
    inici, fi = brut["inici"], brut["fi"] or brut["inici"]
    if not titol or not inici or inici > fins or fi < desde or fi < inici:
        return None, "fora_de_dates"
    if descartable(titol):
        return None, "no_cultural"
    # algunes fonts ja diuen el tipus; la descripció només es mira si el títol i les etiquetes no en diuen res
    tipus = brut.get("tipus") or classifica(titol, brut.get("etiquetes", ""), brut.get("descripcio", ""))
    # A les agendes municipals, els tallers per a adults solen ser cursos: només s'hi queden els infantils i familiars.
    if nomes_amb_tipus and tipus == "Tallers" and not es_infantil(titol, brut.get("etiquetes", ""), brut.get("descripcio", "")):
        return None, "sense_tipus" if nomes_amb_tipus is True else "no_cultural"
    if nomes_amb_tipus and tipus == "Altres" and not es_infantil(titol, brut.get("etiquetes", ""), brut.get("descripcio", "")):
        if nomes_amb_tipus is True:
            return None, "sense_tipus"
        if es_servei(titol):
            return None, "no_cultural"
    if tipus in ("Exposició", "Altres", "Fira", "Visites i sortides", "Tallers") and (fi - inici).days > MAX_DIES_EXPOSICIO:
        return None, "massa_llarga"  # s'assembla a l'oferta fixa, fora de l'abast del projecte
    lloc_geo = territori.situa(brut.get("lat"), brut.get("lon"), brut.get("municipi", ""))
    if not lloc_geo:
        return None, "sense_ubicacio"
    # Un cicle «del 2 d'octubre al 29 de gener» només és els dies que diu el text, no cada dia.
    hora = brut.get("hora", "")
    dies = dies_concrets(inici, fi, tipus, brut.get("horari", ""), brut.get("descripcio", ""))
    sessions = [[d.isoformat(), d.isoformat(), hora] for d in dies] if dies else [[inici.isoformat(), fi.isoformat(), hora]]
    return {
        "titol": titol[:180],
        "tipus": tipus,
        "infantil": es_infantil(titol, brut.get("etiquetes", ""), brut.get("descripcio", ""), tipus),
        "sessions": sessions,
        "lloc": brut.get("lloc", "")[:120],
        "adreca": brut.get("adreca", "")[:120],
        **lloc_geo,
        "font": brut.get("font", font),  # el directori indica cada ajuntament
        "url": re.sub(r"^www\.", "https://www.", brut.get("url", "").strip()),  # alguna font omet el protocol
        "gratuit": bool(brut.get("gratuit")),
    }, "ok"


def agrupa_sessions(activitats: list[dict]) -> list[dict]:
    """Uneix les funcions d'una mateixa activitat en un sol registre."""
    grups: dict[tuple, dict] = {}
    for a in activitats:
        clau = (normal(a["titol"]), a["municipi"], normal(a["lloc"]))
        if clau in grups:
            grups[clau]["sessions"].extend(s for s in a["sessions"] if s not in grups[clau]["sessions"])
        else:
            grups[clau] = a
    for a in grups.values():
        a["sessions"].sort()
    return list(grups.values())


def uneix_festes_majors(activitats: list[dict]) -> list[dict]:
    """Cada festa major és una sola activitat amb les seves dates i un enllaç al programa."""
    resta, festes = [], defaultdict(list)
    for a in activitats:
        (festes[a["municipi"]] if a["tipus"] == "Festa major" else resta).append(a)
    for municipi, actes in festes.items():
        actes.sort(key=lambda a: a["sessions"][0][0])
        bloc: list[dict] = []
        final = None
        for acte in actes + [None]:
            inici = acte["sessions"][0][0] if acte else None
            if bloc and (acte is None or inici > _mes_dies(final, DIES_ENTRE_ACTES)):
                resta.append(_festa_unica(bloc, municipi))
                bloc, final = [], None
            if acte:
                bloc.append(acte)
                f = max(s[1] for s in acte["sessions"])
                final = max(final, f) if final else f
    return resta


def _mes_dies(iso: str, dies: int) -> str:
    from datetime import date
    return (date.fromisoformat(iso) + timedelta(days=dies)).isoformat()


def _festa_unica(bloc: list[dict], municipi: str) -> dict:
    primer = min(s[0] for a in bloc for s in a["sessions"])
    darrer = max(s[1] for a in bloc for s in a["sessions"])
    base = dict(next((a for a in bloc if "festa major" in normal(a["titol"])[:40]), bloc[0]))
    if len(bloc) > 1:
        base["titol"] = f"Festa Major de {municipi}"
        base["lloc"] = ""
    base["sessions"] = [[primer, darrer, ""]]
    base["infantil"] = False
    base["id"] = min(a["id"] for a in bloc)
    return base


def elimina_duplicats(activitats: list[dict]) -> tuple[list[dict], int]:
    """Si dues fonts publiquen el mateix acte, es conserva el de la font prioritària."""
    per_clau = defaultdict(list)
    for a in activitats:
        per_clau[(a["municipi"], a["sessions"][0][0])].append(a)
    sortida, trets = [], 0
    for grup in per_clau.values():
        vistos: list[dict] = []
        for a in grup:
            ta = normal(a["titol"])
            duplicat = any(
                b["font"] != a["font"]
                and (ta in normal(b["titol"]) or normal(b["titol"]) in ta
                     or SequenceMatcher(None, ta, normal(b["titol"])).ratio() >= 0.82)
                for b in vistos
            )
            if duplicat:
                trets += 1
            else:
                vistos.append(a)
        sortida.extend(vistos)
    return sortida, trets


def desa_fonts(activitats: dict) -> None:
    """Totes les fonts de la base global, també les d'activitats passades: la web les cita totes."""
    webs = dir_.webs_per_font()
    comptes = Counter(a["font"] for a in activitats.values())
    fonts = []
    for nom, n in comptes.items():
        diputacio = nom.startswith("Diputació de Barcelona")
        web = WEBS_FONTS.get(nom) or ("https://dadesobertes.diba.cat/" if diputacio else webs.get(nom, ""))
        fonts.append({"font": nom, "web": web, "activitats": n, "local": nom.startswith(("Ajuntament", "Consell", "Entitat")),
                      "no_comercial": nom in FONTS_NO_COMERCIALS})
    fonts.sort(key=lambda f: normal(f["font"]))
    (DADES / "fonts.json").write_text(json.dumps(fonts, ensure_ascii=False, indent=0), "utf-8")


def desa_revisio(descartades: list[dict]) -> None:
    """Llista per revisar a mà què s'ha quedat fora. S'obre amb Excel."""
    carpeta = DADES.parent / "revisio"
    carpeta.mkdir(exist_ok=True)
    with (carpeta / "activitats_descartades.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, ["font", "motiu", "titol", "etiquetes", "data", "lloc", "municipi", "url"], delimiter=";")
        w.writeheader()
        w.writerows(sorted(descartades, key=lambda d: (d["font"], d["titol"])))


def nucli_del_titol(titol: str) -> str:
    """«Festa Major d'Estaron» → «Estaron»: el poble on és, dins d'un municipi amb diversos nuclis."""
    m_ = re.match(r"(?:Festes? Majors?|Fira|Aplec)\s+(?:de\s+|del\s+|d['’])?(?:la\s+|les\s+|el\s+)?([A-ZÀ-Ý][\w·'’-]+)", titol)
    return m_[1] if m_ else ""


def precisa_ubicacions(activitats: list[dict]) -> None:
    """Dona una ubicació exacta a les activitats sense coordenada fiable, si és possible."""
    geo = Geocodificador()
    resolts = 0
    for a in activitats:
        if a["aprox"]:
            punt = geo.busca(a["lloc"] or nucli_del_titol(a["titol"]), a["adreca"], a["municipi"])
            if punt:
                a["lat"], a["lon"], a["aprox"] = punt[0], punt[1], False
                resolts += 1
    geo.desa()
    pendents = sum(a["aprox"] for a in activitats)
    print(f"Ubicacions: {resolts} precisades, {pendents} aproximades, {geo.consultes} consultes noves", flush=True)


def main() -> int:
    desde = avui()
    fins = desde + timedelta(days=DIES_RECOLLIDA)
    territori = Territori()
    recollides: list[dict] = []
    informe = []
    descartades: list[dict] = []
    fonts_correctes: set[str] = set()

    for nom, funcio, nomes_amb_tipus in FONTS:
        comptes: Counter = Counter()
        fitxes_descartades = descartades
        estat = "correcta"
        try:
            for brut in funcio(desde, fins):
                fitxa, motiu = processa(brut, nom, nomes_amb_tipus, territori, desde, fins)
                comptes[motiu] += 1
                if fitxa:
                    recollides.append(fitxa)
                elif motiu in ("sense_tipus", "no_cultural"):
                    fitxes_descartades.append({
                        "font": nom, "motiu": motiu, "titol": brut["titol"], "etiquetes": brut.get("etiquetes", "")[:80],
                        "data": brut["inici"], "lloc": brut.get("lloc", ""), "municipi": brut.get("municipi", ""),
                        "url": brut.get("url", "")})
            fonts_correctes.add(nom)
        except NoPermes as e:
            estat = f"no permesa per robots.txt: {e}"
        except Exception as e:  # una font caiguda no ha d'aturar les altres
            estat = f"error: {e}"
            traceback.print_exc()
        informe.append({"font": nom, "estat": estat, **comptes})
        print(f"{nom}: {estat} {dict(comptes)}", flush=True)

    desa_revisio(descartades)
    recollides = agrupa_sessions(recollides)
    precisa_ubicacions(recollides)
    for a in recollides:
        base = f'{a["font"]}|{a["titol"]}|{a["municipi"]}|{a["lloc"]}'
        a["id"] = hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]

    # Base global: s'hi afegeix tot, i és d'on surt la base activa.
    global_ = magatzem.carrega()
    canvis = magatzem.fusiona(global_, recollides, fonts_correctes - FONTS_PARCIALS, desde.isoformat())
    if not global_:
        print("Cap font ha funcionat i la base global és buida: no es genera res.")
        return 1
    magatzem.desa(global_)

    fins_activa = (desde + timedelta(days=magatzem.DIES_ACTIVA)).isoformat()
    activitats = [a for a in magatzem.activa(global_, desde.isoformat(), fins_activa)
                  if not descartable(a["titol"])]
    # Ordre estable i per prioritat de font: entre duplicats, guanya la primera de FONTS.
    prioritat = {nom: i for i, (nom, *_) in enumerate(FONTS)}
    activitats.sort(key=lambda a: (prioritat.get(a["font"], len(FONTS)), a["id"]))
    activitats = uneix_festes_majors(activitats)
    activitats, duplicats = elimina_duplicats(activitats)
    activitats.sort(key=lambda a: (a["sessions"][0][0], a["titol"]))

    resum = {
        "actualitzat": desde.isoformat(),
        "total": len(activitats),
        "global": {"total": len(global_), **canvis,
                   "pes_kb": round(magatzem.GLOBAL.stat().st_size / 1024)},
        "duplicats_eliminats": duplicats,
        "per_tipus": {t: sum(a["tipus"] == t for a in activitats) for t in TIPUS},
        "per_provincia": dict(Counter(a["provincia"] for a in activitats).most_common()),
        "fonts": informe,
    }
    (DADES / "activitats.json").write_text(
        json.dumps({"actualitzat": desde.isoformat(), "activitats": activitats},
                   ensure_ascii=False, separators=(",", ":")), "utf-8")
    (DADES / "informe.json").write_text(json.dumps(resum, ensure_ascii=False, indent=1), "utf-8")
    desa_fonts(global_)
    with (DADES / "activitats.csv").open("w", newline="", encoding="utf-8-sig") as f:
        camps = ["titol", "tipus", "infantil", "inici", "fi", "hora", "lloc", "adreca", "municipi",
                 "comarca", "provincia", "lat", "lon", "aprox", "font", "url"]
        w = csv.DictWriter(f, camps, extrasaction="ignore")
        w.writeheader()
        for a in activitats:
            for s in a["sessions"]:
                w.writerow({**a, "inici": s[0], "fi": s[1], "hora": s[2]})
    print(json.dumps({k: v for k, v in resum.items() if k != "fonts"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
