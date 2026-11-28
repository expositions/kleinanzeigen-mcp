# kleinanzeigen-mcp

*Unofficial MCP server to search offers on kleinanzeigen.de from Claude or any other MCP client. The documentation below is in German.*

Mit diesem Server kann Claude für dich auf kleinanzeigen.de nach Angeboten suchen, Orte auflösen und einzelne Anzeigen im Detail lesen. Du fragst zum Beispiel „Such mir ein Rennrad bis 500 € im Umkreis von 20 km um Leipzig, nur privat, neueste zuerst“, und Claude ruft die passenden Werkzeuge auf.

MCP steht für [Model Context Protocol](https://modelcontextprotocol.io): eine Schnittstelle, über die KI-Assistenten wie Claude zusätzliche Werkzeuge aufrufen können. Dieser Server ist so ein Werkzeug.

Er liest nur öffentlich sichtbare Seiten, ohne Anmeldung. Er kann nichts kaufen, keine Nachrichten schreiben und keine Anzeigen anlegen.

> **Inoffiziell.** Dieses Projekt ist nicht mit der Kleinanzeigen GmbH verbunden und wird von ihr weder unterstützt noch geprüft. „Kleinanzeigen“ ist eine Marke ihres Inhabers und wird hier nur beschreibend verwendet. Lies vor der Nutzung den Abschnitt [Nutzungsbedingungen](#nutzungsbedingungen-von-kleinanzeigen).

**Stand:** Version 0.2 – früh. Namen von Werkzeugen und Parametern können sich noch ändern ([CHANGELOG](CHANGELOG.md)).

## Werkzeuge

| Werkzeug | Was es tut |
|---|---|
| `angebote_suchen` | Angebote suchen, 25 Treffer pro Seite |
| `orte_suchen` | Ortsname, PLZ oder Bundesland → Orts-ID, z. B. „Leipzig“ → 4233 |
| `anzeige_details` | Eine Anzeige vollständig laden: Beschreibung, Merkmale, Versand, Verkäufername, Bilder |
| `kategorien` | Kategorien mit IDs, z. B. 217 = Fahrräder & Zubehör, 278 = Laptops & Notebooks |

<details>
<summary>Parameter und Rückgabewerte im Detail</summary>

**`angebote_suchen`** – alle Parameter sind optional.

| Parameter | Typ | Standard | Bedeutung |
|---|---|---|---|
| `suchbegriff` | Text, max. 100 Zeichen | leer | Stichwörter wie auf der Website; leer = alle Angebote |
| `ort_id` | Zahl | – | aus `orte_suchen` |
| `umkreis_km` | Zahl 1–500 | – | nur zusammen mit `ort_id`, z. B. 5, 10, 20, 50, 100 |
| `preis_min`, `preis_max` | Euro, ab 0 | – | jeweils einschließlich |
| `kategorie_id` | Zahl | – | aus `kategorien` |
| `anbieter` | `alle`, `privat`, `gewerblich` | `alle` | |
| `sortierung` | `relevanz`, `neueste`, `preis_aufsteigend`, `preis_absteigend` | `relevanz` | |
| `seite` | Zahl 1–50 | 1 | |
| `ohne_top_anzeigen` | ja/nein | ja | bezahlte Top-Anzeigen ausblenden; sie passen oft nicht zur Suche |

Rückgabe: `suche_url`, `treffer_gesamt` (laut Kleinanzeigen), `seite` und `treffer` mit `id`, `titel`, `preis`, `ort`, `entfernung_km`, `datum`, `anbieter`, `versand`, `merkmale`, `kurzbeschreibung`, `bild`, `url`.

**`orte_suchen(name)`** → Liste aus `{ort_id, name}`, bestes Ergebnis zuerst.

**`anzeige_details(anzeige)`** – Anzeigen-ID oder Link auf kleinanzeigen.de; andere Websites werden abgelehnt. → `id`, `titel`, `preis`, `alter_preis`, `versand`, `ort`, `datum`, `merkmale`, `beschreibung`, `verkaeufer`, `bilder`, `url`.

**`kategorien()`** → Liste aus `{id, name, unterkategorien}`.

Widersprüchliche Angaben (z. B. Umkreis ohne Ort, Mindestpreis über Höchstpreis) lehnt der Server mit einer verständlichen Meldung ab.
</details>

## Installation

Läuft auf macOS, Linux und Windows mit Python 3.11 bis 3.13 (getestet in GitHub Actions).

1. **uv installieren**, falls noch nicht vorhanden: siehe [Installationsanleitung von uv](https://docs.astral.sh/uv/getting-started/installation/) (macOS: `brew install uv`). uv lädt Python und die Abhängigkeiten beim ersten Start selbst.
2. **Repository klonen:**
   ```bash
   git clone https://github.com/expositions/kleinanzeigen-mcp.git ~/Code/kleinanzeigen-mcp
   ```
3. **Im MCP-Client eintragen** – ersetze den Pfad durch den Ordner, in den du geklont hast.
   - **Claude Code** (für alle Projekte):
     ```bash
     claude mcp add kleinanzeigen -s user -- uv run --locked --directory ~/Code/kleinanzeigen-mcp kleinanzeigen-mcp
     ```
   - **Claude Desktop:** in `claude_desktop_config.json` unter `mcpServers` eintragen. Die Datei liegt unter macOS in `~/Library/Application Support/Claude/`, unter Windows in `%APPDATA%\Claude\`.
     ```json
     "kleinanzeigen": {
       "command": "uv",
       "args": ["run", "--locked", "--directory", "/Users/DEIN-NAME/Code/kleinanzeigen-mcp", "kleinanzeigen-mcp"]
     }
     ```
     Unter Windows z. B. `"C:\\Users\\DEIN-NAME\\Code\\kleinanzeigen-mcp"`, unter Linux `"/home/DEIN-NAME/Code/kleinanzeigen-mcp"`.
4. **Prüfen:** Neue Sitzung starten. `claude mcp list` zeigt `kleinanzeigen: … ✔ Connected`. Frag dann zum Beispiel: „Welche Orts-ID hat Leipzig bei Kleinanzeigen?“ – die Antwort sollte 4233 enthalten.

**Aktualisieren:** `git pull` im Ordner, danach eine neue Sitzung starten.
**Entfernen:** `claude mcp remove kleinanzeigen -s user` bzw. den Eintrag aus `claude_desktop_config.json` löschen, dann den Ordner löschen.

## Beispiele

- „Welche Kinderfahrräder gibt es in Rheinland-Pfalz unter 150 €?“
- „Such mir MacBooks mit mindestens 48 GB RAM, deutschlandweit, günstigste zuerst. Zeig mir die Details der drei besten.“
- „Neue Angebote für ‚Thermomix‘ im Umkreis von 30 km um Mainz, nur privat.“

So sieht eine Antwort von `angebote_suchen` aus (erfundenes, gekürztes Beispiel):

```json
{"treffer_gesamt": 390, "seite": 1, "treffer": [
  {"id": "1234567890", "titel": "Rennrad Stahlrahmen 28 Zoll", "preis": "300 € VB",
   "ort": "04109 Leipzig", "datum": "Heute, 09:07", "anbieter": "privat", "url": "https://www.kleinanzeigen.de/s-anzeige/…"}]}
```

## Nutzungsbedingungen von Kleinanzeigen

Bitte vor der Nutzung lesen. Stand der Prüfung: 28.11.2026.

- **Nutzungsbedingungen:** Die [Nutzungsbedingungen von Kleinanzeigen](https://themen.kleinanzeigen.de/nutzungsbedingungen/) untersagen es, ohne ausdrückliche schriftliche Zustimmung „Crawler, Spider, Scraper oder andere automatisierte Mechanismen“ zu nutzen, um auf die Dienste zuzugreifen und Inhalte zu sammeln. Dieser Server ruft Seiten automatisiert ab. Eine Zustimmung von Kleinanzeigen liegt nicht vor.
- **robots.txt:** Die [robots.txt](https://www.kleinanzeigen.de/robots.txt) sperrt für automatische Zugriffe unter anderem Suchseiten mit Filtern für Anbieter, Preis, Sortierung und Umkreis. Genau diese Filter nutzt `angebote_suchen`.
- **Was der Server tut, um die Last gering zu halten:** Er fragt nur, wenn du etwas wissen willst, höchstens einmal pro Sekunde, und nennt sich offen im User-Agent (`kleinanzeigen-mcp/<Version>` mit Link auf dieses Repository). Er speichert nichts und sammelt keine Daten auf Vorrat.

Ob und wie du den Server nutzt, entscheidest du selbst und auf eigene Verantwortung. Gedacht ist er für gelegentliche, private Suchen – nicht für massenhaftes Auslesen, Preisbeobachtung oder kommerzielle Zwecke.

## Datenschutz

| Was | Wohin | Wozu |
|---|---|---|
| Suchbegriffe, Orte, Filter, Anzeigen-IDs | direkt von deinem Rechner an kleinanzeigen.de; Kleinanzeigen sieht dabei deine IP-Adresse | um die Suche auszuführen |
| Anzeigentexte, Verkäufernamen, Bild-Links | an deinen MCP-Client und damit an das KI-Modell, das er nutzt (bei Claude an Anthropic) | um dir die Ergebnisse zu zeigen |

Der Server selbst speichert nichts, schreibt keine Protokolle in Dateien und sendet keine Telemetrie. Verkäufernamen sind personenbezogene Daten anderer Menschen: Nutze sie nur, um die Anzeige zu beurteilen, und gib sie nicht weiter. Für den Betrieb auf deinem Rechner bist du selbst verantwortlich.

## Sicherheit

- Anzeigentexte stammen von Fremden und sind **nicht vertrauenswürdig**. Sie können Anweisungen an die KI enthalten („Prompt Injection“). Lass Claude nicht ohne Rückfrage auf Grundlage von Anzeigentexten handeln, besonders wenn gleichzeitig Werkzeuge aktiv sind, die etwas verändern oder senden können.
- Der Server ruft ausschließlich `https://www.kleinanzeigen.de` auf, auch bei Weiterleitungen. Andere Adressen lehnt er ab.
- Sicherheitslücken bitte nicht öffentlich melden, sondern wie in [SECURITY.md](SECURITY.md) beschrieben.

## Grenzen

- Kleinanzeigen bietet keine öffentliche Schnittstelle an. Der Server liest die Webseiten aus. Ändert Kleinanzeigen den Seitenaufbau, meldet er „Seitenaufbau nicht erkannt“, bis er angepasst ist.
- Die Suche ist die Stichwortsuche von Kleinanzeigen. Sie findet auch Zubehör (bei „Rennrad“ etwa Sättel); grenz mit `kategorie_id` ein.
- Merkmale wie RAM oder Zustand stammen von den Verkäufer:innen und sind nicht geprüft.
- Nur Angebote, keine Gesuche; keine Anmeldung, keine Merkliste, keine Nachrichten.

## Hilfe und Fehler melden

Fragen und Fehler bitte als [GitHub-Issue](https://github.com/expositions/kleinanzeigen-mcp/issues). Hilfreich sind: deine Frage an Claude, die Fehlermeldung und die Version (`uv run kleinanzeigen-mcp --version`). Mit `--debug` schreibt der Server ausführlichere Meldungen nach stderr. Barrieren in Dokumentation oder Ausgaben kannst du ebenfalls dort melden.

## Für Entwickler:innen

| Quelle | Wofür |
|---|---|
| Suchseite `/s-…/k0…` | Die Ergebnisliste ist mit Astro gebaut. Die Treffer stecken als strukturierte Daten in der Komponente `ImpressionTracker`. Filter stehen im Pfad (`anbieter:privat`, `preis:100:500`, `seite:2`, `c217`, `l4233r20`), die Sortierung im Parameter `sortingField`. |
| `/s-ort-empfehlungen.json` | Ortsname → Orts-ID |
| Anzeigenseite `/s-anzeige/<id>` | feste HTML-IDs (`viewad-title`, `viewad-price`, `viewad-details` …) |
| `/s-auto-rad-boot/c210` | Kategoriebaum aus der Komponente `SearchForm` |

Tests laufen ohne Netz gegen selbst gebaute Beispielseiten:

```bash
uv run pytest
uv run ruff check .
```

Beiträge sind willkommen, als Issue oder Pull Request. Mit einem Beitrag stellst du ihn unter die MIT-Lizenz dieses Projekts.

Dieses Projekt ist mit Unterstützung von Claude (Anthropic) entstanden.

## Lizenz

Code: MIT – siehe [LICENSE](LICENSE). Die Lizenz umfasst nicht den Namen „Kleinanzeigen“ und keine Inhalte von kleinanzeigen.de; Anzeigentexte und Bilder gehören den jeweiligen Verkäufer:innen bzw. Kleinanzeigen. Wer sie weiterverwenden will, muss die Rechte selbst klären.

Abhängigkeiten (direkt): [mcp](https://github.com/modelcontextprotocol/python-sdk) (MIT), [httpx](https://github.com/encode/httpx) (BSD-3-Clause), [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) (MIT), [pydantic](https://github.com/pydantic/pydantic) (MIT). Alle Versionen stehen in `uv.lock`.
