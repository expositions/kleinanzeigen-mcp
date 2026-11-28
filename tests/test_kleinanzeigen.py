"""Tests ohne Netzwerk: Kleinanzeigen wird mit selbst gebauten Mini-Seiten nachgestellt."""

import html
import json

import httpx
import pytest

import kleinanzeigen_mcp as k


def astro_props(obj):
    """Kodiert ein Python-Objekt so, wie Astro Props serialisiert ([0, wert] / [1, liste])."""
    if isinstance(obj, dict):
        return [0, {key: astro_props(v) for key, v in obj.items()}]
    if isinstance(obj, list):
        return [1, [astro_props(v) for v in obj]]
    return [0, obj]


def island(name, props):
    raw = {key: astro_props(v) for key, v in props.items()}
    return f'<astro-island component-url="/assets/{name}.abc123.js" props="{html.escape(json.dumps(raw), quote=True)}"></astro-island>'


def ad(id_, title, price, top=False, poster="PRIVATE"):
    return {
        "organicAdPreview": {
            "id": id_,
            "title": title,
            "price": price,
            "topAd": top,
            "posterType": poster,
            "locationName": "04109",
            "parentLocationName": "Leipzig",
            "sortingDate": "Heute, 10:00",
            "seoLink": f"/s-anzeige/testanzeige/{id_}-217-1",
            "attributes": ["Zustand: Gut"],
            "imageList": [{"adTableThumbnailLargeUrl": "https://img.example/1.jpg"}],
        }
    }


SUCHSEITE = '<span id="srp-breadcrumb-summary" class="x">1 - 25 von 1.234 Ergebnissen</span>' + island(
    "ImpressionTracker",
    {"resultAds": [ad(111111111, "Top-Auto", "9.999 €", top=True, poster="COMMERCIAL"), ad(222222222, "Rennrad", "300 € VB")]},
)
DETAILSEITE = """
<h1 id="viewad-title">Rennrad Stahl</h1><h2 id="viewad-price"> 300 € VB</h2>
<span id="viewad-locality">04109 Leipzig</span>
<div id="viewad-extra-info"><span>28.11.2026</span></div>
<div id="viewad-details"><li class="addetailslist--detail">Zustand<span class="addetailslist--detail--value">Gut</span></li></div>
<p id="viewad-description-text">Gut gepflegt.</p>
<div id="viewad-contact"><span class="userprofile-vip"><a href="#">Testverkäufer</a></span></div>
"""


@pytest.fixture
def fake_site(monkeypatch):
    """Ersetzt den HTTP-Client durch eine nachgestellte Kleinanzeigen-Seite und merkt sich die Anfragen."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        path = request.url.path
        if path == "/s-ort-empfehlungen.json":
            return httpx.Response(200, json={"_0": "Deutschland", "_4233": "Leipzig - Sachsen"})
        if path == "/s-anzeige/222222222":
            return httpx.Response(200, html=DETAILSEITE)
        if path == "/s-anzeige/333333333":  # gelöschte Anzeige → Startseite
            return httpx.Response(302, headers={"location": "https://www.kleinanzeigen.de/"})
        if path == "/":
            return httpx.Response(200, html="<title>Startseite</title>")
        if "kaputt" in path:
            return httpx.Response(200, html="<html>neues Layout</html>")
        if "gesperrt" in path:
            return httpx.Response(429)
        if path == "/s-auto-rad-boot/c210":
            cats = {
                "categories": [
                    {"id": 0, "categoryName": "Alle", "children": []},
                    {
                        "id": 210,
                        "categoryName": "Auto, Rad & Boot",
                        "children": [{"id": 217, "categoryName": "Fahrräder & Zubehör", "children": []}],
                    },
                ]
            }
            return httpx.Response(200, html=island("SearchForm", cats))
        return httpx.Response(200, html=SUCHSEITE)

    monkeypatch.setattr(k, "_client", k._neuer_client(httpx.MockTransport(handler)))
    monkeypatch.setattr(k, "MIN_ABSTAND_S", 0)
    return calls


# --- reine Hilfsfunktionen ------------------------------------------------------
def test_dec_roundtrip():
    obj = {"a": 1, "b": [1, {"c": "x"}], "d": None}
    assert k._dec(astro_props(obj)) == obj


def test_island_findet_props_und_none_wenn_fehlt():
    seite = island("ImpressionTracker", {"resultAds": []})
    assert k._island(seite, "ImpressionTracker") == {"resultAds": []}
    assert k._island(seite, "SearchForm") is None


def test_island_kaputtes_json_gibt_verstaendlichen_fehler():
    with pytest.raises(k.KleinanzeigenFehler, match="Seitenaufbau"):
        k._island('<astro-island component-url="/x/ImpressionTracker.1.js" props="{kaputt"></astro-island>', "ImpressionTracker")


@pytest.mark.parametrize(
    ("text", "slug"),
    [("Rennrad", "rennrad"), ("Woom 4", "woom-4"), ("Größe Übergröße", "groesse-uebergroesse"), ("  MacBook Pro M1  ", "macbook-pro-m1")],
)
def test_slug(text, slug):
    assert k._slug(text) == slug


@pytest.mark.parametrize(
    ("eingabe", "id_"),
    [
        ("3584382914", "3584382914"),
        ("https://www.kleinanzeigen.de/s-anzeige/macbook/3584382914-278-6451", "3584382914"),
        ("www.kleinanzeigen.de/s-anzeige/macbook/3584382914-278-6451", "3584382914"),
    ],
)
def test_ad_id(eingabe, id_):
    assert k._ad_id(eingabe) == id_


@pytest.mark.parametrize(
    "eingabe",
    ["http://localhost:8080/?123456", "https://evil.example/s-anzeige/x/3584382914-1-1", "http://169.254.169.254/123456", "keine id"],
)
def test_ad_id_lehnt_fremde_hosts_ab(eingabe):
    with pytest.raises(k.KleinanzeigenFehler):
        k._ad_id(eingabe)


def test_suchpfad_alle_filter():
    pfad = k._suchpfad("Rennrad", 4233, 20, 0, 500, 217, "privat", 2)
    assert pfad == "/s-anbieter:privat/anzeige:angebote/preis:0:500/seite:2/rennrad/k0c217l4233r20"


def test_suchpfad_minimal():
    assert k._suchpfad("", None, None, None, None, None, "alle", 1) == "/s-anzeige:angebote/k0"


@pytest.mark.parametrize(
    ("args", "meldung"),
    [
        (("rad", None, 10, None, None, None, "alle", 1), "umkreis_km"),
        (("rad", None, None, 500, 100, None, "alle", 1), "preis_min"),
        (("!!!", None, None, None, None, None, "alle", 1), "Suchbegriff"),
    ],
)
def test_suchpfad_lehnt_widersprueche_ab(args, meldung):
    with pytest.raises(k.KleinanzeigenFehler, match=meldung):
        k._suchpfad(*args)


# --- Werkzeuge mit nachgestellter Website --------------------------------------
def test_orte_suchen(fake_site):
    assert k.orte_suchen("Leipzig") == [{"ort_id": 4233, "name": "Leipzig - Sachsen"}]


def test_angebote_suchen_filtert_top_anzeigen(fake_site):
    r = k.angebote_suchen("Rennrad", sortierung="neueste")
    assert r["treffer_gesamt"] == 1234
    assert [t["id"] for t in r["treffer"]] == ["222222222"]
    t = r["treffer"][0]
    assert t["preis"] == "300 € VB" and t["ort"] == "04109 Leipzig" and t["anbieter"] == "privat"
    assert fake_site[-1].url.params["sortingField"] == "SORTING_DATE"
    assert "kleinanzeigen-mcp/" in fake_site[-1].headers["user-agent"]


def test_angebote_suchen_mit_top_anzeigen(fake_site):
    r = k.angebote_suchen("Rennrad", ohne_top_anzeigen=False)
    assert len(r["treffer"]) == 2


def test_angebote_suchen_unbekanntes_layout_meldet_fehler(fake_site):
    with pytest.raises(k.KleinanzeigenFehler, match="Seitenaufbau"):
        k.angebote_suchen("kaputt")


def test_http_429_wird_verstaendlich(fake_site):
    with pytest.raises(k.KleinanzeigenFehler, match="abgelehnt"):
        k.angebote_suchen("gesperrt")


def test_anzeige_details(fake_site):
    d = k.anzeige_details("222222222")
    assert d["titel"] == "Rennrad Stahl"
    assert d["merkmale"] == {"Zustand": "Gut"}
    assert d["verkaeufer"] == "Testverkäufer"
    assert d["datum"] == "28.11.2026"


def test_anzeige_details_geloescht(fake_site):
    with pytest.raises(k.KleinanzeigenFehler, match="nicht gefunden"):
        k.anzeige_details("333333333")


def test_anzeige_details_fragt_nie_fremde_hosts_an(fake_site):
    with pytest.raises(k.KleinanzeigenFehler):
        k.anzeige_details("http://localhost:8080/?123456")
    assert fake_site == []


def test_weiterleitung_auf_fremden_host_wird_blockiert(monkeypatch):
    def handler(request):
        return httpx.Response(302, headers={"location": "http://127.0.0.1/geheim"})

    monkeypatch.setattr(k, "_client", k._neuer_client(httpx.MockTransport(handler)))
    monkeypatch.setattr(k, "MIN_ABSTAND_S", 0)
    with pytest.raises(k.KleinanzeigenFehler, match="Nur Anfragen"):
        k.orte_suchen("Leipzig")


def test_kategorien(fake_site):
    assert k.kategorien() == [{"id": 210, "name": "Auto, Rad & Boot", "unterkategorien": [{"id": 217, "name": "Fahrräder & Zubehör"}]}]


def test_fehlermeldung_erreicht_das_modell():
    """mcp 2.x reicht nur ToolError-Meldungen an das Modell durch, alles andere wird versteckt."""
    from mcp.server.mcpserver.exceptions import ToolError

    assert issubclass(k.KleinanzeigenFehler, ToolError)
