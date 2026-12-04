"use strict";

// En ordre alfabètic; «Altres» sempre al final.
const TIPUS = {
  "Ball": { color: "#f0abfc", sigles: "Ba", fosc: true },
  "Cinema": { color: "#111827", sigles: "Ci" },
  "Concert": { color: "#2563eb", sigles: "Co" },
  "Concurs": { color: "#0d9488", sigles: "Cs" },
  "Contacontes": { color: "#facc15", sigles: "Cc", fosc: true },
  "Correbars": { color: "#f97316", sigles: "Cb", fosc: true },
  "Cultura popular": { color: "#16a34a", sigles: "CP" },
  "Espectacle": { color: "#7c3aed", sigles: "Es" },
  "Exposició": { color: "#c4b5fd", sigles: "Ex", fosc: true },
  "Festa alternativa": { color: "#ec4899", sigles: "FA" },
  "Festa major": { color: "#d7263d", sigles: "FM" },
  "Festival": { color: "#22d3ee", sigles: "Fv", fosc: true },
  "Fira": { color: "#92400e", sigles: "Fi" },
  "Tallers": { color: "#a3e635", sigles: "Ta", fosc: true },
  "Visites i sortides": { color: "#fb7185", sigles: "Vi", fosc: true },
  "Xerrades i llibres": { color: "#0c4a6e", sigles: "Xe" },
  "Altres": { color: "#6b7280", sigles: "Al" },
};

const ZOOM_MAX_PROVINCIA = 8;
const ZOOM_MAX_COMARCA = 10;
const LIMITS_CATALUNYA = [[40.5, 0.15], [42.87, 3.34]];
const ICGC = "https://geoserveis.icgc.cat/servei/catalunya/mapa-base/wmts/{capa}/MON3857NW/{z}/{x}/{y}.png";
const ICGC_ATRIB = '© <a href="https://www.icgc.cat/" target="_blank" rel="noopener">ICGC</a> (CC BY 4.0)';
const ATRIB_MAPA = `${ICGC_ATRIB} · © OpenMapTiles © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>`;
const ATRIB_ORTO = `${ICGC_ATRIB} · © Esri i altres proveïdors`;

const estat = {
  activitats: [],
  periode: "7",
  dies: null, // [inici, fi] quan es tria un dia o un període al calendari
  amagats: new Set(),
  infantil: false,
  origen: null, // { nom, lat, lon }: població triada o punt clicat al mapa
  tram: "",
};

const $ = (id) => document.getElementById(id);

const normal = (t) => t.normalize("NFD").replace(/\p{M}/gu, "").replace(/[·'’.-]/g, " ")
  .replace(/\s+/g, " ").trim().toLowerCase();

const isoLocal = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function diesDesprés(n) {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return isoLocal(d);
}

function distanciaKm(a, b) {
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLon = (b.lon - a.lon) * rad;
  const h = Math.sin(dLat / 2) ** 2
    + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

const textData = (iso) =>
  new Intl.DateTimeFormat("ca", { day: "numeric", month: "long" }).format(new Date(`${iso}T12:00:00`));

/* «l'1» i «l'11» s'apostrofen: l'1 de novembre, de l'11 d'octubre. */
const apostrofa = (iso) => [1, 11].includes(Number(iso.slice(8)));
const ambEl = (iso) => `${apostrofa(iso) ? "l'" : "el "}${textData(iso)}`;
const desDe = (iso) => `${apostrofa(iso) ? "De l'" : "Del "}${textData(iso)}`;
const finsA = (iso) => `${apostrofa(iso) ? "a l'" : "al "}${textData(iso)}`;
const delAl = ([inici, fi]) => (inici === fi ? ambEl(inici) : `${desDe(inici).toLowerCase()} ${finsA(fi)}`);

function intervalActiu() {
  if (estat.periode === "dies") return estat.dies;
  return [isoLocal(new Date()), diesDesprés(Number(estat.periode))];
}

function sessionsDins(a, [desde, fins]) {
  return a.sessions.filter(([inici, fi]) => inici <= fins && fi >= desde);
}

/* Tots els filtres menys el de tipus, per poder mostrar el recompte de cada tipus. */
function passaBase(a, interval) {
  if (estat.infantil !== Boolean(a.infantil)) return false;
  if (!sessionsDins(a, interval).length) return false;
  if (estat.origen && estat.tram) {
    const [min, max] = estat.tram.split("-").map(Number);
    const km = distanciaKm(estat.origen, a);
    if (km > max || (min > 0 && km <= min)) return false;
  }
  return true;
}

/* ---------- Mapa ---------- */

const mapa = L.map("mapa", {
  minZoom: 7, maxZoom: 18, zoomControl: false,
  maxBounds: [[37, -7], [46, 11]], maxBoundsViscosity: 0.7, // prou amples per moure el mapa i deixar lloc al panell
});
L.control.zoom({ position: "bottomright" }).addTo(mapa);

/* Vista general: només el relleu, sense text. En acostar-s'hi, el fons triat amb els noms. */
L.tileLayer(ICGC.replace("{capa}", "orto"), { maxZoom: ZOOM_MAX_PROVINCIA }).addTo(mapa);
const capes = {
  mapa: L.tileLayer(ICGC.replace("{capa}", "simplificat"), {
    minZoom: ZOOM_MAX_PROVINCIA + 1, maxZoom: 18, attribution: ATRIB_MAPA,
  }),
  orto: L.tileLayer(ICGC.replace("{capa}", "orto-hibrida"), {
    minZoom: ZOOM_MAX_PROVINCIA + 1, maxZoom: 18, attribution: ATRIB_ORTO,
  }),
};
capes.mapa.addTo(mapa);

/* El color de les línies pròpies depèn del fons: fosc sobre el mapa, blanc sobre la foto. */
const colorLinia = () => (mapa.hasLayer(capes.orto) || mapa.getZoom() <= ZOOM_MAX_PROVINCIA ? "#ffffff" : "#1d2430");
/* Fora de Catalunya, blanc. Només en les vistes generals: amb més zoom cal context real. */
mapa.createPane("mascara").style.zIndex = 350;
mapa.getPane("mascara").style.pointerEvents = "none";
let mascara;

function creaMascara(provincies) {
  const anells = provincies.features.flatMap((f) => f.geometry.coordinates.flat()
    .map((anell) => anell.map(([lon, lat]) => [lat, lon])));
  const mon = [[30, -25], [30, 30], [58, 30], [58, -25]];
  mascara = L.polygon([mon, ...anells], {
    pane: "mascara", renderer: L.svg({ pane: "mascara", padding: 1 }), smoothFactor: 0,
    stroke: false, fillColor: "#fff", fillOpacity: 1, interactive: false,
  });
}

const estilLimit = { color: "#ffffff", weight: 1.5, opacity: 0.85, fill: false, interactive: false };
const capaBombolles = L.layerGroup().addTo(mapa);
const capaCerca = L.layerGroup().addTo(mapa);
const capaPunts = L.markerClusterGroup({
  maxClusterRadius: 28,
  showCoverageOnHover: false,
  spiderfyOnMaxZoom: true,
  chunkedLoading: true,
  iconCreateFunction: (grup) => L.divIcon({
    className: "", html: `<div class="grup">${grup.getChildCount()}</div>`, iconSize: [34, 34],
  }),
});

let limitsProvincies;
let limitsComarques;
let territori = { provincies: [], comarques: [] };
const marques = new Map();

function marcaDe(a) {
  if (!marques.has(a.id)) {
    const t = TIPUS[a.tipus] || TIPUS.Altres;
    const icona = L.divIcon({
      className: "",
      html: `<div class="marca${t.fosc ? " fosc" : ""}" style="background:${t.color}">${t.sigles}</div>`,
      iconSize: [26, 26],
    });
    const m = L.marker([a.lat, a.lon], { icon: icona, title: a.titol, alt: `${a.tipus}: ${a.titol}` });
    m.bindPopup(() => fitxa(a), {
      maxWidth: 302, autoPanPaddingBottomRight: [10, 10],
      autoPanPaddingTopLeft: compacte.matches ? [10, 84] : [340, 10], // que la fitxa no quedi sota el panell
    });
    marques.set(a.id, m);
  }
  return marques.get(a.id);
}

function element(etiqueta, classe, text) {
  const e = document.createElement(etiqueta);
  if (classe) e.className = classe;
  if (text !== undefined) e.textContent = text;
  return e;
}

function textQuan(a) {
  const sessions = sessionsDins(a, intervalActiu());
  const llista = sessions.length ? sessions : a.sessions;
  const [inici, fi, hora] = llista[0];
  const unDia = inici === fi;
  let text = unDia ? textData(inici) : `${desDe(inici)} ${finsA(fi)}`;
  if (hora && unDia) text += `, ${hora.replace(":", ".")} h`;
  if (llista.length > 1) text += ` (i ${llista.length - 1} ${llista.length === 2 ? "data més" : "dates més"})`;
  return text;
}

function fitxa(a) {
  const t = TIPUS[a.tipus] || TIPUS.Altres;
  const arrel = element("article", "fitxa");
  const xip = element("span", `xip${t.fosc ? " fosc" : ""}`, a.tipus);
  xip.style.background = t.color;
  arrel.append(xip);
  if (a.infantil) arrel.append(element("span", "xip infantil", "Públic infantil"));
  arrel.append(element("h3", "", a.titol));
  arrel.append(element("p", "", textQuan(a)));
  // Període llarg sense dies concrets: la font no diu quins dies hi ha activitat.
  const [ini, fi] = a.sessions[0];
  const llarg = a.sessions.length === 1 && (new Date(fi) - new Date(ini)) / 86400000 >= 6;
  if (llarg && !["Exposició", "Fira", "Festa major"].includes(a.tipus)) {
    arrel.append(element("p", "avis", "La font no detalla els dies: consulta-la abans d'anar-hi."));
  }
  const on = [a.lloc, a.municipi].filter(Boolean).join(", ");
  arrel.append(element("p", "", `${on} (${a.comarca})`));
  if (a.adreca) arrel.append(element("p", "avis", a.adreca));
  if (a.gratuit) arrel.append(element("p", "", "Activitat gratuïta"));
  if (a.aprox) arrel.append(element("p", "avis", "Ubicació aproximada: centre del municipi."));
  if (/^https?:\/\//i.test(a.url)) {
    const enllac = element("a", "fonts", "Més informació ↗");
    enllac.href = a.url;
    enllac.target = "_blank";
    enllac.rel = "noopener noreferrer";
    arrel.append(enllac);
  }
  arrel.append(element("p", "font", `Font: ${a.font}`));
  return arrel;
}

function bombolla(nom, nombre, punt, classe, zoomDesti) {
  const costat = Math.round(Math.min(74, 36 + Math.sqrt(nombre) * 2.2));
  const html = `<div class="bombolla ${classe}"><b>${nombre}</b></div><span class="etiqueta"></span>`;
  const icona = L.divIcon({ className: "", html, iconSize: [costat, costat] });
  const marca = L.marker(punt, { icon: icona, title: `${nom}: ${nombre} activitats`, alt: `${nom}: ${nombre} activitats` });
  marca.on("add", () => { marca.getElement().querySelector(".etiqueta").textContent = nom; });
  marca.on("click", () => mapa.flyTo(punt, zoomDesti, { duration: 0.6 }));
  return marca;
}

function pintaBombolles(llista, camp, zonas, classe, zoomDesti) {
  const recomptes = new Map();
  for (const a of llista) recomptes.set(a[camp], (recomptes.get(a[camp]) || 0) + 1);
  for (const z of zonas) {
    const n = recomptes.get(z.nom);
    if (n) capaBombolles.addLayer(bombolla(z.nom, n, z.punt, classe, zoomDesti));
  }
}

function pinta() {
  const interval = intervalActiu();
  const base = estat.activitats.filter((a) => passaBase(a, interval));
  const visibles = base.filter((a) => !estat.amagats.has(a.tipus));
  const zoom = mapa.getZoom();

  capaBombolles.clearLayers();
  if (mascara) {
    if (zoom <= ZOOM_MAX_COMARCA) mascara.addTo(mapa);
    else mascara.remove();
  }
  if (limitsProvincies) limitsProvincies.remove();
  if (limitsComarques) limitsComarques.remove();

  // Amb un filtre de distància es volen veure les activitats, sigui quin sigui el zoom.
  const nomesPunts = estat.origen && estat.tram;

  if (!nomesPunts && zoom <= ZOOM_MAX_PROVINCIA) {
    mapa.removeLayer(capaPunts);
    limitsProvincies?.addTo(mapa);
    pintaBombolles(visibles, "provincia", territori.provincies, "provincia", ZOOM_MAX_PROVINCIA + 1);
  } else if (!nomesPunts && zoom <= ZOOM_MAX_COMARCA) {
    mapa.removeLayer(capaPunts);
    limitsComarques?.addTo(mapa);
    pintaBombolles(visibles, "comarca", territori.comarques, "comarca", ZOOM_MAX_COMARCA + 1);
  } else {
    capaPunts.clearLayers();
    capaPunts.addLayers(visibles.map(marcaDe));
    if (!mapa.hasLayer(capaPunts)) mapa.addLayer(capaPunts);
  }
  pintaLlegenda(base);
  pintaRecompte(visibles.length);
}

function pintaLlegenda(base) {
  const recomptes = {};
  for (const a of base) recomptes[a.tipus] = (recomptes[a.tipus] || 0) + 1;
  for (const boto of $("llegenda").children) {
    boto.querySelector(".nombre").textContent = recomptes[boto.dataset.tipus] || 0;
  }
  const capMarcat = estat.amagats.size === Object.keys(TIPUS).length;
  $("tots-tipus").textContent = capMarcat ? "Marca-ho tot" : "Desmarca-ho tot";
}

function pintaRecompte(n) {
  const nom = n === 1 ? "activitat" : "activitats";
  let quan;
  if (estat.periode === "dies") quan = delAl(estat.dies);
  else quan = `els pròxims ${estat.periode} dies`;
  const r = $("recompte");
  r.textContent = "";
  r.append(element("strong", "", n.toLocaleString("ca")), ` ${nom} ${quan}`);
  if (estat.origen) r.append(` · ${estat.origen.nom}`);
}

/* ---------- Controls ---------- */

function creaLlegenda() {
  for (const [nom, t] of Object.entries(TIPUS)) {
    const boto = element("button", "tipus");
    boto.dataset.tipus = nom;
    boto.setAttribute("aria-pressed", "true");
    const punt = element("span", `punt${t.fosc ? " fosc" : ""}`, t.sigles);
    punt.style.background = t.color;
    punt.setAttribute("aria-hidden", "true");
    boto.append(punt, element("span", "", nom), element("span", "nombre", "0"));
    boto.addEventListener("click", () => {
      if (estat.amagats.has(nom)) estat.amagats.delete(nom);
      else estat.amagats.add(nom);
      boto.setAttribute("aria-pressed", String(!estat.amagats.has(nom)));
      pinta();
    });
    $("llegenda").append(boto);
  }
  $("tots-tipus").addEventListener("click", () => {
    const capMarcat = estat.amagats.size === Object.keys(TIPUS).length;
    estat.amagats = capMarcat ? new Set() : new Set(Object.keys(TIPUS));
    for (const b of $("llegenda").children) b.setAttribute("aria-pressed", String(capMarcat));
    pinta();
  });
}

function posaPeriode(periode, dies = null) {
  estat.periode = periode;
  estat.dies = dies;
  calendari.setDate(dies || [], false);
  for (const b of document.querySelectorAll("[data-periode]")) {
    b.setAttribute("aria-pressed", String(b.dataset.periode === periode));
  }
  pinta();
}

let calendari;

function creaDates() {
  calendari = flatpickr($("dia"), {
    locale: flatpickr.l10ns.cat,
    dateFormat: "Y-m-d",
    altInput: true,
    altFormat: "d/m/Y",
    minDate: "today",
    maxDate: diesDesprés(45),
    mode: "range", // un dia (dos clics al mateix dia) o un període: del dia x al dia y
    disableMobile: true, // el calendari nadiu del mòbil sortiria en l'idioma del dispositiu
    onChange: (dates) => {
      if (dates.length === 2) posaPeriode("dies", dates.map(isoLocal));
      else if (!dates.length) posaPeriode("7");
    },
    onClose: (dates) => {
      // Un sol clic i tancar: aquell dia.
      if (dates.length === 1) posaPeriode("dies", [isoLocal(dates[0]), isoLocal(dates[0])]);
    },
  });
  calendari.altInput.placeholder = "Un dia o del dia… al dia…";
  for (const b of document.querySelectorAll("[data-periode]")) {
    b.addEventListener("click", () => posaPeriode(b.dataset.periode));
  }
}

function pintaCercle() {
  capaCerca.clearLayers();
  const p = estat.origen;
  if (!p) return;
  const punt = [p.lat, p.lon];
  capaCerca.addLayer(L.marker(punt, {
    icon: L.divIcon({ className: "", html: '<div class="centre-cerca" style="width:16px;height:16px"></div>', iconSize: [16, 16] }),
    interactive: false,
  }));
  if (estat.tram) {
    const [min, max] = estat.tram.split("-").map(Number);
    const opcions = { color: colorLinia(), weight: 2, dashArray: "6 6", fill: false, interactive: false };
    const exterior = L.circle(punt, { ...opcions, radius: max * 1000 });
    capaCerca.addLayer(exterior);
    if (min) capaCerca.addLayer(L.circle(punt, { ...opcions, radius: min * 1000 }));
    return exterior;
  }
  return undefined;
}

function triaOrigen(m, { mou = true } = {}) {
  estat.origen = m;
  $("cerca").value = m ? m.nom : "";
  $("esborra-origen").hidden = !m;
  amagaSuggeriments();
  const tram = $("tram");
  tram.disabled = !m;
  tram.options[0].textContent = m ? "Qualsevol distància" : "Tria primer un lloc";
  if (!m) { tram.value = ""; estat.tram = ""; }
  const cercle = pintaCercle();
  if (m && mou) {
    if (cercle) enquadra(cercle);
    else mapa.flyTo([m.lat, m.lon], Math.max(mapa.getZoom(), 12), { duration: 0.8 });
  }
  pinta();
}

/* Municipi més proper a un punt, per poder anomenar el lloc clicat. */
function municipiProper(punt) {
  let millor = null;
  let minim = Infinity;
  for (const m of municipisCercables) {
    const d = distanciaKm(punt, m);
    if (d < minim) { minim = d; millor = m; }
  }
  return millor;
}

/* Clicar el mapa fixa l'origen de les distàncies. El clic que només tanca una fitxa no compta. */
function creaClicMapa() {
  let fitxaOberta = false;
  let tancantFitxa = false;
  mapa.on("popupopen", () => { fitxaOberta = true; });
  mapa.on("popupclose", () => { fitxaOberta = false; });
  mapa.on("preclick", () => { tancantFitxa = fitxaOberta; });
  mapa.on("click", (e) => {
    if (tancantFitxa) return;
    const punt = { lat: e.latlng.lat, lon: e.latlng.lng };
    const proper = municipiProper(punt);
    triaOrigen({ ...punt, nom: proper ? `Punt del mapa (${proper.nom})` : "Punt del mapa" }, { mou: false });
  });
}

/* «On ets tu»: el navegador demana permís en prémer el botó. La posició només es fa servir aquí:
   no es desa ni s'envia enlloc. Si el permís ja està denegat, cap web pot tornar a demanar-lo. */
const AVISOS_UBICACIO = {
  1: "El navegador té la ubicació bloquejada per a aquest web. Per activar-la, toca la icona del cadenat o de configuració de la barra d'adreces, posa «Ubicació» a «Permet» i torna a prémer «On ets tu». Comprova també que la ubicació del dispositiu estigui activada.",
  2: "No s'ha pogut saber on ets. Comprova que la ubicació del dispositiu estigui activada i torna-ho a provar.",
  3: "La ubicació ha trigat massa a arribar. Torna-ho a provar.",
};
let tancaAvis;

function avisUbicacio(text) {
  const avis = $("avis-ubicacio");
  avis.textContent = text || "";
  avis.hidden = !text;
  clearTimeout(tancaAvis);
  if (text) tancaAvis = setTimeout(() => { avis.hidden = true; }, 15000);
}

function demanaUbicacio() {
  const boto = $("ubicacio");
  if (!navigator.geolocation || !window.isSecureContext) {
    avisUbicacio("Aquest navegador no permet fer servir la ubicació.");
    return;
  }
  avisUbicacio("");
  boto.disabled = true;
  boto.textContent = "Buscant…";
  const acaba = () => { boto.disabled = false; boto.textContent = "On ets tu"; };
  navigator.geolocation.getCurrentPosition((pos) => {
    acaba();
    const punt = { lat: pos.coords.latitude, lon: pos.coords.longitude };
    const proper = municipiProper(punt);
    const aprop = proper && distanciaKm(punt, proper) < 30;
    if (compacte.matches) plegaPanell(true);
    triaOrigen({ ...punt, nom: aprop ? `La teva ubicació (${proper.nom})` : "La teva ubicació" });
  }, (err) => {
    acaba();
    avisUbicacio(AVISOS_UBICACIO[err.code] || AVISOS_UBICACIO[2]);
  }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 });
}

function enquadra(cercle) {
  mapa.flyToBounds(cercle.getBounds(), { paddingTopLeft: [panellObert() ? 340 : 20, compacte.matches ? 84 : 20], duration: 0.8 });
}

// Mateixa condició que al CSS: telèfons i tauletes, també apaïsats.
const compacte = window.matchMedia("(max-width: 1024px), (max-height: 500px)");

// En telèfon el panell ocupa tota l'amplada: no té sentit deixar-li lloc al costat.
const panellObert = () => !$("panell").classList.contains("plegat") && window.innerWidth > 700;

function plegaPanell(plegat) {
  $("panell").classList.toggle("plegat", plegat);
  $("plega").setAttribute("aria-expanded", String(!plegat));
}

let municipisCercables = [];
let suggeriments = [];
let seleccionat = -1;

function amagaSuggeriments() {
  $("suggeriments").hidden = true;
  $("cerca").setAttribute("aria-expanded", "false");
  seleccionat = -1;
}

function mostraSuggeriments(llista) {
  suggeriments = llista;
  const ul = $("suggeriments");
  ul.textContent = "";
  llista.forEach((m, i) => {
    const li = element("li");
    li.id = `sug-${i}`;
    li.setAttribute("role", "option");
    li.append(`${m.nom} `, element("small", "", m.comarca));
    li.addEventListener("mousedown", (e) => { e.preventDefault(); triaOrigen(m); });
    ul.append(li);
  });
  ul.hidden = !llista.length;
  $("cerca").setAttribute("aria-expanded", String(!!llista.length));
}

function creaCercador(municipis) {
  municipisCercables = municipis;
  const index = municipis.map((m) => ({ m, n: normal(m.nom) }));
  const cerca = $("cerca");
  cerca.addEventListener("input", () => {
    const q = normal(cerca.value);
    if (!q) { amagaSuggeriments(); if (estat.origen) triaOrigen(null); return; }
    const inici = index.filter((x) => x.n.startsWith(q));
    const dins = index.filter((x) => !x.n.startsWith(q) && x.n.includes(q));
    mostraSuggeriments([...inici, ...dins].slice(0, 8).map((x) => x.m));
  });
  cerca.addEventListener("keydown", (e) => {
    if ($("suggeriments").hidden) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const pas = e.key === "ArrowDown" ? 1 : -1;
      seleccionat = (seleccionat + pas + suggeriments.length) % suggeriments.length;
      [...$("suggeriments").children].forEach((li, i) => li.setAttribute("aria-selected", String(i === seleccionat)));
      cerca.setAttribute("aria-activedescendant", `sug-${seleccionat}`);
    } else if (e.key === "Enter") {
      e.preventDefault();
      triaOrigen(suggeriments[Math.max(seleccionat, 0)]);
    } else if (e.key === "Escape") {
      amagaSuggeriments();
    }
  });
  cerca.addEventListener("blur", amagaSuggeriments);
  $("tram").addEventListener("change", (e) => {
    estat.tram = e.target.value;
    const cercle = pintaCercle();
    if (cercle) enquadra(cercle);
    pinta();
  });
}

function creaControls() {
  creaLlegenda();
  creaDates();
  $("infantil").addEventListener("change", (e) => { estat.infantil = e.target.checked; pinta(); });
  $("esborra-origen").addEventListener("click", () => triaOrigen(null));
  for (const b of document.querySelectorAll("[data-capa]")) {
    b.addEventListener("click", () => {
      for (const [nom, capa] of Object.entries(capes)) {
        if (nom === b.dataset.capa) capa.addTo(mapa).bringToBack();
        else capa.remove();
      }
      limitsComarques?.setStyle({ color: colorLinia(), opacity: b.dataset.capa === "orto" ? 0.85 : 0.55 });
      pintaCercle();
      for (const altre of document.querySelectorAll("[data-capa]")) {
        altre.setAttribute("aria-pressed", String(altre === b));
      }
    });
  }
  $("ubicacio").addEventListener("click", demanaUbicacio);
  $("avis-ubicacio").addEventListener("click", () => avisUbicacio(""));
  $("plega").addEventListener("click", () => plegaPanell(!$("panell").classList.contains("plegat")));
  $("veure-mapa").addEventListener("click", () => plegaPanell(true));
  $("obre-info").addEventListener("click", () => $("info").showModal());
  $("obre-suma").addEventListener("click", () => $("suma").showModal());
  // Tots els correus porten «Mapa Cultural» a l'assumpte, perquè es puguin filtrar a la safata.
  const PLANTILLA_SUMA = "Títol:\nDia o dies, i hora:\nLloc i municipi:\nTipus:\nPúblic infantil (sí/no):\nEnllaç:\nQui l'organitza:\n";
  for (const a of document.querySelectorAll("a.correu")) {
    const cos = a.id === "escriu-suma" ? `&body=${encodeURIComponent(PLANTILLA_SUMA)}` : "";
    a.href = `mailto:tajudemavui@gmail.com?subject=${encodeURIComponent(a.dataset.assumpte)}${cos}`;
  }
}

/* Les fonts s'agrupen per tipus d'organisme. Un grup amb més d'una font es mostra com a desplegable. */
const GRUPS_FONTS = [
  ["Generalitat de Catalunya", (n) => n.includes("(Generalitat)")],
  ["Diputacions", (n) => n.startsWith("Diputació")],
  ["Consells comarcals", (n) => n.startsWith("Consell Comarcal")],
  ["Ajuntaments", (n) => n.startsWith("Ajuntament")],
  ["Entitats municipals descentralitzades", (n) => n.startsWith("Entitat Municipal Descentralitzada")],
  ["Entitats culturals", () => true],
];

function filaFont(nom, web, detall = "") {
  const fila = element("li");
  if (/^https?:\/\//.test(web)) {
    const enllac = element("a", "", nom);
    enllac.href = web;
    enllac.target = "_blank";
    enllac.rel = "noopener noreferrer";
    fila.append(enllac);
  } else {
    fila.textContent = nom;
  }
  if (detall) fila.append(` (${detall})`);
  return fila;
}

function llistaFonts(fonts) {
  // La Diputació de Barcelona té diverses agendes: es mostra com una sola font.
  const agendesDiba = fonts.filter((f) => f.font.startsWith("Diputació de Barcelona · "));
  const unificades = fonts.filter((f) => !agendesDiba.includes(f));
  if (agendesDiba.length) {
    unificades.push({
      font: "Diputació de Barcelona", web: "https://dadesobertes.diba.cat/",
      detall: agendesDiba.map((f) => f.font.split(" · ")[1].toLowerCase()).sort().join(", "),
    });
  }
  const entrades = []; // [nom que es mostra, element]: sempre en ordre alfabètic
  for (const [grup, pertany] of GRUPS_FONTS) {
    const membres = unificades.filter((f) => !f.agrupada && pertany(f.font));
    membres.forEach((f) => { f.agrupada = true; });
    if (!membres.length) continue;
    membres.sort((a, b) => a.font.localeCompare(b.font, "ca"));
    if (membres.length === 1) {
      const [f] = membres;
      entrades.push([f.font, filaFont(f.font, f.web, f.detall)]);
      continue;
    }
    const desplegable = element("details", "grup-fonts");
    desplegable.append(element("summary", "", `${grup} (${membres.length})`));
    const ul = element("ul");
    for (const f of membres) ul.append(filaFont(f.font, f.web, f.detall));
    desplegable.append(ul);
    const fila = element("li");
    fila.append(desplegable);
    entrades.push([grup, fila]);
  }
  entrades.sort(([a], [b]) => a.localeCompare(b, "ca"));
  for (const [, fila] of entrades) $("llista-fonts").append(fila);
}

async function json(ruta) {
  const r = await fetch(ruta, { cache: "no-cache" }); // les dades canvien cada dia
  if (!r.ok) throw new Error(`${ruta}: ${r.status}`);
  return r.json();
}

async function inicia() {
  creaControls();
  // En telèfon i tauleta, el mapa és el protagonista: els filtres comencen plegats.
  if (compacte.matches) plegaPanell(true);
  mapa.fitBounds(LIMITS_CATALUNYA, { paddingTopLeft: [panellObert() ? 332 : 0, compacte.matches ? 70 : 0] });
  mapa.on("zoomend", () => { pintaCercle(); pinta(); });
  try {
    const [dades, terr, municipis, provincies, comarques, fonts] = await Promise.all([
      json("dades/activitats.json"), json("dades/territori.json"), json("dades/municipis.json"),
      json("dades/provincies.geojson"), json("dades/comarques.geojson"), json("dades/fonts.json"),
    ]);
    estat.activitats = dades.activitats;
    territori = terr;
    creaMascara(provincies);
    limitsProvincies = L.geoJSON(provincies, { style: estilLimit });
    limitsComarques = L.geoJSON(comarques, { style: { ...estilLimit, color: "#1d2430", weight: 1, opacity: 0.55 } });
    creaCercador(municipis);
    creaClicMapa();
    $("actualitzat").textContent = `Actualitzat ${ambEl(dades.actualitzat)}`;
    llistaFonts(fonts);
    pinta();
  } catch (error) {
    console.error(error);
    $("recompte").textContent = "No s'han pogut carregar les activitats. Torna-ho a provar més tard.";
  }
}

inicia();
