"""Decideix el tipus d'activitat, si és per a públic infantil i si s'ha de descartar."""
from __future__ import annotations

import re

from comu import normal

TIPUS = [
    "Festa major", "Concert", "Espectacle", "Contacontes", "Correbars", "Festa alternativa",
    "Concurs", "Cultura popular", "Festival", "Fira", "Exposició",
    "Ball", "Cinema", "Tallers", "Visites i sortides", "Xerrades i llibres", "Altres",
]

# L'ordre importa: guanya la primera regla que coincideix amb el títol.
REGLES_TITOL = [
    ("Correbars", r"\bcorre ?bars?\b|\bcorrebar|\bruta de bars\b|\bbici ?crucis\b|\bbici ?rucis\b"),
    ("Contacontes", r"\bconta ?contes\b|\bcuenta ?cuentos\b|\bhora del conte\b|\bl hora del conte\b"
                    r"|\bsac de rondalles\b|\bcontes? (per|a la|infantil)|\bnarracio oral\b"),
    # Inclou els actes solts («Concert de Festa Major»): recull.py els uneix en una sola activitat.
    ("Festa major", r"\b(festa major|festes majors|fiesta mayor|festa gran)\b"),
    ("Exposició", r"^(inauguracio de l )?(exposicio|exposicions)\b"),
    ("Fira", r"^(\d+\w* |[xivlc]+ |la |les )?(fira|fires)\b"),
    ("Festa alternativa", r"\bfesta alternativa\b|\bfestes alternatives\b|\brave\b|\bfesta jove\b"
                          r"|\bfesta popular jove\b|\bnit jove\b"),
    ("Concurs", r"\bconcurs\b|\bcertamen\b|\bcampionat de (cuina|truites|allioli|paelles)\b"),
    ("Fira", r"\bfira\b|\bfires\b|\bmercat de nadal\b|\bmercat medieval\b|\bmercat d artesania\b"
             r"|\bmercat artesa\b|\bmercat de les? \w+\b"),
    ("Contacontes", r"\bcontes\b|\bconte teatralitzat\b"),  # després de Concurs: «Concurs de contes» és un concurs
    ("Festival", r"\bfestival\b"),
    # Abans que els tipus d'escena: «Taller de teatre», «Xerrada sobre jazz» o «Visita guiada a l'exposició».
    ("Tallers", r"\btallers?\b|\bbibliolab\b"),
    ("Xerrades i llibres", r"\bxerrad|\bconferencia|\btaula rodona\b|\btertulia|\bpresentacio (del |de )?llibre"
                           r"|\bpoesia\b|\bpoetic|\bcol loqui\b|\bdebat\b|\bl autora?\b|\baula de cultura\b"),
    # «La visita del Patge Reial» o «dels Reis» és Cultura popular, no una visita guiada.
    ("Visites i sortides", r"\bvisita\b(?! (del|dels|de la|de l) (patge|reis|rei|pare noel|tio|carter|reials?)\b)|\bvisites\b|\bguiada\b|\bguiades\b|\bruta\b|\brutes\b|\bitinerari|\bexcursio"
                           r"|\bsortida\b|\bsortides\b|\bpassejad"),
    ("Cinema", r"\bcine\b|\bcinema\b|\bcineclub\b|\bcineforum\b|\bcinexic\b|\bcinemaviu\b|\bcicle gaudi\b"
               r"|\bdocumental\b|\bprojeccio\b|\bpellicul|\bcurtmetratge|\bversio original\b"),
    ("Cultura popular", r"\bgegants\b|\bgeganter|\bgegantons\b|\bcastellers?\b|\bdiables\b|\bcorrefoc\b|\bsardan|\bcercavila\b"
                        r"|\bpessebre\b|\bcaga tio\b|\bcavalcada\b|\bcarnestoltes\b|\bcastanyada\b"
                        r"|\bball de bastons\b|\bball de gitanes\b|\bcolla\b|\bpatge reial\b|\btradicional\b|\bfolk\b"
                        r"|\baplec\b|\bcorrellengua\b|\bfesta de\b|\bfestes de\b|\bfesta del\b"
                        r"|\btradijam\b|\bcaramelles\b|\bhavaneres\b|\besbart\b|\bbestiari\b|\bcultura popular\b"),
    ("Exposició", r"\bexposicio\b|\bexposicions\b|\bmostra (de |d )(fotografi|pintur|art\b|escultur)"),
    ("Concert", r"^musica\b|\bconcert\b|\bconcerts\b|\brecital\b|\bcantada\b|\bjam session\b|\bbig band\b"
                r"|\borquestra\b|\bcoral\b|\bjazz\b|\bgospel\b"
                r"|\baudicio\b|^cor\b|\bcor de (cambra|veus|gospel|noies|nois|homes|dones|nens)\b|\bbanda\b"
                r"|\brock\b|\bblues\b|\bstreet music\b|\bvermut musical\b"),
    ("Espectacle", r"\bteatre\b|\bdansa\b|\bcirc\b|\bmonolegs?\b|\btitelles\b|\btitella\b|\bopera\b|\bmusical\b"
                   r"|\bespectacle\b|\bcomedia\b|\bmagia\b|\bclown\b|\bpastorets\b|\bsarsuela\b"
                   r"|\bimpro\b|\bimproshow\b|\bimprovisacio\b|\bhumor\b|\bcabaret\b|\b(video)?mapping\b"),
    ("Ball", r"\bballs?\b|\bballada\b|\bballades\b"),  # al final: «ball de bastons» i les sardanes ja són Cultura popular
]

# Etiquetes de les fonts, per si el títol no diu res.
REGLES_ETIQUETA = [
    ("Contacontes", r"hora del conte|contacontes"),
    ("Festival", r"\bfestivals?\b"),
    ("Concert", r"concerts?|musica|opera"),
    ("Espectacle", r"teatre|dansa|\bcirc\b|espectacles?\b|arts esceniques|titelles"),
    ("Exposició", r"exposicio|exposicions"),
    ("Fira", r"\bfires\b|mercats"),
    ("Cultura popular", r"festes|cultura popular|tradicions|^ball$"),
    ("Cinema", r"cinema|audiovisual"),
    ("Xerrades i llibres", r"conferencies|xerrades|literatura|llibres"),
    ("Visites i sortides", r"\bvisites\b|\brutes\b"),
    ("Tallers", r"\btallers?\b"),
]

# Descripció, només si el títol i les etiquetes no diuen res. Paraules molt clares: les descripcions parlen de moltes coses.
REGLES_DESCRIPCIO = [
    ("Contacontes", r"\bconta ?contes\b|\bhora del conte\b|\bnarracio oral\b"),
    ("Concert", r"\bconcerts?\b|\brecital\b|\bmusica en (directe|viu)\b|\bcantautor"
                r"|\bactuar(a|an|à)\b.{0,120}\b(music|musiques|grup|banda|cantant|cantautora?|cor|orquestra)\b"
                r"|\b(grup|banda|formacio) (musical|de musica)\b"),
    ("Espectacle", r"\bobra de teatre\b|\bespectacle\b|\bcompanyia de (teatre|dansa|circ)\b|\btitelles\b|\bmonoleg\b"),
    ("Cultura popular", r"\bsardanes\b|\bgegants\b|\bcastellers\b|\bcorrefoc\b|\bcercavila\b|\bball de bastons\b"),
    ("Exposició", r"^.{0,60}\bexposicio\b"),
]
# La descripció no val si el títol ja diu que és una altra cosa, o si la descripció barreja activitats.
TITOL_SENSE_DESCRIPCIO = re.compile(
    r"\bxerrada\b|\bconferencia|\btaller|\bpresentacio\b|\btaula rodona\b|\bconversa|\btertulia\b|\bmercat|\bmarket\b"
    r"|\bvisita|\bportes obertes\b|\bdocumental\b|\bprojeccio\b|\bcinema\b|\bcineclub\b|\bclub\b|\bcurs\b|\bjornada\b"
    r"|\bacte institucional\b|\bmanifest\b|\bagenda\b|\bprograma\b|\bnadals?\b|\bpujada\b|\bcursa\b|\bcaminada\b|\b25n\b"
    r"|\bparlem\b|\barxiu\b"
)
DESCRIPCIO_BARREJADA = re.compile(
    r"\bconferenci|\bxerrad|\btallers?\b|\bpresentacio(ns)? (del|de|dels) llibres?\b|\bmercats?\b|\bmarket\b"
    r"|\bgastronomi|\btastos?\b|\bcursa\b|\batletisme\b|\bmanifest\b|\bactivitats (culturals|diverses)\b"
)
LLARGADA_DESCRIPCIO = 250

COMPILAT_TITOL = [(t, re.compile(r)) for t, r in REGLES_TITOL]
COMPILAT_ETIQUETA = [(t, re.compile(r)) for t, r in REGLES_ETIQUETA]
COMPILAT_DESCRIPCIO = [(t, re.compile(r)) for t, r in REGLES_DESCRIPCIO]

# Activitats que no són oferta cultural temporal.
DESCARTA = re.compile(
    r"\bbibliobus\b|\bdonacio de (sang|plasma)\b|\bcampanya donacio\b|\bple municipal\b"
    r"|\bcalendari\b|\bconsell (de|municipal)\b|\baules d estudi\b|\baules estudi\b"
    r"|\bpartit\b|\bentrenament\b|\bassemblea\b|\bcurs de\b|\bformacio\b|\bclub de lectura\b"
    r"|\bpresentacio oficial dels equips\b|\bhorari\b|\bservei de\b"
    r"|\bactivitats esportives\b|\bcompeticio\b|\bcros ciutat\b|\bexposicio permanent\b"
    r"|\bdeixalleria\b|\brenovacio\b.*\bdni\b|\bdni\b|\bconsultori\b|\bmarxa nordica\b|\bpagament\b"
    # Actes institucionals i reivindicatius: no són oferta cultural (decisió del 2026-11-19).
    r"|\bacte institucional\b|\bactes institucionals\b|\bmanifest\b|\bmanifestacio\b|\bprotesta\b|\bmobilitzacio\b"
    r"|\bconcentracio\b(?! (de |d )(puntaires|gegants|bestiari|colles|motos|cotxes))|\bminut de silenci\b|\bofrena floral\b"
    r"|\bvaga\b|\bcassolada\b"
    # Actes anul·lats, en qualsevol tipus.
    r"|\bcancel|\bsuspes\b|\bajornat\b|\bes posposa\b"
    # Enllaços de navegació i avisos que es colen a les agendes municipals.
    r"|^(setmana|mes) (anterior|seguent)\b|^llegir mes\b|^(llegir|veure|mes) (mes|info|informacio)$|^agenda rss$"
    r"|^com arribar$|^consistori$|^altres activitats$|^(activitats|agenda|conferencies|exposicions)$"
    r"|\bavis d interrupcio\b|\bsubministrament (electric|d aigua|de gas)\b|\btall (de subministrament|de llum|d aigua)\b"
)

# Les agendes municipals barregen la cultura amb serveis, esports i salut. Només s'aplica al que queda a «Altres».
SERVEIS = re.compile(
    r"\batencio (personal|ciutadana|al public)\b|\boficina\b|\boac\b|\bbanca\b|\bcaixabank\b|\bbbva\b|\bbanc sabadell\b"
    r"|\bserveis? municipal|\bmercat (municipal|setmanal)\b|\bmercat de la placa\b|\bple (ordinari|extraordinari)\b"
    r"|\bsessio (ordinaria|extraordinaria|informativa)\b|\bportes obertes\b|\bescola bressol\b|\brecollida\b"
    r"|\bvacunacio\b|\bhabitatge\b|\bocupacio\b|\bpreinscripcio\b|\bcasal d estiu\b|\bcasals d estiu\b"
    r"|\bagenda setmanal\b"
    r"|\bcursa\b|\bciclocros\b|\bcaminada\b|\bpetanca\b|\bcarpfishing\b|\bbtt\b|\bduatlo\b|\btriatlo\b"
    r"|\bfutbol\b|\bbasquet\b|\bgimnastica\b|\bioga\b|\bpilates\b|\bactiva t\b|\balimentacio\b|\bdeslletament\b"
    r"|^(nadal|sant esteve|cap d any|reis|tots sants|m interessa)\b"
    r"|\btall de\b|\bbatuda\b|\bcapsula salut\b|\bpunt de l aigua\b"
    r"|\bl ajuntament\b|\baprova\b|\bcelebrara\b|\bprepareu vos\b"  # notícies colades a la pàgina d'agenda
)

INFANTIL = re.compile(
    r"\binfantil(s)?\b|\bper a (nens|infants|families|la canalla)\b|\bfamiliars?\b|\bfamilies\b"
    r"|\bcanalla\b|\bpetita infancia\b|\bnadons\b|\bpublic familiar\b"
)
EDAT = re.compile(r"\b(?:a partir de|edat recomanada|edat|per a (?:nens|infants) de|de)\s+(\d{1,2})\s+"
                  r"(?:a \d{1,2}\s+)?anys\b(?! de durada)")
EDAT_EXPLICITA = re.compile(r"\ba partir de \d|\bedat\b|\bper a (?:nens|infants)\b|\bde \d{1,2} a \d{1,2} anys\b")


# Errades d'escriptura que venen de les fonts.
CORRECCIONS = {"Veprades": "Vesprades", "veprades": "vesprades"}


def corregeix(titol: str) -> str:
    titol = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+", " ", titol)  # emoticones
    titol = re.sub(r"\s+", " ", titol).strip()
    for errada, bona in CORRECCIONS.items():
        titol = re.sub(rf"\b{errada}\b", bona, titol)
    return titol


def classifica(titol: str, etiquetes: str = "", descripcio: str = "") -> str:
    """Primer el títol, després les etiquetes i, només si encara és «Altres», la descripció."""
    t = normal(titol)
    for tipus, regla in COMPILAT_TITOL:
        if regla.search(t):
            return tipus
    e = normal(etiquetes)
    for tipus, regla in COMPILAT_ETIQUETA:
        if regla.search(e):
            return tipus
    d = normal(descripcio[:LLARGADA_DESCRIPCIO])
    if not d or TITOL_SENSE_DESCRIPCIO.search(t) or DESCRIPCIO_BARREJADA.search(d):
        return "Altres"
    trobats = {tipus for tipus, regla in COMPILAT_DESCRIPCIO if regla.search(d)}
    return trobats.pop() if len(trobats) == 1 else "Altres"  # si hi ha dos tipus, no se sap quin és


def descartable(titol: str) -> bool:
    return bool(DESCARTA.search(normal(titol)))


def es_servei(titol: str) -> bool:
    return bool(SERVEIS.search(normal(titol)))


def es_infantil(titol: str, etiquetes: str = "", descripcio: str = "", tipus: str = "") -> bool:
    if tipus == "Contacontes":
        return True
    if INFANTIL.search(normal(f"{titol} {etiquetes}")):
        return True
    d = normal(descripcio)
    if re.search(r"\bpublic (infantil|familiar)\b|\bactivitat familiar\b|\bper a tota la familia\b", d):
        return True
    m = EDAT.search(d)
    return bool(m and int(m[1]) <= 8 and EDAT_EXPLICITA.search(m[0]))
