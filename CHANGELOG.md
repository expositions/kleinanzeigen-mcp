# Changelog

Alle nennenswerten Änderungen. Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach [Semantic Versioning](https://semver.org/lang/de/). Solange die Version mit 0 beginnt, können sich Werkzeug- und Parameternamen ändern.

## [0.2.0] – 2026-11-28

Überarbeitung nach einem Veröffentlichungscheck (Lizenzen, Fehler, Sicherheit, Datenschutz, Rechte, Bedienung, Installation).

### Geändert
- `angebote_suchen`: `nur_privat`/`nur_gewerblich` ersetzt durch `anbieter` (`alle`, `privat`, `gewerblich`).
- Ehrlicher User-Agent `kleinanzeigen-mcp/<Version>` statt eines vorgetäuschten Browsers.
- `kategorien` liest den Kategoriebaum von einer Kategorieseite.

### Behoben
- `anzeige_details` ruft nur noch kleinanzeigen.de auf; beliebige Links wurden vorher ungeprüft abgerufen. Auch Weiterleitungen auf andere Hosts werden blockiert.
- Mindestpreis 0 wurde ignoriert.
- Gelöschte Anzeigen, HTTP-Fehler, Sperren (403/429) und ein geänderter Seitenaufbau ergeben jetzt verständliche Fehlermeldungen statt leerer Ergebnisse; die Meldungen erreichen auch das Modell.
- Drosselung (1 Anfrage/s) ist jetzt threadsicher.

### Neu
- Prüfung der Eingaben (Wertebereiche, Umkreis nur mit Ort, Mindest- ≤ Höchstpreis).
- Größenbegrenzung für Antworten (5 MB).
- `--version`, `--help` und `--debug`.
- Tests ohne Netz (pytest), ruff, GitHub Actions für macOS, Linux und Windows mit Python 3.11–3.13, Dependabot.
- README: Nutzungsbedingungen, Datenschutz, Sicherheit, Parameter-Referenz, Installation für alle Systeme; SECURITY.md; Lizenzangabe in `pyproject.toml`.

## [0.1.0] – 2026-11-28

- Erste Version: `angebote_suchen`, `orte_suchen`, `anzeige_details`, `kategorien`.
