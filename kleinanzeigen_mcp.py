"""MCP-Server für die Angebotssuche auf kleinanzeigen.de.

Kleinanzeigen hat keine offene JSON-API. Die Suchseite (Astro) liefert die
Treffer aber als serialisierte Props der Insel ``ImpressionTracker`` mit –
strukturiert, inkl. ID, Titel, Preis, Ort, Datum, Bildern. Die Detailseite ist
klassisches HTML mit stabilen ``viewad-*``-IDs. Orte löst der Endpunkt
``/s-ort-empfehlungen.json`` auf.
"""

from __future__ import annotations

import html
import json
import logging
import re
import time
from typing import Literal

import httpx
from bs4 import BeautifulSoup
from mcp.server.mcpserver import MCPServer

BASE = "https://www.kleinanzeigen.de"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9",
}
SORT = {
    "relevanz": "RECOMMENDED",
    "neueste": "SORTING_DATE",
    "preis_aufsteigend": "PRICE_AMOUNT",
    "preis_absteigend": "PRICE_AMOUNT_DESC",
}

MIN_ABSTAND_S = 1.0  # Mindestabstand zwischen zwei Anfragen, um die Seite nicht zu belasten

logging.getLogger("httpx").setLevel(logging.WARNING)
mcp = MCPServer("kleinanzeigen")
_last_request = 0.0


def _drosseln(request: httpx.Request) -> None:
    global _last_request
    warten = _last_request + MIN_ABSTAND_S - time.monotonic()
    if warten > 0:
        time.sleep(warten)
    _last_request = time.monotonic()


_client = httpx.Client(
    base_url=BASE,
    headers=HEADERS,
    timeout=20,
    follow_redirects=True,
    event_hooks={"request": [_drosseln]},
)


# --- Astro-Props dekodieren -------------------------------------------------
# Astro serialisiert Props als [typ, wert]: 0 = Wert/Objekt, 1 = Array.
def _dec(v):
    if isinstance(v, list) and v and isinstance(v[0], int):
        if len(v) == 1:
            return None
        t, x = v[0], v[1]
        if t == 0:
            return {k: _dec(w) for k, w in x.items()} if isinstance(x, dict) else x
        if t == 1:
            return [_dec(w) for w in x]
        return x
    return v


def _island(page: str, name: str) -> dict | None:
    for m in re.finditer(r"<astro-island([^>]*)>", page):
        attrs = m.group(1)
        url = re.search(r'component-url="([^"]*)"', attrs)
        if not url or f"/{name}." not in url.group(1):
            continue
        props = re.search(r'props="([^"]*)"', attrs)
        if props:
            raw = json.loads(html.unescape(props.group(1)))
            return {k: _dec(v) for k, v in raw.items()}
    return None


def _slug(text: str) -> str:
    t = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _ad_id(id_or_url: str) -> str:
    m = re.search(r"(\d{6,})", id_or_url.rsplit("/", 1)[-1]) or re.search(r"(\d{6,})", id_or_url)
    if not m:
        raise ValueError(f"Keine Anzeigen-ID erkannt in: {id_or_url}")
    return m.group(1)


# --- Tools ------------------------------------------------------------------
@mcp.tool()
def orte_suchen(name: str) -> list[dict]:
    """Ort (Stadt, Stadtteil, PLZ) in eine Kleinanzeigen-Orts-ID auflösen.

    Die ID wird bei `angebote_suchen` als `ort_id` verwendet.
    """
    r = _client.get("/s-ort-empfehlungen.json", params={"query": name})
    r.raise_for_status()
    return [
        {"ort_id": int(k.lstrip("_")), "name": v}
        for k, v in r.json().items()
        if k != "_0"
    ]


@mcp.tool()
def angebote_suchen(
    suchbegriff: str = "",
    ort_id: int | None = None,
    umkreis_km: int | None = None,
    preis_min: int | None = None,
    preis_max: int | None = None,
    kategorie_id: int | None = None,
    nur_privat: bool = False,
    nur_gewerblich: bool = False,
    sortierung: Literal["relevanz", "neueste", "preis_aufsteigend", "preis_absteigend"] = "relevanz",
    seite: int = 1,
    ohne_top_anzeigen: bool = True,
) -> dict:
    """Angebote auf kleinanzeigen.de suchen (nur Angebote, keine Gesuche).

    - ort_id: per `orte_suchen` ermitteln; umkreis_km z. B. 5, 10, 20, 50, 100
    - kategorie_id: z. B. 217 = Fahrräder & Zubehör, 216 = Autos (siehe `kategorien`)
    - seite: 25 Treffer pro Seite
    - ohne_top_anzeigen: bezahlte Top-Anzeigen, die nicht zur Suche passen, ausblenden
    """
    segs = ["anzeige:angebote"]
    if nur_privat:
        segs.insert(0, "anbieter:privat")
    elif nur_gewerblich:
        segs.insert(0, "anbieter:gewerblich")
    if preis_min is not None or preis_max is not None:
        segs.append(f"preis:{preis_min or ''}:{preis_max or ''}")
    if seite > 1:
        segs.append(f"seite:{seite}")
    if suchbegriff.strip():
        segs.append(_slug(suchbegriff))
    code = "k0"
    if kategorie_id:
        code += f"c{kategorie_id}"
    if ort_id:
        code += f"l{ort_id}"
        if umkreis_km:
            code += f"r{umkreis_km}"
    path = "/s-" + "/".join(segs) + "/" + code

    r = _client.get(path, params={"sortingField": SORT[sortierung]})
    r.raise_for_status()
    page = r.text

    total = None
    # "1 - 25 von 553 gebrauchte Notebooks …" – das Wort danach hängt von der Kategorie ab.
    m = re.search(r'breadcrumb-summary"[^>]*>\s*[\d.]+\s*-\s*[\d.]+\s+von\s+([\d.]+)', page)
    if m:
        total = int(m.group(1).replace(".", ""))

    tracker = _island(page, "ImpressionTracker") or {}
    treffer = []
    for entry in tracker.get("resultAds") or []:
        ad = (entry or {}).get("organicAdPreview")
        if not ad:
            continue
        if ohne_top_anzeigen and ad.get("topAd"):
            continue
        images = ad.get("imageList") or []
        treffer.append(
            {
                "id": str(ad.get("id")),
                "titel": ad.get("title"),
                "preis": ad.get("price"),
                "ort": " ".join(x for x in (ad.get("locationName"), ad.get("parentLocationName")) if x),
                "entfernung_km": ad.get("distanceInKilometers") or None,
                "datum": ad.get("sortingDate"),
                "anbieter": "gewerblich" if ad.get("posterType") == "COMMERCIAL" else "privat",
                "versand": ad.get("shippingAvailableValue") or None,
                "merkmale": ad.get("attributes") or [],
                "kurzbeschreibung": ad.get("description"),
                "bild": images[0].get("adTableThumbnailLargeUrl") if images else None,
                "url": BASE + ad.get("seoLink", ""),
            }
        )
    if total is None:
        # Passt alles auf eine Seite, fehlt die Zusammenfassung – dann selbst zählen.
        organic = [e for e in tracker.get("resultAds") or [] if not ((e or {}).get("organicAdPreview") or {}).get("topAd")]
        total = (seite - 1) * 25 + len(organic)
    return {"suche_url": str(r.url), "treffer_gesamt": total, "seite": seite, "treffer": treffer}


@mcp.tool()
def anzeige_details(anzeige: str) -> dict:
    """Details einer Anzeige laden: volle Beschreibung, Merkmale, Verkäufer, Bilder.

    `anzeige` ist die Anzeigen-ID oder die URL aus `angebote_suchen`.
    """
    ad_id = _ad_id(anzeige)
    url = anzeige if anzeige.startswith("http") else f"{BASE}/s-anzeige/{ad_id}"
    r = _client.get(url)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    def text(sel: str) -> str | None:
        el = soup.select_one(sel)
        return el.get_text(" ", strip=True) if el else None

    merkmale = {}
    for li in soup.select("#viewad-details li.addetailslist--detail"):
        val = li.select_one(".addetailslist--detail--value")
        if val:
            v = val.get_text(" ", strip=True)
            val.extract()
            merkmale[li.get_text(" ", strip=True)] = v
    beschreibung = soup.select_one("#viewad-description-text")
    extra = soup.select("#viewad-extra-info span")
    bilder = []
    for img in soup.select("#viewad-image, .galleryimage-element img"):
        src = img.get("src") or img.get("data-imgsrc")
        if src and src.startswith("http") and src not in bilder:
            bilder.append(src)
    verkaeufer = soup.select_one("#viewad-contact .userprofile-vip a")

    return {
        "id": ad_id,
        "titel": text("#viewad-title"),
        "preis": text("#viewad-price"),
        "alter_preis": text(".boxedarticle--old-price"),
        "versand": text(".boxedarticle--details--shipping"),
        "ort": text("#viewad-locality"),
        "datum": extra[0].get_text(strip=True) if extra else None,
        "merkmale": merkmale,
        "beschreibung": beschreibung.get_text("\n", strip=True) if beschreibung else None,
        "verkaeufer": verkaeufer.get_text(strip=True) if verkaeufer else None,
        "bilder": bilder,
        "url": str(r.url),
    }


@mcp.tool()
def kategorien() -> list[dict]:
    """Haupt- und Unterkategorien mit IDs (für `kategorie_id` in `angebote_suchen`)."""
    r = _client.get("/s-anzeige:angebote/k0")
    r.raise_for_status()
    form = _island(r.text, "SearchForm") or {}
    return [
        {
            "id": c["id"],
            "name": c["categoryName"],
            "unterkategorien": [{"id": u["id"], "name": u["categoryName"]} for u in c.get("children") or []],
        }
        for c in form.get("categories") or []
        if c.get("id")
    ]


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
