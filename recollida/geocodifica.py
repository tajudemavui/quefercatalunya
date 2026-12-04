"""Busca l'adreça exacta d'un equipament amb el geocodificador públic de l'ICGC.

Els resultats es guarden a dades/geocodis.json, per no repetir mai la mateixa consulta.
"""
from __future__ import annotations

import json
import urllib.parse

from comu import DADES, descarrega, normal

CAU = DADES / "geocodis.json"
URL = "https://eines.icgc.cat/geocodificador/cerca?"


class Geocodificador:
    def __init__(self):
        self.cau: dict = json.loads(CAU.read_text("utf-8")) if CAU.exists() else {}
        self.consultes = 0

    def _consulta(self, text: str, municipi: str):
        url = URL + urllib.parse.urlencode({"text": f"{text}, {municipi}", "size": 3})
        try:
            dades = json.loads(descarrega(url, timeout=30))
        except Exception as e:
            print(f"Geocodificador: {e}", flush=True)
            return "error"
        self.consultes += 1
        for f in dades.get("features", []):
            p = f["properties"]
            # Només serveix un equipament o adreça del municipi correcte, no el municipi mateix.
            if normal(p.get("municipi", "")) == normal(municipi) and normal(p.get("nom", "")) != normal(municipi):
                x, y = f["geometry"]["coordinates"][:2]
                return [round(y, 5), round(x, 5)]
        return None

    def busca(self, lloc: str, adreca: str, municipi: str):
        """Retorna [lat, lon] o None. Primer prova l'equipament i després l'adreça."""
        for text in (lloc, adreca):
            if not text:
                continue
            clau = normal(f"{text}|{municipi}")
            if clau not in self.cau:
                r = self._consulta(text, municipi)
                if r == "error":  # no es guarda: es tornarà a provar el proper dia
                    return None
                self.cau[clau] = r
            if self.cau[clau]:
                return self.cau[clau]
        return None

    def desa(self) -> None:
        CAU.write_text(json.dumps(self.cau, ensure_ascii=False, separators=(",", ":"), sort_keys=True), "utf-8")
