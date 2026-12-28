# Sprint 14: Spieldepots mit Kursspanne, drei Puffer-Depots, vier ETF-Depots und fairer Maßstab

**Status:** veröffentlicht am 28.12.2026 (Commit `a7a70e6` auf `main`). Offen: Kontrolle des ersten Nachtlaufs, Bilanz am 31.03.2027, Retro.

## 0. Verbindliche Entscheidungen

### 0.1 Ziel und Messung
- **Ziel:** Bis mindestens 31.03.2027 vorwärts messen, ob längeres Halten („Puffer“) und der Baustein Qualität besser abschneiden als die heutigen Depots, der MSCI-World-ETF und der Durchschnitt unserer Aktienliste. Dazu vier Depots, die nur den MSCI-World-ETF handeln: Bringt Ein- und Aussteigen mehr als Halten, oder wenigstens kleinere Rückgänge?
- **Zwischen-Check:** 31.03.2027. Drei Monate beweisen noch keinen Vorsprung. Der PO entscheidet dann je Depot: weiterlaufen, ändern oder beenden.
- **Bis dahin eingefroren:** Regeln und Gewichte. Fehler werden jederzeit repariert und mit Datum festgehalten.
- **Ausgangslage (Stand 25.12.2026):** Alle fünf Depots liegen hinter dem ETF.

| Depot | seit | Rendite | ETF im selben Zeitraum |
|---|---|---|---|
| Punkte-Score ab 60 | 06.11. | +1,7 % | +3,7 % |
| Rang-Score beste 2 % | 06.11. | −1,8 % | +3,7 % |
| Rang-Score mit Kaufpause / mit Score-Ausstieg (bisher identisch) | 11.11. | −2,3 % | +2,0 % |
| Punkte-Score monatlich neu | 25.11. | +3,5 % | +5,4 % |

### 0.2 MUSS
1. **Kosten = Kursspanne statt Gebühr, für alle Depots.**
   - Ordergebühr 0 €. Der Stop-Abschlag von 0,5 % entfällt, die Spanne ersetzt ihn.
   - Spanne `s`: 0,2 % für Kürzel ohne Endung (USA) und für die Endungen in `stock_agent.EUROPE_SUFFIXES`, sonst 0,6 % (Japan, Indien, Kanada, Australien, Unbekanntes). Das sind Annahmen, keine gemessenen Werte.
   - Kauf zum Kurs × (1 + s/2), Verkauf zum Kurs × (1 − s/2). Bei einem Stop-Verkauf ist der Kurs der Stop-Kurs, bei einer Kurslücke die Eröffnung. Die Bewertung gehaltener Aktien bleibt beim Schlusskurs.
   - Londoner Stempelsteuer 0,5 % beim Kauf bleibt, berechnet auf den Kaufkurs einschließlich Spanne. Spanne und Steuer sind Teil des Betrags je Platz, das Konto geht nie ins Minus.
   - Eine einzige Rendite je Depot, die Spanne ist enthalten. Keine zweite Zahl.
   - Gilt für alle Käufe und Verkäufe ab der Umstellung, auch beim Verkauf älterer Positionen. In `bot_depot/state.json` ändert der erste Lauf nur die Einstellungen (`config`): `fee` auf 0, `stop_slippage` auf 0, neue Werte für die Spanne, Datum der Umstellung. Die bisherigen Buchungen, Positionen und Verlaufswerte der fünf alten Depots werden nicht nachträglich umgerechnet.
2. **Drei neue Depots mit Puffer.** Gemeinsame Regel:
   - Start am selben Tag mit je 100.000 €, 20 Plätze, gleich große Beträge. Freies Geld verteilt sich gleichmäßig auf die freien Plätze.
   - Rangliste je Tag aus frischen Aktien mit gültigem Wert, ohne Indizes und Übernahmeziele (`price_pinned`).
   - Kauf: die besten der Rangliste, höchstens 5 je Branche, zur nächsten Eröffnung. Gekauft wird nur aus den besten 50, sonst würde am nächsten Tag wieder verkauft. Reichen sie wegen der Branchengrenze nicht, bleibt Geld frei.
   - Verkauf: sobald eine Aktie nicht mehr unter den besten 50 ist, zur nächsten Eröffnung. Kein Stop-Loss, keine Sperre für Rückkäufe, keine Pause vor Quartalszahlen.
   - Ersatz wird im Lauf nach dem Verkauf bestellt und zur darauffolgenden Eröffnung gekauft.
   - „Frisch“ heißt wie bisher: am selben Tag gemessene Kursdaten (`snapshot_store.fresh_items`). Hat eine gehaltene Aktie keine frischen Daten oder keinen Wert für die Rangliste, bleibt sie im Depot.
   - 90-%-Regel wie bisher (`data_coverage`): Mindestens 90 % der Einträge des Tages müssen frisch sein. Bei Qualität und „Beide Scores“ müssen zusätzlich 90 % der frischen Einträge einen Rang-Score haben. Sonst gibt es an dem Tag keine neuen Orders und keine neuen Verkäufe nach Rang. Schon erteilte Orders werden ausgeführt.
   - Aktien ohne Branche zählen gemeinsam als Branche „Unbekannt“. Die Grenze gilt nur beim Kauf.
   - Tokio: Kostet das 100er-Paket zum letzten Kurs mehr als der Betrag je Platz, wird die Aktie schon bei der Bestellung übersprungen und die nächste rückt nach. Zeigt sich das erst zur Eröffnung, verfällt die Order, und die Aktie wird 28 Tage nicht erneut bestellt.
   - Fehlt der Eröffnungskurs (z. B. Feiertag), bleibt die Order wie bisher höchstens 7 Tage offen. Danach rückt die nächste Aktie nach, die alte wird 28 Tage nicht erneut bestellt.
   - Splits und Übernahmen wie bei den bestehenden Depots: Wird eine gehaltene Aktie zum Übernahmeziel, wird sie zur nächsten Eröffnung verkauft.

| Depot | Rangliste nach |
|---|---|
| Punkte-Score mit Puffer | Punkte-Score, ohne Mindestpunktzahl |
| Qualität mit Puffer | Baustein Qualität des Rang-Scores |
| Beide Scores mit Puffer | Mittel aus dem Prozentrang im Punkte-Score und im Rang-Score. Grundmenge: Aktien mit beiden Werten, vor dem Zusammenfassen doppelter Firmen. Gleiche Werte bekommen den mittleren Rang |

   Bei Gleichstand entscheidet der Rang-Score, danach das Kürzel.
3. **Jede Firma nur einmal in den neuen Depots.** Feste Liste der doppelt geführten Firmen: GOOGL/GOOG, ARGX/ARGX.BR, ASML/ASML.AS, CCEP/CCEP.L, FOX/FOXA, NWSA/NWS, PLTR/PTX.F, SNY/SAN.PA, SHOP/SHOP.TO, TRI/TRI.TO. In der Rangliste zählt nur die jeweils besser platzierte Notierung; ist eine davon schon im Depot oder bestellt, zählt diese, und die andere ist gesperrt, auch wenn die gehaltene heute keine frischen Daten hat. Kein Namensvergleich: MRK und MRK.DE sowie 9984.T und 9434.T sind verschiedene Firmen.
4. **Zweiter Maßstab „Durchschnitt der Aktienliste“.**
   - Gleichgewichteter Korb aus allen frischen Aktien der Liste, ohne Indizes, in Euro, ohne Kosten. Start mit 100.000 € am Starttag der neuen Depots.
   - Am ersten Tag jedes Monats mit mindestens 90 % frischen Daten wird er neu gleich verteilt, Neuaufnahmen kommen dann dazu. Aktien ohne frischen Kurs bleiben dabei zum letzten bekannten Kurs im Korb, solange sie auf der Liste stehen. Dazwischen wird nicht umgeschichtet.
   - Ohne frischen Kurs (Feiertag, Datenlücke, Börsenabgang) gilt der letzte bekannte Kurs.
   - Splits werden über die Split-Daten von Yahoo umgerechnet, die beim nächtlichen Kursabruf je Aktie schon mitkommen. Kein Filter nach Größe des Kurssprungs, damit echte Abstürze enthalten bleiben. Kein zusätzlicher Yahoo-Abruf je Aktie.
5. **Vier ETF-Depots.** Sie handeln nur den ETF `EUNL.DE`, immer mit dem ganzen Geld: entweder voll investiert oder ganz in bar.
   - Start am selben Tag wie die Puffer-Depots mit je 100.000 €. Bruchstücke erlaubt, Bargeld ohne Zinsen, Spanne 0,2 %.
   - Geprüft wird im Nachtlauf mit Schlusskursen, gehandelt zur nächsten Eröffnung mit einem Datum nach dem Tag der Order. Nur ein neuer Handelstag des ETF löst ein Signal aus. An einem Xetra-Feiertag passiert nichts, außer am Starttag: Die Startorder entsteht immer, bei den Linien mit dem letzten bekannten Kurs.
   - Reihenfolge je Lauf: Splits umrechnen, offene Order ausführen, Hoch und Tief mit allen neuen Schlusskursen fortschreiben (auch nach einem ausgefallenen Lauf), dann mit dem neuesten Schlusskurs ein Signal prüfen. Schon der Schlusskurs des Ausführungstags darf ein neues Signal geben. Eine offene Order wird zur ersten Eröffnung nach dem Ordertag gebucht, auch wenn der Lauf dieses Tages ausfiel; ab diesem Tag zählen Hoch und Tief. Neue Signale handeln nie rückwirkend.
   - Eine Order bleibt offen, bis es eine Eröffnung gibt (keine 7-Tage-Frist). Solange entsteht keine neue. Die 90-%-Regel der Aktienliste gilt hier nicht.
   - Splits: Stückzahl, Kaufkurs, Hoch und Tief werden umgerechnet, auch wenn das Depot in bar ist. Die Linien rechnen mit splitbereinigten Kursen.

| Depot | Order am Starttag | Verkauf, wenn | Rückkauf, wenn |
|---|---|---|---|
| ETF mit Absturzbremse | Kauf | Schlusskurs mindestens 10 % unter dem höchsten Schlusskurs seit dem Kauf (Kauftag zählt mit) | Schlusskurs mindestens 10 % über dem tiefsten Schlusskurs seit dem Verkauf (Verkaufstag zählt mit) |
| ETF mit Gewinnmitnahme | Kauf | Schlusskurs mindestens 5 % über dem Kaufkurs (Eröffnung ohne Spanne) | Schlusskurs mindestens 3 % unter dem höchsten Schlusskurs seit dem Verkauf (Verkaufstag zählt mit) |
| ETF mit 10-Monats-Linie | Kauf, wenn der letzte abgeschlossene Monat über der Linie schloss | Monatsschluss unter dem Mittel der letzten 10 Monatsschlüsse (einschließlich des neuen) | Monatsschluss darüber |
| ETF mit 200-Tage-Linie | Kauf, wenn der letzte Schlusskurs über der Linie liegt | Schlusskurs unter dem Mittel der letzten 200 Schlusskurse (einschließlich des neuen) | Schlusskurs darüber |

   - Genau auf der Linie: keine Änderung. Ein Monat gilt als abgeschlossen, sobald ein Kurs des nächsten Monats vorliegt. Jeder Monat wird nur einmal ausgewertet, der am Starttag geprüfte gilt als ausgewertet.
   - Reicht die Kursgeschichte für eine Linie nicht, gibt es kein Signal. Der Abruf umfasst mindestens 400 Kalendertage.
   - Steigt der Kurs nach einer Gewinnmitnahme ohne Rücksetzer weiter, bleibt das Depot in bar. Das ist gewollt und wird in der App erklärt.
6. **Bestehende Depots laufen mit ihren Regeln weiter.** Solange Kaufpause bzw. Score-Ausstieg noch nie gegriffen hat, steht dort „Sonderregel noch nicht aktiv“.
7. **App, Hilfe und README** zeigen zwölf Depots, gruppiert in „Aktien“ und „Nur ETF“, ihre Regeln, die Spanne und beide Maßstäbe.
   - Wie bisher: jedes Depot ab seinem eigenen Start gegen den ETF. Für die sieben neuen Depots gilt dabei der ETF des gemeinsamen Vergleichs, damit es nur eine ETF-Rendite je Zeitraum gibt.
   - Neu: alle zwölf Depots, ETF und Listen-Durchschnitt ab dem gemeinsamen Starttag der neuen Depots. Dieser Vergleich zählt für den Zwischen-Check. Der ETF wird darin zur selben Eröffnung und mit derselben Spanne gekauft wie in den ETF-Depots.
   - Neu: größter Rückgang je Depot und für beide Maßstäbe seit dem gemeinsamen Start. Gemeint ist der größte Abstand vom bisherigen Höchstwert zu einem späteren Tageswert, nur mit Werten ab dem gemeinsamen Start. Bei den ETF-Depots steht zusätzlich „investiert“ oder „in bar“, bei offener Order mit „Kauf bestellt“ oder „Verkauf bestellt“.
   - Das Datum der Kostenumstellung steht bei den Regeln.

### 0.3 SOLL / KANN
- SOLL: Umschlag je Depot seit dem gemeinsamen Start: Summe der Verkäufe in Euro geteilt durch den mittleren Depotwert.
- KANN: Vergleich mit Zufallsdepots in der Forschung.

### 0.4 Bewusst nicht in diesem Sprint (mit Risiko)
| Thema | Warum nicht | Risiko |
|---|---|---|
| Momentum-Depot | In der Nachrechnung am besten (+7,6 Punkte), aber etwa zur Hälfte aus Technologie und 2005–2026 im S&P 500 ohne Vorsprung | Wir verpassen einen anhaltenden Trend |
| Depot nur nach Gewinnschätzungen | Vorsprung fast nur in der ersten Hälfte des Zeitraums | wie oben |
| Neue Score-Gewichte | Sieben Wochen, eine Marktphase: Gefahr der Überanpassung | Schwächen des Rang-Scores bleiben bis zum Zwischen-Check |
| Zinsen auf Bargeld | Nur Kursgewinne werden gemessen | ETF-Depots stehen in Zeiten ohne ETF etwas zu schlecht da |
| Steuern auf Gewinne | Nicht Teil der Depotregeln | Häufiges Umschichten sieht besser aus als nach Steuern |
| Doppelte Firmen in alten Depots bereinigen | Alte Regeln bleiben unverändert; ein Rang-Depot hält ASML zweimal | Etwas mehr Klumpenrisiko dort |

### 0.5 Abnahme
Geprüft am 28.12.2026 mit Tests und an Kopien echter Daten, Belege in Abschnitt 4. Der erste echte Nachtlauf steht noch aus.

- [x] Kauf und Verkauf zum selben Kurs kosten in New York und Frankfurt 0,2 %, in Tokio und Toronto 0,6 %, in London 0,2 % plus 0,5 % Stempelsteuer (Toleranz 0,01 Prozentpunkte). Sonst fällt nichts an, auch nicht beim Stop.
- [x] Erster Lauf mit einer Kopie des echten Zustands: Bisherige Buchungen, Kaufkurse und Verlaufswerte der alten Depots unverändert, der normale Tageslauf kommt nur hinzu. Ein zweiter Lauf am selben Tag ändert nichts mehr.
- [x] Die drei neuen Depots bestellen am ersten Tag je 20 Aktien, höchstens 5 je Branche, keine Firma doppelt, keine Indizes, keine Übernahmeziele.
- [x] Zu teures Tokio-Paket: Die nächste Aktie rückt nach, keine Bestellung in Endlosschleife. Fehlender Kurs: Order verfällt nach 7 Tagen.
- [x] Platz 50 wird gehalten, Platz 51 zur nächsten Eröffnung verkauft und im folgenden Lauf ersetzt.
- [x] Bei 89 % frischen Daten keine neuen Orders und keine Verkäufe nach Rang, bei 90 % schon. Dasselbe gilt bei Qualität und „Beide Scores“ für die Abdeckung mit Rang-Scores. Eine einzelne Aktie ohne frische Daten wird gehalten.
- [x] Ist ASML.AS im Depot, wird ASML nicht gekauft. MRK und MRK.DE dürfen beide gehalten werden.
- [x] Der Listen-Durchschnitt bleibt bei einem Split gleich, enthält einen echten Kurssturz und springt an einem US-Feiertag nicht.
- [x] ETF-Depots: Absturzbremse und Gewinnmitnahme lösen genau an ihrer Grenze aus und knapp davor nicht. Die beiden Linien lösen genau auf der Linie nicht aus, knapp daneben schon. Gehandelt wird erst zur nächsten Eröffnung, danach ist das Depot ganz investiert oder ganz in bar. Ein doppelter Lauf handelt nicht doppelt, ein ausgefallener nicht rückwirkend, seine Schlusskurse zählen aber für Hoch und Tief. Ein Split löst kein Signal aus, weder investiert noch in bar.
- [x] 10-Monats-Linie: Auswertung erst mit dem ersten Kurs des neuen Monats und nur einmal je Monat. Zu kurze Kursgeschichte: kein Signal. Eine ETF-Order bleibt auch nach mehr als 7 Tagen offen und verhindert eine zweite.
- [x] Ein ETF-Depot, das am ersten Tag kauft und noch kein Signal hatte, hat genau dieselbe Rendite wie der ETF im gemeinsamen Vergleich.
- [x] App: zwölf Depots in zwei Gruppen mit größtem Rückgang, Zustand der ETF-Depots, Datum der Kostenumstellung und Hinweis zum Bargeld nach Gewinnmitnahme, dazu Regeln, Spanne und beiden Maßstäben, Vergleich ab gemeinsamem Start, „Sonderregel noch nicht aktiv“ bei Kaufpause und Score-Ausstieg, solange zutreffend. Hilfe und README nennen dieselben Regeln. Alle Seiten öffnen mit altem und neuem Zustand.
- [x] Alle Prüfungen und die Störfall-Liste aus der `AGENTS.md` erfüllt, Zweitprüfung erfolgt (abweichend nach Themen statt je Paket, siehe Abschnitt 4).

## 1. Refinement-Entscheidungen (PO, 28.12.2026)
1. Kosten → Ordergebühr 0 €, Kursspanne direkt einrechnen, keine zweite Zahl.
2. Höhe der Spanne → nach Region: USA und Europa 0,2 %, Japan, Indien und übrige 0,6 %.
3. Londoner Stempelsteuer → weiter einrechnen.
4. Neue Depots → Punkte-Score und Qualität mit Puffer, dazu die Kombination beider Scores als zusätzliches Depot.
5. Branchen → höchstens 5 von 20 Aktien.
6. Laufzeit → mindestens bis Ende März 2027.
7. Zweiter Maßstab und Kennzeichnung des doppelten Paars → wie vorgeschlagen.
8. ETF-Depots → alle vier vorgeschlagenen Regeln als eigene Depots.

**Von der KI ergänzt** (dem PO am 28.12.2026 vorgelegt, danach Auftrag zur Umsetzung ohne Einwand):
- Der Stop-Abschlag von 0,5 % entfällt auch bei den alten Depots, weil die Spanne eingerechnet wird. Stop-Verkäufe sehen dadurch etwas günstiger aus.
- Keine Mindestpunktzahl beim Punkte-Depot mit Puffer.
- Jede Firma nur einmal in den neuen Depots.
- Ersatzkauf einen Handelstag nach dem Verkauf.
- Kanada und Australien zählen zu „übrige“ (0,6 %).

## 2. Grundlage: Nachrechnung vom 28.12.2026
Ohne Kosten, 20 überlappende Starttage vom 06.11. bis 04.12.2026, Ende 24.12.2026. Abstand zum ETF in Prozentpunkten, in Klammern schlechtester und bester Start.

| Rangliste | täglich neu | mit Puffer (halten bis Platz 50) |
|---|---|---|
| Punkte-Score | −0,1 (−1,8 / 2,0) | +1,7 (0,0 / 4,2) |
| Rang-Score | +0,4 (−2,4 / 4,3) | +0,7 (−2,5 / 4,7) |
| Beide Scores | −0,4 (−2,7 / 1,9) | +1,6 (−0,3 / 4,7) |
| Qualität | +2,9 (−0,1 / 5,6) | +3,7 (0,3 / 8,5) |

- **Grenzen:** Rückschau auf sieben Wochen und eine Marktphase, viele getestete Varianten. Die Rechnung tauschte am selben Tag und ließ doppelte Firmen zu. Sie begründet einen Versuch, keinen Vorsprung.
- **Zufallsdepots** mit 20 Aktien der Liste ab 06.11.: Median +4,6 %, 5–95 %: +0,8 bis +8,9 %. Das Rang-Depot liegt darunter, auch weil es schrittweise kaufte und Stops auslöste.

**ETF-Regeln:** Spanne 0,2 % je Kauf und Verkauf zusammen, Bargeld ohne Zinsen, ohne Steuern. Links `EUNL.DE` in Euro von 08/2010 bis 12/2026 mit Handel zur nächsten Eröffnung wie im Bot, rechts der Kursindex in Dollar von 1973 bis 2026 mit pauschal 2 % Dividende im Jahr und Handel zum nächsten Schlusskurs.

| Regel | Euro: Rendite pro Jahr | größter Rückgang | Orders pro Jahr | Dollar: Rendite pro Jahr | größter Rückgang |
|---|---|---|---|---|---|
| Halten | 12,4 % | −34 % | 0 | 9,0 % | −58 % |
| Absturzbremse | 11,5 % | −23 % | 1,1 | 8,5 % | −43 % |
| Gewinnmitnahme | 10,3 % | −31 % | 3,8 | 7,4 % | −58 % |
| 10-Monats-Linie | 8,4 % | −20 % | 1,5 | 7,6 % | −32 % |
| 200-Tage-Linie | 6,6 % | −23 % | 7,7 | 6,5 % | −25 % |

- **Einordnung:** Keine von 14 getesteten Regeln schlug das Halten über den ganzen Zeitraum bei der Rendite. Die Absturzbremse ist die beste aus vielen Versuchen; mit 5 % statt 10 % brachte sie nur rund 6 %. Bis zum Zwischen-Check sind bei den meisten Regeln kaum Signale zu erwarten.
- **Antigravity zu den ETF-Depots:** Absturzbremse, wenn es um kleinere Rückgänge geht, sonst kein Depot. Der PO hat alle vier beschlossen.

**Meinung der zweiten KI (Antigravity):** dieselben Puffer-Depots für Punkte-Score und Qualität, dazu die Kombination; kein Momentum; bestehende Depots behalten; Listen-Durchschnitt als Maßstab; mindestens 12 Monate messen. **Uneinig:** Claude hätte die Kombination weggelassen, der PO hat sie beschlossen. Beide KIs empfahlen 12 Monate, der PO hat mindestens Ende März festgelegt.

**Zweitprüfung der Spec (Antigravity):** Runde 1 ABLEHNUNG mit 8 Befunden (Maßstab, Kostenformel, Nachrücken, Ranglisten-Details, gemeinsamer Vergleichszeitraum, Umstellung des Zustands, Abnahme), alle eingearbeitet. Runde 2 FREIGABE mit 4 kleinen Präzisierungen, ebenfalls eingearbeitet. Runde 3 zu den ETF-Depots: ABLEHNUNG mit 8 Befunden (Startorder, Grenzfälle, Feiertage, Monatsschluss, Reihenfolge und Splits, ETF-Maßstab, Abnahme), alle eingearbeitet. Runde 4 (mit Umsetzungsplan): FREIGABE mit 4 Präzisierungen (offene Order nach ausgefallenem Lauf, Starttag am Feiertag, Rückweg, Umschlag), eingearbeitet.

## 3. Umsetzung (28.12.2026)
Alle MUSS-Punkte und der Umschlag (SOLL) sind umgesetzt. Der Zufallsvergleich (KANN) nicht. Einzelheiten und Prüfungen: `docs/team/SPRINT_14_Depots.md`.

**Abweichungen und Ergänzungen:**
- Ein Preis von 0 gilt bei allen Depots als fehlender Kurs, auch bei den alten. Vorher hätte eine Eröffnung von 0 einen Verkauf zu 0 ausgelöst.
- Startet ein Linien-Depot in bar, zählt das als aktive Regel.
- Die Startseite nennt das beste Depot nach Rendite seit dem gemeinsamen Start statt nach Depotwert, sonst wären ältere Depots im Vorteil.

**Nachgespielt mit den echten Tagesdaten vom 06.11. bis 25.12.2026** (alle Depots neu gestartet, mit Spanne; Rückschau, kein Beleg für die Zukunft):

| Depot | Rendite | Umschlag |
|---|---|---|
| ETF gehalten | +3,6 % | – |
| Durchschnitt der Aktienliste | +3,6 % | – |
| Punkte-Score mit Puffer | +1,4 % | 362 % |
| Qualität mit Puffer | +7,5 % | 53 % |
| Beide Scores mit Puffer | +5,4 % | 110 % |
| ETF: Absturzbremse, Gewinnmitnahme, 10-Monats-Linie | je +3,6 % (kein Ausstieg) | 0 % |
| ETF: 200-Tage-Linie | +2,0 % (ein Fehlsignal) | 99 % |

- **Auffällig:** Beim Punkte-Score hilft der Puffer kaum gegen das Tauschen. Platz 20 und Platz 50 trennen nur etwa 5 Punkte. Die Regel bleibt trotzdem bis zum Zwischen-Check, wie beschlossen.
- Im Listen-Durchschnitt dieser Rückschau fehlt die Split-Umrechnung, weil alte Tagesdaten sie noch nicht enthalten. Der Fehler ist klein (eine von rund 1.350 Aktien).

## 4. Review und Abschluss

**Ablauf am 28.12.2026:**
1. Refinement mit dem PO, dabei auf seinen Wunsch vier ETF-Depots ergänzt.
2. Der PO beauftragte Planning, Umsetzung, Tests und Commit in einem Zug. Die Halt-Punkte nach Spec und Plan entfielen dadurch. Eine eigene Review-Sitzung mit dem PO gab es nicht, er bekam die Ergebnisse im Chat.
3. Nach dem Bericht gab der PO das Hochladen frei. Push auf `main`, danach geprüft: lokaler und entfernter Stand gleich.

**Belege zur Abnahme:**

| Kriterium | Beleg |
|---|---|
| Kosten je Börse | Test für acht Aktien aus USA, Europa, London, Tokio, Toronto, Indien und Australien |
| Alter Zustand bleibt erhalten, zweiter Lauf ändert nichts | Test mit dem echten `state.json`, dazu ein Lauf an einer Kopie mit echten Kursen |
| Puffer-Depots: 20 Aktien, Branchengrenze, doppelte Firmen, Platz 50/51, 90 %, Tokio, 7 Tage | je eigener Test; Grenzen für Aktienzahl und doppelte Firmen zusätzlich an jedem nachgespielten Tag |
| ETF-Depots: Grenzwerte, Feiertag, ausgefallener und doppelter Lauf, Monatswechsel, lange offene Order, Splits | je eigener Test |
| ETF-Depot ohne Signal gleicht dem ETF | Test, dazu gleiche Werte in der Nachrechnung |
| Listen-Durchschnitt: Split, Absturz, Tag ohne Kurs, Monatswechsel | je eigener Test, Split zusätzlich am echten Fall SNDK (1:8) |
| App mit altem und neuem Zustand | alle fünf Seiten und jedes Depot automatisch geöffnet, ohne Fehler |
| App: Inhalte | Tests für gemeinsamen Vergleich, größten Rückgang, Umschlag, Gruppen, Zustand der ETF-Depots, Regeln, Spanne, Datum der Umstellung und „Sonderregel noch nicht aktiv“. Hilfe und README nur beim Schreiben mit den Regeln abgeglichen |
| Störfall: Yahoo ohne Daten, Kurs 0, fehlender Wechselkurs | Tests für 90-%-Regel, Nullkurs und fehlenden Wechselkurs |
| Störfall: Nachtlauf doppelt oder ausgefallen | Tests für beide Fälle |
| Störfall: alter Zustand, alte Snapshots | Umstellung an der Kopie, alle Snapshots seit 06.11. nachgespielt |
| Störfall: Split, Übernahme, Feiertag | je eigener Test |
| Störfall: Quelle antwortet nicht | keine neue Datenquelle, bestehende Tests unverändert bestanden |
| Alle Tests | 546 bestanden, 23 Live-Tests übersprungen (laufen nur mit `--live`) |
| Zweitprüfung | Antigravity: Spec und Plan FREIGABE, Code nach drei Ablehnungen FREIGABE. Statt je Paket wurde der Code nach Themen geteilt geprüft, der Umbau der App in einer Runde |

**Nicht geprüft:** die Online-Seite nach dem Hochladen und das Aussehen der App im Browser. Der erste Nachtlauf mit dem neuen Code war beim Schreiben noch nicht gelaufen.

**Offene Punkte:**
- [ ] Ersten Nachtlauf kontrollieren: sieben neue Depots angelegt, je 20 Kauforders in den Puffer-Depots, Orders der ETF-Depots, `config` umgestellt, alte Buchungen gleich.
- [ ] Umschlag des Punkte-Depots mit Puffer beobachten.
- [ ] Bilanz am 31.03.2027, der PO entscheidet je Depot.
- [ ] Retro auf Kommando des PO.

## 5. Retro
Eigene Datei `SPRINT_14_RETRO.md`.
