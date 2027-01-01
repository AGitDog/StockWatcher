# Sprint 15: Übersichtliche Trades-Seite

**Status:** abgeschlossen am 01.01.2027 (Auftrag des PO am 31.12.2026: „setze es mal so um“, Freigabe zur Veröffentlichung am 01.01.2027)

## 1. Ziel
Der PO sieht auf einen Blick, wie die Depots stehen. Details öffnet er bei Bedarf. Gewählt wurde Entwurf A „Rangliste“.

**Messgröße:** Eine Liste statt fünf Tabellen. Jede Frage „warum wurde das gekauft oder verkauft?“ ist mit zwei Klicks beantwortet.

## 2. Umfang
- **MUSS:** Eine Liste mit allen Depots, sortiert nach Abstand zum ETF seit dem eigenen Start. Laufzeit steht beim Namen. Keine zwei Zeiträume nebeneinander.
- **MUSS:** Jedes Depot hat eine eigene Zeile. Auch „ETF kaufen und halten“ ist ein Depot, als Maßstab markiert, Abstand immer 0.
- **MUSS:** Klick auf ein Depot zeigt Wert, Zustand, Bestand, die letzten 3 Aktionen und die Regel. Die vollständige Liste aller Aktionen mit Begründung ist dort aufklappbar, mit Filter.
- **MUSS:** Darunter eingeklappt: Verlauf, Kennzahlen, Vergleichsfragen, Regeln und Kosten.
- **SOLL:** Der Bot speichert bei neuen Buchungen den Platz in der Rangliste, bei einem Stop auch Stop-Kurs und Höchststand. Die Handelsregeln ändern sich nicht.
- **SOLL:** Die Seite nennt das Datum des ETF-Kurses, wenn er älter ist als die Aktienkurse.

## 3. Ehrlichkeitsregeln für „das beste Depot“
1. „Bestes Depot“ heißt erst eines, das mindestens 12 Monate läuft. Jüngere stehen in der Liste, gelten aber als zu jung. Das gilt auch für die Startseite.
2. Schlechte Depots werden nicht gelöscht.
3. Ein Sieger muss sich danach in einem neuen Zeitraum noch einmal beweisen. Bei vielen Depots liegt immer eines durch Glück vorn.

## 4. Meinungen
- **Claude:** Jedes Depot einzeln, ETF-Kauf als Depot mit Markierung.
- **Antigravity:** Jedes Depot einzeln. ETF lieber nur als Linie, weil er nur ein Startdatum hat.
- **Beschluss PO:** ETF-Kauf ist ein Depot. Geminis Einwand ist gelöst, weil jedes Depot ab seinem eigenen Start mit dem ETF verglichen wird.

## 5. Bewusst weggelassen
- Suche und Filter in der Depotliste. Nötig erst, wenn es deutlich mehr Depots gibt.
- Ausführlichere Gründe für alte Buchungen. Platz und Stop-Kurs wurden damals nicht gespeichert und werden nicht nachträglich geschätzt.
- Der „Durchschnitt der Aktienliste“ ist kein Depot, sondern eine zweite Vergleichszahl. Er steht bei den Kennzahlen.
- Warum der ETF-Kurs im Nachtlauf einen Tag nachhängt, wird getrennt untersucht.

## 6. Abnahme
- Seite öffnet mit altem und neuem Zustand, auf Handy und PC, in hellem und dunklem Design.
- Zahlen der Liste stimmen mit einer unabhängigen Rechnung aus `state.json` überein.
- Die Aktionsliste enthält jede gespeicherte Buchung.
- Alle Tests ohne Fehler, Zweitprüfung mit FREIGABE.

**Ergebnis:** alle Punkte umgesetzt, Nachweise in `docs/team/SPRINT_15_Trades-Seite.md`. Offen: Ursache für den ETF-Kurs, der einen Tag nachhängt.
