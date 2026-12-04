"""Prepara els fitxers geogràfics (només cal tornar-lo a executar si canvien els límits).

Genera municipis.json i territori.json a partir de les dades oficials, i simplifica els
GeoJSON de l'ICGC perquè pesin menys a la web.
"""
from __future__ import annotations

import json
import lzma
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comu import DADES, descarrega  # noqa: E402

WFS = ("https://geoserveis.icgc.cat/servei/catalunya/divisions-administratives/wfs?service=WFS"
       "&version=2.0.0&request=GetFeature&outputFormat=GEOJSON&srsName=EPSG:4326"
       "&typeNames=divisions_administratives_wfs:divisions_administratives_{}_1000000")
MUNICIPIS = ("https://analisi.transparenciacatalunya.cat/resource/9aju-tpwc.json?"
             "$limit=1200&$select=codi,nom,nom_comarca,latitud,longitud")
PROVINCIES = {"08": "Barcelona", "17": "Girona", "25": "Lleida", "43": "Tarragona"}


def nom_natural(nom: str) -> str:
    if ", " not in nom:
        return nom
    base, article = nom.rsplit(", ", 1)
    return f"{article}{base}" if article.endswith("'") else f"{article} {base}"


def arrodoneix(anell: list) -> list:
    sortida = []
    for x, y, *_ in anell:
        p = [round(x, 3), round(y, 3)]
        if not sortida or sortida[-1] != p:
            sortida.append(p)
    return sortida if len(sortida) >= 4 else []  # illots massa petits per a aquesta escala


def simplifica(nom: str, camps: list[str]) -> dict:
    geo = json.loads(descarrega(WFS.format(nom)))
    sortida = {"type": "FeatureCollection", "features": []}
    for f in geo["features"]:
        g = f["geometry"]
        polis = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        # L'ICGC desa les parts separades com a anells d'un sol polígon: es conserven així
        # i tant el mapa com recull.py els interpreten amb la regla parell-senar.
        sortida["features"].append({
            "type": "Feature",
            "properties": {c: f["properties"][c] for c in camps},
            "geometry": {"type": "MultiPolygon",
                         "coordinates": [[r for r in (arrodoneix(a) for a in p) if r] for p in polis]},
        })
    (DADES / f"{nom}.geojson").write_text(json.dumps(sortida, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return sortida


def centre(feature: dict) -> tuple[float, float]:
    """Centroide de l'anell més gran."""
    millor, area_max = None, 0.0
    for a in (anell for poli in feature["geometry"]["coordinates"] for anell in poli):
        area = cx = cy = 0.0
        for (x0, y0), (x1, y1) in zip(a, a[1:]):
            f = x0 * y1 - x1 * y0
            area += f
            cx += (x0 + x1) * f
            cy += (y0 + y1) * f
        if abs(area) > area_max and area:
            area_max, millor = abs(area), (cy / (3 * area), cx / (3 * area))
    return round(millor[0], 4), round(millor[1], 4)


def desa_limits_municipis() -> int:
    """Límits municipals, només per validar coordenades: la web no els carrega."""
    geo = json.loads(descarrega(WFS.format("municipis")))
    sortida = {}
    for f in geo["features"]:
        g = f["geometry"]
        polis = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        anells = [[[round(x, 3), round(y, 3)] for x, y, *_ in a] for p in polis for a in p]
        sortida[nom_natural(f["properties"]["NOMMUNI"])] = [a for a in anells if len(a) >= 4]
    text = json.dumps(sortida, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    (DADES / "municipis_limits.json.xz").write_bytes(lzma.compress(text.encode("utf-8"), preset=9))
    return len(sortida)


def main() -> None:
    DADES.mkdir(exist_ok=True)
    print(f"{desa_limits_municipis()} límits municipals")
    comarques = simplifica("comarques", ["NOMCOMAR"])
    provincies = simplifica("provincies", ["NOMPROV"])

    municipis = []
    for m in json.loads(descarrega(MUNICIPIS)):
        provincia = PROVINCIES.get(m["codi"][:2])
        if provincia and m.get("latitud") and m.get("nom_comarca"):
            municipis.append({"nom": nom_natural(m["nom"]), "comarca": m["nom_comarca"], "provincia": provincia,
                              "lat": round(float(m["latitud"]), 5), "lon": round(float(m["longitud"]), 5)})
    municipis.sort(key=lambda m: m["nom"])
    (DADES / "municipis.json").write_text(json.dumps(municipis, ensure_ascii=False, separators=(",", ":")), "utf-8")

    territori = {
        "provincies": [dict(nom=f["properties"]["NOMPROV"], punt=centre(f)) for f in provincies["features"]],
        "comarques": [dict(nom=f["properties"]["NOMCOMAR"], punt=centre(f)) for f in comarques["features"]],
    }
    (DADES / "territori.json").write_text(json.dumps(territori, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"{len(municipis)} municipis, {len(territori['comarques'])} comarques, {len(territori['provincies'])} províncies")


if __name__ == "__main__":
    main()
