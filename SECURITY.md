# Sicherheit

## Unterstützte Versionen

Nur die jeweils neueste Version (derzeit 0.2.x) erhält Sicherheitskorrekturen.

## Lücke melden

Bitte melde Sicherheitslücken **nicht** als öffentliches Issue, sondern privat über GitHub: im Repository unter **Security → Report a vulnerability** ([direkter Link](https://github.com/expositions/kleinanzeigen-mcp/security/advisories/new)).

Falls dieser Weg nicht angeboten wird, eröffne ein Issue nur mit der Bitte um einen privaten Kontakt, ohne Details zur Lücke.

Beschreibe, was passiert, wie man es nachstellt und welche Version betroffen ist. Du bekommst in der Regel innerhalb von 14 Tagen eine Antwort. Dies ist ein privates Freizeitprojekt ohne zugesicherte Reaktionszeiten.

## Was zum Schutz eingebaut ist

- Der Server ruft nur `https://www.kleinanzeigen.de` auf, auch bei Weiterleitungen.
- Eingaben werden geprüft und begrenzt, Antworten sind auf 5 MB begrenzt.
- Er speichert nichts und braucht keine Zugangsdaten.

Anzeigentexte sind Inhalte Dritter und können Anweisungen an KI-Modelle enthalten (Prompt Injection). Siehe Abschnitt „Sicherheit“ in der [README](README.md).
