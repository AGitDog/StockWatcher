# Übergabe: Sprint 15, übersichtliche Trades-Seite

**Auftrag (PO, 31.12.2026):** Entwurf A umsetzen, jedes Depot einzeln, ETF-Kauf als Depot. Umsetzung: Claude. Prüfung: Antigravity (nur Text).

## Rückmeldung
- `app.py`: eine Rangliste mit aufklappbaren Depots statt fünf Tabellen, vollständige Aktionsliste mit Begründung und Filter. Startseite nennt kein „bestes Depot“ mehr, solange keines 12 Monate läuft. Hilfe angepasst.
- `paper_bot.py`: neue Buchungen speichern Platz, Stop-Kurs und Höchststand. Handelsregeln unverändert.
- Tests: `tests/test_sprint15_trades_page.py` neu. Tests der entfernten Tabellen prüfen jetzt die neue Liste.

## Prüfungen
- Seite im echten Browser mit Streamlit 1.29.0 und 1.69.0 geöffnet, PC hell und Handy dunkel: 12 Depots und der ETF, Aufklappen und Filter gehen (28 Aktionen, 24 Käufe, 4 Verkäufe), nichts ragt über den Rand.
- Echter Zustand vom 30.12.2026: Jede gespeicherte Buchung steht in der Liste ihres Depots.
- Alter und neuer Bot über 50 Handelstage mit denselben Zufallskursen: 2.817 Buchungen, bis auf die neuen Angaben identisch.
- 570 Tests bestanden, 23 Live-Tests übersprungen.

## Review (Antigravity)
| Runde | Ergebnis | Inhalt |
|---|---|---|
| Code 1 | ABLEHNUNG | Übernommen: „Höchster Schlusskurs“ konnte der Kaufkurs sein, Platz bei Monatsverkäufen, leerer Grund, Reihenfolge bei gleichem gerundetem Abstand, „Noch keine Aktien“ nach Komplettverkauf, „+0 €“, Schutz in der Kurve, „Strategien“ auf der Startseite. Nicht übernommen: fehlende Felder `fresh`, `last_run`, `etf`, leeres `equity`, `pending: null`. Der Bot schreibt diese Felder bei jedem Lauf, und ohne Tageswerte bricht die Seite vorher mit einem Hinweis ab. |
| Code 2 | **FREIGABE** | keine neuen Befunde |

## Veröffentlichung
01.01.2027: Der PO gab das Hochladen im Chat frei.
