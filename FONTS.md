# Estat de les fonts

Revisió: 6 de novembre de 2026.

## Actives

| Font | Cobertura | Llicència |
| --- | --- | --- |
| Agenda Cultural de Catalunya (Generalitat) | Tot Catalunya | Llicència oberta de la Generalitat |
| Diputació de Barcelona: teatres, turisme, biblioteques, museus, parcs i exposicions | Província de Barcelona | CC BY 4.0 |
| Calendari de fires de Catalunya (Generalitat) | Tot Catalunya; sense salons professionals | Llicència oberta de la Generalitat |
| Ajuntament de Girona | Girona | Reutilització amb Creative Commons; cal confirmar-ne el tipus abans d'activar promocions |
| Ajuntament de Tàrrega | Tàrrega | CC0 |
| Ajuntament de Cervera | Cervera | L'avís legal permet reutilitzar la informació pública, també comercialment, citant la font i la data d'actualització, sense dades personals ni continguts de tercers |
| Ajuntament de Lloret de Mar | Lloret de Mar | L'avís legal només restringeix nom i logotip |
| Ajuntament d'Amposta | Amposta | L'avís legal no hi posa restriccions |
| Ajuntament d'Olot | Olot | Canal RSS públic; no s'ha trobat avís legal |
| Ajuntament de Sort | Sort | Canal RSS públic; no s'ha trobat avís legal |
| Ajuntament de Tarragona | Tarragona | Dades obertes (dadesobertes.seu-e.cat), CC BY |
| Ajuntament de Sant Feliu de Llobregat | Sant Feliu de Llobregat | Dades obertes (dadesobertes.seu-e.cat), CC BY |
| Ajuntament de Gavà | Gavà | Dades obertes (dadesobertes.seu-e.cat), CC0. El web municipal prohibeix copiar: només es fa servir el conjunt de dades |
| Ajuntament de Castellar del Vallès | Castellar del Vallès | Dades obertes (dadesobertes.seu-e.cat), CC BY |
| Consell Comarcal del Pla d'Urgell | Pla d'Urgell | Dades obertes (dadesobertes.seu-e.cat), CC BY. El web del Consell prohibeix copiar: només es fa servir el conjunt de dades |

Cartografia i límits: Institut Cartogràfic i Geològic de Catalunya (CC BY 4.0).

## Entitats culturals

Revisió legal del 18 de novembre de 2026. El detall de les 30 entitats revisades és a `fonts_no_aptes/fonts_no_aptes.xlsx`
(full «Entitats candidates»), fora de `WEB_CULTURAL`.

| Font | Cobertura | Condicions | Com es llegeix |
| --- | --- | --- | --- |
| Xarxa de Teatres d'Ateneus de Catalunya (XTAC) | Ateneus de tot Catalunya | Sense avís legal: cal revisar-ho a mà abans de publicar | Pàgina «Activitats XTAC» (la `wp-json` és prohibida pel `robots.txt`) |
| SomSardana (Confederació Sardanista de Catalunya) | Tot Catalunya | Sense avís legal: cal revisar-ho a mà abans de publicar | Cercador de l'agenda, per setmanes |
| Joventuts Musicals de Catalunya | 40 entitats locals | **Només ús no comercial**: l'avís autoritza l'ús no comercial citant-la i enllaçant-ne la portada | Agenda de gires i fitxa de cada gira |

**Fonts no comercials:** són a `FONTS_NO_COMERCIALS` (`recollida/recull.py`) i porten `"no_comercial": true` a
`dades/fonts.json`. Si la web té cap ús comercial, s'han de treure de `FONTS` i esborrar-ne les activitats de la base global.

Revisades però sense agenda llegible (2026-11-18): Federació de Diables i Dimonis (agenda buida; només ús no comercial),
Federació Catalana d'Entitats Corals (l'agenda no té les dades en text), Tradicionàrius (web fora de servei per seguretat;
tornar-ho a provar), Xarxa de Museus d'Art de Catalunya (només notícies).

## Webs municipals

`recollida/descobreix.py` revisa cada mes la web dels ajuntaments, consells comarcals i EMD: `robots.txt`, avís legal i canal d'agenda.
El resultat de cada municipi és a `dades/directori_fonts.json`. Només s'hi llegeixen els webs on l'avís legal permet
la reutilització o no la restringeix. Si la web prohibeix reproduir el contingut o en limita l'ús comercial, no s'hi llegeix res.

La classificació legal és automàtica: abans de difondre el projecte convé revisar-ne els casos «sense_avis».

Molts webs demanen 60 o 300 segons entre peticions al `robots.txt`, i es respecta sempre. Per això `dades/receptes_webs.json`
recorda on és l'agenda de cada web: la primera vegada se cerca, i després n'hi ha prou amb una sola petició. Els webs sense
agenda es tornen a provar cada 14 dies.

Quan una fitxa municipal no diu de quin tipus és, queda a «Altres», excepte si semblen serveis, esports, tallers per a adults
o notícies. Les descartades són a `revisio/activitats_descartades.csv`.

## Pendents de permís

| Font | Situació | Què cal fer |
| --- | --- | --- |
| Ajuntament de Barcelona | Dades CC BY 4.0, però `robots.txt` bloqueja les descàrregues automàtiques i l'API. | Demanar a l'Ajuntament si es pot automatitzar. Mentrestant, Barcelona es cobreix amb l'Agenda de la Generalitat. |
| La Funcional Teatre (Figueres, lafuncionalteatre.cat) | `robots.txt` ho permet, però l'avís legal (punt 3) prohibeix la reproducció sense autorització prèvia i expressa. Revisat el 2026-11-17. | Demanar-los permís per escrit (funcionalteatre@gmail.com) o que publiquin les funcions a l'Agenda de la Generalitat. |
| Ajuntament de Figueres | El web respon «403 Prohibit» al nostre robot, també al `robots.txt`. | No llegir-lo. Incloure'l als correus de permís. |

## Per revisar

| Font | Situació |
| --- | --- |
| Enderrock | `robots.txt` no posa límits, però no s'ha trobat l'avís legal. |
| Time Out, Songkick, JamBase, Festivaleros | No s'han pogut consultar les condicions d'ús. |
| Catalunya Experience | L'adreça provada no respon. |
| Lleida (Paeria) | El canal RSS només mostra visites i exposicions permanents, i no s'ha trobat avís legal. Cal trobar una altra via. |
| Tortosa, Reus, Figueres, Salou, Vielha, Tremp | No s'ha trobat cap canal o agenda aprofitable, o la web no respon a la consulta automàtica. |
| Terrassa | Agenda oberta; cal confirmar llicència i si està al dia. |
| Santa Coloma de Gramenet, Sant Andreu de la Barca | Agendes amb dades recents, però no s'ha identificat la llicència. |
| Lleida (turisme) | La descàrrega de dades respon amb un error. |
| El Prat de Llobregat, Sant Just Desvern, Sant Quirze del Vallès | Sense activitats a novembre i desembre de 2026 a la revisió. |
| Vilanova i la Geltrú | Gairebé sense activitats a novembre i desembre de 2026 a la revisió. |
| L'Hospitalet de Llobregat | Darrera actualització el 2024. |

## Excloses

| Font | Motiu |
| --- | --- |
| Surtdecasa.cat | L'avís legal exigeix autorització escrita. Decisió del projecte: no demanar-la. |
| Festa Catalunya | L'avís legal protegeix la base de dades i prohibeix la reproducció i els enllaços directes. |
| Valls, Mollerussa, Cambrils, Ripoll, Palamós, el Vendrell | L'avís legal exigeix consentiment o prohibeix la reproducció. |
| Puigcerdà, Roses, Palafrugell | L'avís legal prohibeix l'ús comercial i les obres derivades, incompatible amb les futures promocions. |
| Instagram, Facebook, TikTok | Les seves normes prohibeixen la recollida automàtica. Aquestes activitats podran entrar pel futur formulari Suma-t'hi! |
| Esdeveniments.cat | És un projecte competidor: no s'hi demana permís ni se'n fan servir les dades. |
