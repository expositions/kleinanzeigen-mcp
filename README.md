# kleinanzeigen-mcp

*MCP server to search offers on kleinanzeigen.de from Claude or any other MCP client. (German UI)*

Mit diesem MCP-Server kann Claude auf kleinanzeigen.de nach Angeboten suchen, Orte auflösen und einzelne Anzeigen im Detail lesen. Du fragst zum Beispiel „Such mir ein Rennrad bis 500 € im Umkreis von 20 km um Leipzig, nur privat, neueste zuerst“, und Claude ruft die passenden Werkzeuge auf.

Der Server liest nur öffentlich sichtbare Seiten, ohne Anmeldung. Er kann nichts kaufen, keine Nachrichten schreiben und keine Anzeigen anlegen.

> Inoffizielles Projekt, nicht mit Kleinanzeigen verbunden. Kleinanzeigen bietet keine öffentliche API an; der Server liest die Suchseiten so, wie ein Browser sie bekommt. Ändert Kleinanzeigen den Seitenaufbau, kann er ausfallen.

## Werkzeuge

| Werkzeug | Was es tut |
|---|---|
| `angebote_suchen` | Angebote suchen. Filter: Suchbegriff, Ort und Umkreis, Preis von/bis, Kategorie, nur privat oder nur gewerblich, Sortierung (Relevanz, Neueste, Preis auf- oder absteigend), Seite (25 Treffer pro Seite). Blendet bezahlte Top-Anzeigen aus, die nicht zur Suche passen. |
| `orte_suchen` | Macht aus einem Ortsnamen oder einer PLZ die Orts-ID, z. B. „Leipzig“ → 4233, „Rheinland-Pfalz“ → 4938 |
| `anzeige_details` | Lädt eine Anzeige: volle Beschreibung, Merkmale (Zustand, Marke, RAM …), Versand, Verkäufername, Bilder |
| `kategorien` | Listet Kategorien mit IDs, z. B. 217 = Fahrräder & Zubehör, 278 = Laptops & Notebooks |

## Installation

Voraussetzungen: [uv](https://docs.astral.sh/uv/) und ein MCP-Client wie Claude Code oder Claude Desktop. uv lädt Python 3.11+ und die Abhängigkeiten (`mcp`, `httpx`, `beautifulsoup4`) beim ersten Start selbst.

```bash
git clone https://github.com/expositions/kleinanzeigen-mcp.git ~/Code/kleinanzeigen-mcp
```

In Claude Code eintragen (für alle Projekte):

```bash
claude mcp add kleinanzeigen -s user -- uv run --directory ~/Code/kleinanzeigen-mcp kleinanzeigen-mcp
```

Für Claude Desktop in `claude_desktop_config.json` unter `mcpServers`:

```json
"kleinanzeigen": {
  "command": "uv",
  "args": ["run", "--directory", "/Users/DEIN-NAME/Code/kleinanzeigen-mcp", "kleinanzeigen-mcp"]
}
```

Danach eine neue Sitzung starten; die Werkzeuge erscheinen als `kleinanzeigen`.

## Beispiele

- „Such mir MacBooks mit mindestens 48 GB RAM, deutschlandweit, günstigste zuerst.“
- „Welche Kinderfahrräder gibt es in Rheinland-Pfalz unter 150 €? Zeig mir die Details der drei besten.“
- „Neue Angebote für ‚Thermomix‘ im Umkreis von 30 km um Mainz, nur privat.“

## So funktioniert es

| Quelle | Wofür |
|---|---|
| Suchseite `/s-…/k0…` | Kleinanzeigen baut die Ergebnisliste mit Astro. Die Treffer stecken als strukturierte Daten in der Komponente `ImpressionTracker`, der Server liest sie dort aus. Filter stecken im Pfad (`anbieter:privat`, `preis:100:500`, `seite:2`, `c217`, `l4233r20`), die Sortierung im Parameter `sortingField`. |
| `/s-ort-empfehlungen.json` | Ortsnamen → Orts-ID |
| Anzeigenseite | Feste HTML-IDs (`viewad-title`, `viewad-price`, `viewad-details` …) |

Der Server wartet zwischen zwei Anfragen mindestens eine Sekunde, um die Seite nicht zu belasten.

## Grenzen

- Die Suche ist eine Stichwortsuche von Kleinanzeigen. Sie findet auch Zubehör (bei „Rennrad“ etwa Sättel); grenz mit `kategorie_id` ein.
- Merkmale wie RAM oder Zustand stammen aus den Angaben der Verkäufer und sind nicht geprüft.
- Nur Angebote, keine Gesuche; keine Anmeldung, keine Merkliste, keine Nachrichten.

## Lizenz

MIT – siehe [LICENSE](LICENSE). Die Inhalte der Anzeigen gehören den jeweiligen Verkäufern bzw. Kleinanzeigen.
