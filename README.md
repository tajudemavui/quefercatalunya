# Mapa Cultural de Catalunya

Web amb l'oferta cultural temporal de Catalunya: festes majors, concerts, espectacles,
contacontes, fires i altres activitats.

## Publicar-la a GitHub

1. Crea un repositori públic a GitHub.
2. Puja-hi **el contingut** de la carpeta `WEB_CULTURAL`, incloent-hi `.github`. El fitxer
   `index.html` ha de quedar a l'arrel del repositori.
3. A **Settings → Pages**, a *Source*, tria **Deploy from a branch**, la branca `main` i la
   carpeta `/ (root)`. Al cap d'uns minuts, GitHub et mostrarà l'adreça de la web.
4. A la pestanya **Actions**, activa els workflows si t'ho demana i executa
   **Actualitza les activitats** una primera vegada amb *Run workflow*.

A partir d'aquí, les dades s'actualitzen soles cada dia. GitHub pot desactivar les tasques
programades si un repositori passa 60 dies sense activitat: si les dades deixen d'actualitzar-se,
revisa la pestanya Actions.

## Com està organitzat

| Carpeta o fitxer | Contingut |
| --- | --- |
| `index.html`, `assets/` | La web |
| `vendor/` | Llibreries del mapa: Leaflet i Leaflet.markercluster |
| `dades/activitats.json` | Base de dades **activa**: la que llegeix la web |
| `dades/activitats.csv` | La base activa, per obrir-la amb Excel |
| `dades/global/activitats_global.json.xz` | Base de dades **global**: tot l'històric, comprimit |
| `dades/informe.json` | Resultat de la darrera recollida, font per font |
| `dades/geocodis.json` | Ubicacions ja consultades a l'ICGC, per no repetir consultes |
| `dades/municipis_limits.json.xz` | Límits municipals per validar coordenades (la web no el carrega) |
| `dades/directori_fonts.json` | Revisió dels 947 ajuntaments: web, avís legal i canal d'agenda |
| `dades/cau_fitxes.json` | Dates ja llegides de les fitxes municipals, per no repetir consultes |
| `recollida/` | Programes que recullen, classifiquen i netegen les dades |
| `FONTS.md` | Estat de cada font: activa, pendent o exclosa |

## Provar-la a l'ordinador

La web s'ha d'obrir amb un petit servidor, no fent doble clic a `index.html`:

```
python -m http.server 8000
```

Després, obre `http://localhost:8000` al navegador.

## Actualitzar les dades a mà

```
python recollida/recull.py
```

No cal instal·lar res més que Python. Si una font falla, les altres continuen, i el resultat
queda a `dades/informe.json`.

## Les dues bases de dades

- **Global:** s'hi guarda tot el que es recull, amb fins a un any d'antelació, i les activitats
  passades no se n'esborren mai. La web no la fa servir.
- **Activa:** es regenera cada dia a partir de la global. Només conté els pròxims 45 dies, de manera
  que el passat desapareix i les activitats futures s'activen soles quan els toca.

Si una font deixa de publicar una activitat futura, es considera possiblement anul·lada: surt de la
base activa, queda marcada com a `retirada` a la global i torna a sortir si reapareix. Si la font ha
fallat, o retorna menys de la meitat del previst, no es retira res.

Per comprovar aquest comportament: `python recollida/test_magatzem.py`

## Normes de recollida

- Només es fan servir dades amb reutilització permesa. Abans de cada descàrrega es comprova el
  `robots.txt` de la web i es respecta el temps d'espera que indiqui.
- De cada activitat es guarden les dades bàsiques i l'enllaç a l'origen.
- Les exposicions de més de 3 mesos i l'oferta fixa queden fora.

## Revisar què queda fora

Cada recollida genera `revisio/activitats_descartades.csv`, que no es publica. Obre'l amb Excel i filtra per
la columna `font`. La columna `motiu` indica `sense_tipus` (no s'ha reconegut el tipus) o `no_cultural`.

Per afegir una font, crea'n el connector a `recollida/connectors/oficials.py`, afegeix-la a la
llista `FONTS` de `recollida/recull.py` i anota-la a `FONTS.md`.
