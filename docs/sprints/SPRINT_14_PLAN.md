# Sprint 14: Umsetzungsplan

**Stand:** 28.12.2026, alle sechs Pakete erledigt und veröffentlicht (Commit `a7a70e6`). Der PO hat Planning, Umsetzung und Commit in einem Zug beauftragt, die Halt-Punkte entfallen deshalb für diesen Sprint. Umsetzung: Claude. Prüfung: Antigravity (nur Text, unter 20 KB), geplant je Paket, tatsächlich nach Themen geteilt.

| Nr. | Paket | Dateien | Fertig, wenn |
|---|---|---|---|
| 1 | Kursspanne, Umstellung alter Zustand | `paper_bot.py`, `lot_filter.py` | Kosten je Börse stimmen, Kopie des echten Zustands bleibt bis auf `config` gleich |
| 2 | Drei Puffer-Depots, doppelte Firmen | `paper_bot.py` | Platz 50/51, Branchengrenze, 89/90 %, Tokio, 7 Tage, ASML-Paar getestet |
| 3 | Vier ETF-Depots, ETF im gemeinsamen Vergleich | `paper_bot.py` | Grenzwerte, Feiertag, ausgefallener und doppelter Lauf, Splits getestet; ohne Signal gleich dem ETF |
| 4 | Listen-Durchschnitt | `stock_agent.py` (Split-Daten), `paper_bot.py` | Split, Absturz, Feiertag, Monatswechsel getestet |
| 5 | App, Hilfe, README | `app.py`, `README.md` | Alle Seiten öffnen mit altem und neuem Zustand |
| 6 | Gesamtprobe | – | Alle Tests grün, Lauf mit echten Daten an einer Kopie, Zweitprüfung, Commit |

**Reihenfolge:** Die Kosten zuerst, weil alle Depots sie nutzen. Die App zuletzt, weil sie den fertigen Zustand anzeigt.

**Technik:**
- Neue Depots stehen wie die alten in `state["portfolios"]`, mit den Regeln `buffer` und `etf`. Die alten Regeln im Code bleiben unverändert.
- Gemeinsamer Vergleich in `state["compare"]` (Starttag und ETF mit Spanne), Korb in `state["basket"]`. Im Verlauf kommen die Werte `etf_new` und `basket` dazu, der alte Wert `etf` bleibt.
- Für Splits im Korb speichert der Nachtlauf nur bei Aktien mit einem Split in den letzten 30 Handelstagen die Kurse dieser Tage mit. Die Umrechnung nutzt dieselbe Funktion wie die Depots.
- Wechselkurse werden für alle Währungen der Liste in einem Abruf geholt.

**Rückweg:** Nur den Code zurückzunehmen reicht nicht: Der alte Code würde die neuen Depots nach der Punkte-Regel handeln und ohne Kosten rechnen. Bei einer Rücknahme müssen in `bot_depot/state.json` auch die sieben neuen Depots entfernt und `fee` = 1 sowie `stop_slippage` = 0,005 zurückgesetzt werden. Die alten Depots behalten ihre Buchungen. Das geschieht nur mit Ja des PO.

**Umschlag (SOLL)** gehört zu Paket 5. **Paket 6** prüft auch das neue Split-Feld vom echten Kursabruf bis zum Korb.

**Zweitprüfung des Plans (Antigravity, 28.12.2026):** FREIGABE. Reihenfolge und Aufteilung „sehr schlüssig“, keine Streichung verlangt. Hinweise zu Rückweg, Umschlag und Paket 6 sind eingearbeitet.
