"""Eines compartides: descàrrega respectuosa, dates, text i geografia."""
from __future__ import annotations

import html
import json
import lzma
import math
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ARREL = Path(__file__).resolve().parent.parent
DADES = ARREL / "dades"
USER_AGENT = "mapa-cultural/1.0 (agenda cultural de Catalunya sense afany de lucre)"
ESPERA_DEFECTE = 1.0

_robots: dict[str, urllib.robotparser.RobotFileParser] = {}
_torns: dict[str, float] = {}  # quan es pot tornar a demanar a cada web
_cadenat = threading.Lock()


class NoPermes(Exception):
    """El robots.txt de la web no permet llegir aquesta adreça."""


class SenseTemps(Exception):
    """Respectar el retard del web faria passar l'hora límit: es deixa per a un altre dia."""


def _robots_de(url: str) -> urllib.robotparser.RobotFileParser:
    parts = urllib.parse.urlsplit(url)
    host = f"{parts.scheme}://{parts.netloc}"
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(f"{host}/robots.txt", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as r:
                rp.parse(r.read().decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                rp.disallow_all = True
            else:
                rp.allow_all = True
        except OSError:
            rp.allow_all = True
        _robots[host] = rp
    return _robots[host]


def descarrega(url: str, timeout: int = 120, fins: float | None = None) -> bytes:
    """Baixa una adreça només si el robots.txt ho permet, i n'espera el retard.

    El torn es reserva abans d'esperar: dos fils mai no toquen el mateix web alhora.
    `fins` (time.monotonic) és l'hora límit: si el torn arriba més tard, plega sense esperar.
    """
    rp = _robots_de(url)
    if not rp.can_fetch(USER_AGENT, url):
        raise NoPermes(url)
    host = urllib.parse.urlsplit(url).netloc
    retard = float(rp.crawl_delay(USER_AGENT) or ESPERA_DEFECTE)
    with _cadenat:
        ara = time.monotonic()
        torn = max(ara, _torns.get(host, 0.0))
        if fins is not None and torn > fins:
            raise SenseTemps(url)
        _torns[host] = torn + retard
    if torn > ara:
        time.sleep(torn - ara)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    finally:
        with _cadenat:
            _torns[host] = max(_torns[host], time.monotonic() + retard)


def avui() -> date:
    """Data a Catalunya (aproximació suficient: UTC+1)."""
    return (datetime.now(timezone.utc) + timedelta(hours=1)).date()


def net(text) -> str:
    """Treu HTML i espais sobrers."""
    if text is None:
        return ""
    t = re.sub(r"<[^>]+>", " ", str(text))
    t = html.unescape(html.unescape(t))  # alguns canals escapen el text dues vegades
    t = re.sub(r"\s+", " ", t).strip()
    return "" if t.upper() == "NULL" else t


def normal(text: str) -> str:
    """Minúscules sense accents, per comparar textos."""
    t = unicodedata.normalize("NFD", (text or "").lower().replace("·", "").replace("l.l", "ll"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def data_de(valor) -> date | None:
    v = net(valor)
    if not v:
        return None
    m = re.match(r"^(\d{4})(\d{2})(\d{2})(\d{6})?$", v)
    if m:
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
    else:
        m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", v)
        if m:
            y, mo, d = int(m[1]), int(m[2]), int(m[3])
        else:
            m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", v)
            if not m:
                return None
            y, mo, d = int(m[3]), int(m[2]), int(m[1])
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def hora_de(valor) -> str:
    """Retorna HH:MM, o buit si no n'hi ha o és una mitjanit de reompliment."""
    v = net(valor)
    m = re.match(r"^\d{8}(\d{2})(\d{2})\d{2}$", v)
    if not m:
        m = re.search(r"(?:^|[T\s])([01]?\d|2[0-3])[:.](\d{2})(?::\d{2})?(?:\s*h)?", v)
    if not m:
        return ""
    h = f"{int(m[1]):02d}:{m[2]}"
    return "" if h == "00:00" else h


def hora_de_text(valor) -> str:
    """Primera hora d'un text lliure: «20 h», «12.30 h», «a les 19:00»."""
    m = re.search(r"\b([01]?\d|2[0-3])(?:[.:]([0-5]\d))?\s*h\b|\b([01]?\d|2[0-3]):([0-5]\d)\b", net(valor))
    if not m:
        return ""
    return f"{int(m[1] or m[3]):02d}:{m[2] or m[4] or '00'}"


def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


class Territori:
    """Situa punts dins dels límits oficials de províncies, comarques i municipis."""

    def __init__(self):
        self.comarques = self._poligons("comarques.geojson", "NOMCOMAR")
        self.provincies = self._poligons("provincies.geojson", "NOMPROV")
        self.municipis = json.loads((DADES / "municipis.json").read_text("utf-8"))
        limits = json.loads(lzma.decompress((DADES / "municipis_limits.json.xz").read_bytes()))
        self.limits = {normal(nom): anells for nom, anells in limits.items()}
        self.per_nom: dict[str, dict] = {}
        for m in self.municipis:
            self.per_nom[normal(m["nom"])] = m
            sense = re.sub(r"^(el|la|els|les|l|s|sa)\s+", "", normal(m["nom"]))
            self.per_nom.setdefault(sense, m)
            coma = m["nom"].split(",")
            if len(coma) == 2:
                self.per_nom[normal(f"{coma[1]} {coma[0]}")] = m
                self.per_nom.setdefault(normal(coma[0]), m)

    @staticmethod
    def _poligons(fitxer: str, camp: str) -> list:
        geo = json.loads((DADES / fitxer).read_text("utf-8"))
        sortida = []
        for f in geo["features"]:
            g = f["geometry"]
            polis = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            xs = [p[0] for poli in polis for anell in poli for p in anell]
            ys = [p[1] for poli in polis for anell in poli for p in anell]
            sortida.append((f["properties"][camp], polis, (min(xs), min(ys), max(xs), max(ys))))
        return sortida

    @staticmethod
    def _dins(x: float, y: float, anell: list) -> bool:
        dins = False
        j = len(anell) - 1
        for i, (xi, yi, *_) in enumerate(anell):
            xj, yj = anell[j][0], anell[j][1]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                dins = not dins
            j = i
        return dins

    def _busca(self, capa: list, lat: float, lon: float) -> str | None:
        for nom, polis, (x0, y0, x1, y1) in capa:
            if x0 <= lon <= x1 and y0 <= lat <= y1:
                # Regla parell-senar: serveix tant per a parts separades com per a forats.
                if sum(self._dins(lon, lat, anell) for poli in polis for anell in poli) % 2:
                    return nom
        return None

    def municipi_per_nom(self, nom: str) -> dict | None:
        n = normal(nom)
        if not n:
            return None
        exacte = self.per_nom.get(n) or self.per_nom.get(re.sub(r"^(el|la|els|les|l|s|sa)\s+", "", n))
        if exacte:
            return exacte
        # «Calonge» → «Calonge i Sant Antoni», només si no hi ha ambigüitat.
        candidats = {id(m): m for k, m in self.per_nom.items() if k.startswith(n + " i ")}
        return next(iter(candidats.values())) if len(candidats) == 1 else None

    def mes_proper(self, lat: float, lon: float) -> dict:
        return min(self.municipis, key=lambda m: (m["lat"] - lat) ** 2 + ((m["lon"] - lon) * 0.75) ** 2)

    def fora_del_municipi(self, m: dict, lat: float, lon: float, marge_km: float = 2.0) -> bool:
        """Cert si el punt cau clarament fora del municipi que indica la font."""
        anells = self.limits.get(normal(m["nom"]))
        if not anells or sum(self._dins(lon, lat, a) for a in anells) % 2:
            return False
        # Límits generalitzats: un punt tocant al límit no es considera erroni.
        return min(distancia_km(lat, lon, y, x) for a in anells for x, y in a) > marge_km

    def situa(self, lat, lon, nom_municipi: str = "") -> dict | None:
        """Retorna municipi/comarca/província i coordenades; None si és fora de Catalunya."""
        m = self.municipi_per_nom(nom_municipi)
        aprox = False
        try:
            lat, lon = float(lat), float(lon)
            if not (40.4 < lat < 42.95 and 0.1 < lon < 3.4):
                raise ValueError
        except (TypeError, ValueError):
            if not m:
                return None
            lat, lon, aprox = m["lat"], m["lon"], True
        else:
            if m and self.fora_del_municipi(m, lat, lon):
                lat, lon, aprox = m["lat"], m["lon"], True
        comarca = self._busca(self.comarques, lat, lon)
        provincia = self._busca(self.provincies, lat, lon)
        if not comarca or not provincia:
            # Punts a la costa, just fora del polígon simplificat: el municipi conegut mana.
            if not m:
                prop = self.mes_proper(lat, lon)
                if distancia_km(lat, lon, prop["lat"], prop["lon"]) > 6:
                    return None
                m = prop
            comarca, provincia = m["comarca"], m["provincia"]
        return {
            "municipi": (m or self.mes_proper(lat, lon))["nom"],
            "comarca": comarca,
            "provincia": provincia,
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "aprox": aprox,
        }
