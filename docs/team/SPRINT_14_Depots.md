# Übergabe: Sprint 14, neue Spieldepots und Kursspanne

**Auftrag (PO, 28.12.2026):** Spec, Planning, Umsetzung mit Tests und Commit in einem Zug. Umsetzung: Claude. Prüfung: Antigravity (nur Text).

## Rückmeldung
- `paper_bot.py`: Spanne statt Gebühr, Umstellung des alten Zustands, Regeln `buffer` und `etf`, gemeinsamer ETF-Maßstab, Listen-Durchschnitt.
- `stock_agent.py`: Feld `split_bars` im Snapshot, nur bei einem Split in den letzten 30 Handelstagen.
- `lot_filter.py`: Grenze für Tokio-Pakete berücksichtigt die Spanne.
- `app.py`, `README.md`: zwölf Depots, gemeinsamer Vergleich, Hilfe.
- Tests: `tests/test_sprint14_depots.py` neu. In `tests/test_paper_bot.py` erwarten fünf Tests jetzt die Spanne statt der Gebühr.

## Prüfungen
- Alle Tests ohne Fehler: 546 bestanden, 23 Live-Tests übersprungen.
- Alle Handelstage seit 06.11.2026 mit echten Daten an einer Kopie nachgespielt: kein negatives Konto, nie mehr als 20 Aktien, keine Firma doppelt.
- Umstellung an einer Kopie des echten `state.json`: Buchungen und Verlauf der alten Depots unverändert, nur `config` geändert. Die 20 Aktien je Puffer-Depot halten die Branchengrenze ein.
- Zweiter Lauf mit denselben Daten: keine Änderung. Mit neu geladenen Wechselkursen ändert sich nur die Bewertung.
- Echter Split SNDK: Korb rechnet 1:8 um. Snapshot vom Abend vor dem Split, dessen Kurs Yahoo schon angepasst hatte: keine doppelte Umrechnung.
- Echter Abruf für AAPL, SAP.DE, 7203.T, HSBA.L, TSM, ITRK.L, SNDK in Ordnung.
- Alle Seiten der App öffnen mit altem, umgestelltem und nachgespieltem Zustand.

## Review (Antigravity)
| Runde | Ergebnis | Inhalt |
|---|---|---|
| Spec 3 | ABLEHNUNG | 8 Befunde zu ETF-Regeln, eingearbeitet |
| Spec 4 und Plan | FREIGABE | 4 Präzisierungen, eingearbeitet |
| Code 1 | ABLEHNUNG | Split ohne Wechselkurs, Split nach ausgefallenem Lauf, Feiertag, Nullkurse; behoben und getestet |
| Code 2 und App | ABLEHNUNG | Split an einem Tag ohne Preis, Kursdatum im Korb, Linien-Depot mit Start in bar; behoben. Mehrere Befunde zur App trafen nicht zu, weil Standardwerte und Spalten schon ergänzt werden |
| Code 3 | ABLEHNUNG | Bar-Start wurde nach dem ersten Kauf vergessen; behoben |
| Code 4 | **FREIGABE** | keine Befunde |

**Bekannte Grenze:** Listet Yahoo für dieselbe Aktie gleichzeitig einen Spin-off und einen noch nicht vollzogenen Split, kann die Umrechnung falsch sein. Das galt schon vorher und ist sehr selten.

## Veröffentlichung
- 28.12.2026: Der PO gab das Hochladen im Chat frei. Vorher Stand geholt und Tests erneut gelaufen (546 bestanden, 23 Live-Tests übersprungen). Push `a7a70e6` auf `main`, Ankunft geprüft.
- Offen: Kontrolle des ersten Nachtlaufs mit dem neuen Code. Die Online-Seite wurde nicht geöffnet.
