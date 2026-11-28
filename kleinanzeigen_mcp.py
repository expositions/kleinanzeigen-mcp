"""MCP-Server für die Angebotssuche auf kleinanzeigen.de.

Kleinanzeigen hat keine offene JSON-API. Die Suchseite (Astro) liefert die
Treffer aber als serialisierte Props der Insel ``ImpressionTracker`` mit –
strukturiert, inkl. ID, Titel, Preis, Ort, Datum, Bildern. Die Detailseite ist
klassisches HTML mit stabilen ``viewad-*``-IDs. Orte löst der Endpunkt
``/s-ort-empfehlungen.json`` auf.
"""

from __future__ import annotations

import argparse
import atexit
import html
import json
import logging
import re
import threading
import time
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

__version__ = "0.2.0"

BASE = "https://www.kleinanzeigen.de"
ERLAUBTE_HOSTS = {"www.kleinanzeigen.de", "kleinanzeigen.de"}
ISSUES = "https://github.com/expositions/kleinanzeigen-mcp/issues"
HEADERS = {
    # Ehrlicher User-Agent: Kleinanzeigen sieht, welches Programm anfragt.
    "User-Agent": f"kleinanzeigen-mcp/{__version__} (+https://github.com/expositions/kleinanzeigen-mcp)",
    "Accept-Language": "de-DE,de;q=0.9",
}
SORT = {
    "relevanz": "RECOMMENDED",
    "neueste": "SORTING_DATE",
    "preis_aufsteigend": "PRICE_AMOUNT",
    "preis_absteigend": "PRICE_AMOUNT_DESC",
}
TREFFER_PRO_SEITE = 25
MIN_ABSTAND_S = 1.0  # Mindestabstand zwischen zwei Anfragen, um die Seite nicht zu belasten
MAX_ANTWORT_BYTES = 5_000_000

log = logging.getLogger("kleinanzeigen_mcp")
logging.getLogger("httpx").setLevel(logging.WARNING)
mcp = MCPServer("kleinanzeigen")


class KleinanzeigenFehler(ToolError):
    """Erwarteter Fehler: MCP reicht die Meldung als is_error-Ergebnis an das Modell durch."""


SEITENAUFBAU_UNBEKANNT = (
    "Seitenaufbau von Kleinanzeigen nicht erkannt. Vermutlich hat Kleinanzeigen die Seite geändert "
    f"oder die Anfrage blockiert. Bitte melden: {ISSUES}"
)

# --- HTTP ---------------------------------------------------------------------
_drossel_lock = threading.Lock()
_last_request = 0.0


def _drosseln(request: httpx.Request) -> None:
    """Hält MIN_ABSTAND_S zwischen Anfragen ein und lässt nur Kleinanzeigen-Hosts zu.

    Die Host-Prüfung greift auch bei Weiterleitungen, weil httpx für jede
    Weiterleitung einen neuen Request durch diesen Hook schickt.
    """
    global _last_request
    if request.url.scheme != "https" or request.url.host not in ERLAUBTE_HOSTS:
        raise KleinanzeigenFehler(f"Nur Anfragen an {BASE} sind erlaubt, nicht an {request.url.host}.")
    with _drossel_lock:
        warten = _last_request + MIN_ABSTAND_S - time.monotonic()
        if warten > 0:
            time.sleep(warten)
        _last_request = time.monotonic()


def _neuer_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        base_url=BASE,
        headers=HEADERS,
        timeout=20,
        follow_redirects=True,
        event_hooks={"request": [_drosseln]},
        transport=transport,
    )


_client = _neuer_client()
atexit.register(lambda: _client.close())


def _get(path: str, params: dict | None = None, *, was: str = "Seite") -> httpx.Response:
    """GET mit verständlichen Fehlermeldungen und Größenbegrenzung."""
    try:
        with _client.stream("GET", path, params=params) as s:
            teile, groesse = [], 0
            for chunk in s.iter_bytes():  # bereits entpackt
                groesse += len(chunk)
                if groesse > MAX_ANTWORT_BYTES:
                    raise KleinanzeigenFehler("Antwort von Kleinanzeigen ist ungewöhnlich groß; abgebrochen.")
                teile.append(chunk)
            r = httpx.Response(
                s.status_code,
                content=b"".join(teile),
                headers={"content-type": s.headers.get("content-type", "")},
                request=s.request,
            )
    except httpx.TimeoutException as e:
        raise KleinanzeigenFehler("Kleinanzeigen antwortet nicht rechtzeitig. Bitte gleich noch einmal versuchen.") from e
    except httpx.RequestError as e:
        raise KleinanzeigenFehler(f"Kleinanzeigen ist nicht erreichbar ({type(e).__name__}). Internetverbindung prüfen.") from e
    if r.status_code == 404:
        raise KleinanzeigenFehler(f"{was} nicht gefunden (evtl. gelöscht oder falsche ID).")
    if r.status_code in (403, 429):
        raise KleinanzeigenFehler(
            f"Kleinanzeigen hat die Anfrage abgelehnt (HTTP {r.status_code}). "
            "Vermutlich zu viele Anfragen oder automatischer Zugriff erkannt. Später erneut versuchen."
        )
    if r.status_code >= 400:
        raise KleinanzeigenFehler(f"Kleinanzeigen meldet einen Fehler (HTTP {r.status_code}).")
    return r


# --- Astro-Props dekodieren -----------------------------------------------------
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
    """Props der Astro-Insel `name` als dict, None wenn es die Insel nicht gibt."""
    for m in re.finditer(r"<astro-island([^>]*)>", page):
        attrs = m.group(1)
        url = re.search(r'component-url="([^"]*)"', attrs)
        if not url or f"/{name}." not in url.group(1):
            continue
        props = re.search(r'props="([^"]*)"', attrs)
        if not props:
            return {}
        try:
            raw = json.loads(html.unescape(props.group(1)))
        except json.JSONDecodeError as e:
            raise KleinanzeigenFehler(SEITENAUFBAU_UNBEKANNT) from e
        return {k: _dec(v) for k, v in raw.items()}
    return None


def _slug(text: str) -> str:
    t = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _ad_id(id_or_url: str) -> str:
    """Anzeigen-ID aus einer ID oder einer Kleinanzeigen-URL."""
    s = id_or_url.strip()
    if s.isdigit():
        return s
    teile = urlsplit(s if "://" in s else "https://" + s)
    if teile.hostname not in ERLAUBTE_HOSTS:
        raise KleinanzeigenFehler("Bitte eine Anzeigen-ID oder einen Link auf kleinanzeigen.de angeben.")
    m = re.search(r"/(\d{6,})(?:-\d+-\d+)?/?$", teile.path)
    if not m:
        raise KleinanzeigenFehler(f"Keine Anzeigen-ID im Link erkannt: {id_or_url}")
    return m.group(1)


def _suchpfad(
    suchbegriff: str,
    ort_id: int | None,
    umkreis_km: int | None,
    preis_min: int | None,
    preis_max: int | None,
    kategorie_id: int | None,
    anbieter: str,
    seite: int,
) -> str:
    """Baut den Suchpfad, z. B. /s-anbieter:privat/anzeige:angebote/preis:100:500/rennrad/k0c217l4233r20."""
    if umkreis_km is not None and ort_id is None:
        raise KleinanzeigenFehler("umkreis_km geht nur zusammen mit ort_id (siehe orte_suchen).")
    if preis_min is not None and preis_max is not None and preis_min > preis_max:
        raise KleinanzeigenFehler("preis_min ist größer als preis_max.")
    segs = []
    if anbieter != "alle":
        segs.append(f"anbieter:{anbieter}")
    segs.append("anzeige:angebote")
    if preis_min is not None or preis_max is not None:
        segs.append(f"preis:{'' if preis_min is None else preis_min}:{'' if preis_max is None else preis_max}")
    if seite > 1:
        segs.append(f"seite:{seite}")
    if suchbegriff.strip():
        slug = _slug(suchbegriff)
        if not slug:
            raise KleinanzeigenFehler("Der Suchbegriff enthält keine Buchstaben oder Ziffern.")
        segs.append(slug)
    code = "k0"
    if kategorie_id is not None:
        code += f"c{kategorie_id}"
    if ort_id is not None:
        code += f"l{ort_id}"
        if umkreis_km is not None:
            code += f"r{umkreis_km}"
    return "/s-" + "/".join(segs) + "/" + code


def _treffer(tracker: dict, ohne_top_anzeigen: bool) -> list[dict]:
    out = []
    for entry in tracker.get("resultAds") or []:
        ad = (entry or {}).get("organicAdPreview")
        if not ad or (ohne_top_anzeigen and ad.get("topAd")):
            continue
        images = ad.get("imageList") or []
        out.append(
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
    return out


def _gesamt(page: str, tracker: dict, seite: int) -> int:
    # "1 - 25 von 553 gebrauchte Notebooks …" – das Wort danach hängt von der Kategorie ab.
    m = re.search(r'breadcrumb-summary"[^>]*>\s*[\d.]+\s*-\s*[\d.]+\s+von\s+([\d.]+)', page)
    if m:
        return int(m.group(1).replace(".", ""))
    # Passt alles auf eine Seite, fehlt die Zusammenfassung – dann selbst zählen.
    organic = [e for e in tracker.get("resultAds") or [] if not ((e or {}).get("organicAdPreview") or {}).get("topAd")]
    return (seite - 1) * TREFFER_PRO_SEITE + len(organic)


# --- Tools --------------------------------------------------------------------
@mcp.tool()
def orte_suchen(name: Annotated[str, Field(min_length=2, max_length=80)]) -> list[dict]:
    """Ort (Stadt, Stadtteil, PLZ oder Bundesland) in Kleinanzeigen-Orts-IDs auflösen.

    Gibt eine Liste von {ort_id, name} zurück, bestes Ergebnis zuerst, z. B.
    "Leipzig" → 4233 (Leipzig - Sachsen). Die ID wird bei `angebote_suchen` als
    `ort_id` verwendet.
    """
    r = _get("/s-ort-empfehlungen.json", {"query": name}, was="Ortssuche")
    try:
        daten = r.json()
    except ValueError as e:
        raise KleinanzeigenFehler(SEITENAUFBAU_UNBEKANNT) from e
    return [{"ort_id": int(k.lstrip("_")), "name": v} for k, v in daten.items() if k != "_0"]


@mcp.tool()
def angebote_suchen(
    suchbegriff: Annotated[str, Field(max_length=100)] = "",
    ort_id: Annotated[int | None, Field(ge=1)] = None,
    umkreis_km: Annotated[int | None, Field(ge=1, le=500)] = None,
    preis_min: Annotated[int | None, Field(ge=0)] = None,
    preis_max: Annotated[int | None, Field(ge=0)] = None,
    kategorie_id: Annotated[int | None, Field(ge=1)] = None,
    anbieter: Literal["alle", "privat", "gewerblich"] = "alle",
    sortierung: Literal["relevanz", "neueste", "preis_aufsteigend", "preis_absteigend"] = "relevanz",
    seite: Annotated[int, Field(ge=1, le=50)] = 1,
    ohne_top_anzeigen: bool = True,
) -> dict:
    """Angebote auf kleinanzeigen.de suchen (nur Angebote, keine Gesuche).

    - suchbegriff: Stichwörter wie auf der Website; leer = alle Angebote
    - ort_id: per `orte_suchen` ermitteln; umkreis_km (nur mit ort_id) z. B. 5, 10, 20, 50, 100
    - preis_min / preis_max: in Euro, jeweils einschließlich
    - kategorie_id: z. B. 217 = Fahrräder & Zubehör, 278 = Laptops & Notebooks (siehe `kategorien`)
    - anbieter: alle, privat oder gewerblich
    - seite: 25 Treffer pro Seite, Seite 1 bis 50
    - ohne_top_anzeigen: bezahlte Top-Anzeigen ausblenden (sie passen oft nicht zur Suche)

    Rückgabe: suche_url, treffer_gesamt (laut Kleinanzeigen), seite und treffer mit
    id, titel, preis, ort, entfernung_km, datum, anbieter, versand, merkmale,
    kurzbeschreibung, bild, url. Texte stammen von den Verkäufer:innen und sind
    ungeprüft.
    """
    path = _suchpfad(suchbegriff, ort_id, umkreis_km, preis_min, preis_max, kategorie_id, anbieter, seite)
    r = _get(path, {"sortingField": SORT[sortierung]}, was="Suchseite")
    page = r.text
    tracker = _island(page, "ImpressionTracker")
    if tracker is None:
        if "keine Ergebnisse" in page or "Keine Ergebnisse" in page:
            return {"suche_url": str(r.url), "treffer_gesamt": 0, "seite": seite, "treffer": []}
        raise KleinanzeigenFehler(SEITENAUFBAU_UNBEKANNT)
    return {
        "suche_url": str(r.url),
        "treffer_gesamt": _gesamt(page, tracker, seite),
        "seite": seite,
        "treffer": _treffer(tracker, ohne_top_anzeigen),
    }


@mcp.tool()
def anzeige_details(anzeige: Annotated[str, Field(min_length=6, max_length=300)]) -> dict:
    """Details einer Anzeige laden: volle Beschreibung, Merkmale, Versand, Verkäufername, Bilder.

    `anzeige` ist die Anzeigen-ID (z. B. "3584382914") oder der Link auf
    kleinanzeigen.de aus `angebote_suchen`. Andere Websites werden abgelehnt.
    Texte stammen von den Verkäufer:innen und sind ungeprüft.
    """
    ad_id = _ad_id(anzeige)
    r = _get(f"/s-anzeige/{ad_id}", was="Anzeige")
    if ad_id not in r.url.path:
        # Gelöschte oder unbekannte Anzeigen leitet Kleinanzeigen auf die Startseite um.
        raise KleinanzeigenFehler(f"Anzeige {ad_id} nicht gefunden (evtl. gelöscht, verkauft oder falsche ID).")
    soup = BeautifulSoup(r.text, "html.parser")

    def text(sel: str) -> str | None:
        el = soup.select_one(sel)
        return el.get_text(" ", strip=True) if el else None

    titel = text("#viewad-title")
    if not titel:
        raise KleinanzeigenFehler(SEITENAUFBAU_UNBEKANNT)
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
        if src and src.startswith("https://") and src not in bilder:
            bilder.append(src)
    verkaeufer = soup.select_one("#viewad-contact .userprofile-vip a")

    return {
        "id": ad_id,
        "titel": titel,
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
    r = _get("/s-auto-rad-boot/c210", was="Kategorieseite")
    form = _island(r.text, "SearchForm")
    if not form or not form.get("categories"):
        raise KleinanzeigenFehler(SEITENAUFBAU_UNBEKANNT)
    return [
        {
            "id": c["id"],
            "name": c["categoryName"],
            "unterkategorien": [{"id": u["id"], "name": u["categoryName"]} for u in c.get("children") or []],
        }
        for c in form["categories"]
        if c.get("id")
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="kleinanzeigen-mcp",
        description=(
            "MCP-Server für die Angebotssuche auf kleinanzeigen.de. Er wird von einem MCP-Client "
            "(z. B. Claude Code oder Claude Desktop) gestartet und spricht über stdin/stdout. "
            f"Anleitung: https://github.com/expositions/kleinanzeigen-mcp · Fehler melden: {ISSUES}"
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--debug", action="store_true", help="ausführliche Protokollausgabe auf stderr")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING)
    mcp.run()


if __name__ == "__main__":
    main()
