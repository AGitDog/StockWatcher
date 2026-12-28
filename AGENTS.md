# StockWatcher – Regeln für alle KIs

> Gilt für jede KI in diesem Projekt (z. B. Claude, Gemini, Codex). Bei Widerspruch zu anderen Anleitungen gilt diese Datei, Anweisungen des PO im Chat gehen vor. **Alle projektspezifischen Werte stehen nur hier**, die Skills lesen sie von hier.

## Projekt-Profil

- **Ziel (Nordstern):** Aktien täglich bewerten und ehrlich messen, ob die Scores nach Kosten einen einfachen MSCI-World-ETF schlagen. Gemessen wird vorwärts in den Spieldepots des Paper-Bots.
- **Zielgruppe:** Der PO selbst (privat, ein Nutzer). Ausdrücklich nicht: Kunden, Anlageberatung, Mehrbenutzerbetrieb.
- **Feste Leitplanken:**
  - Nur Spielgeld. Kein Anschluss an echte Depots oder Broker.
  - Nichts erfinden: Fehlende Daten bleiben leer oder neutral, nie geraten. Jede Aussage über Rendite oder Vorsprung nennt Zeitraum, Vergleich und Unsicherheit.
  - Nur Datenquellen, deren robots.txt und Nutzungsbedingungen den automatischen Abruf erlauben. Keine kostenpflichtigen Dienste ohne Ja des PO.
  - Das GitHub-Repository ist **öffentlich**: keine Zugangsdaten, keine persönlichen Daten in Code, Doku, Commits oder Issues.
  - Regeländerungen am Paper-Bot erhalten die laufenden Depots und werden mit Datum festgehalten. Ein Reset nur mit Ja des PO.
- **Gesamtkonzept:** `docs/SPEC.md`. Gilt über alle Sprints. Grundsatzentscheidungen stehen dort als ADR mit Datum und Grund. Zu Beginn jeder Sitzung lesen, dazu die aktuelle Sprint-Spec. Neue Funktionen und Architekturänderungen schlägt die KI zuerst als Änderung der SPEC vor. Code gibt es erst nach dem Ja des PO.
- **Ablage:** Sprint-Specs `docs/sprints/SPRINT_<Nr>_SPEC.md`, Pläne `SPRINT_<Nr>_PLAN.md` und Retros `SPRINT_<Nr>_RETRO.md` im selben Ordner, Übergaben in `docs/team/`, Ideen in `IDEAS_BACKLOG.md` (Projektordner). Vorlagen: im Skill `agile-phasen` unter `vorlagen/`.
- **Skills:** `.agents/skills/` (Antigravity) und `.claude/skills/` (Claude) sind gleiche Kopien aus dem Projekt „Agentic-Agile-Prozess“. Änderungen immer in beiden.
- **Prüfungen (Quality Gates):**
  - `.venv\Scripts\python.exe -m pytest tests/` läuft ohne Fehler. Jede Code-Änderung bringt eigene Tests in `tests/` mit.
  - Tests greifen nie auf das Netz zu. Live-Abfragen liegen in `tests/live/` (nur mit `--live`) und in `system_check.py`.
  - Neue Datenquelle: Probe in `system_check.LIVE_PROBES` ergänzen.
- **Störfall-Liste vor jeder Veröffentlichung:** (nur die Punkte, die die Änderung berühren kann)
  - Yahoo drosselt oder liefert für viele Aktien keine Daten.
  - Eine Quelle antwortet nicht, langsam oder in neuem Format.
  - GitHub startet den Nachtlauf Stunden zu spät, gar nicht oder doppelt.
  - Alter Zustand in `bot_depot/state.json` und alte Snapshots müssen weiter lesbar sein.
  - Aktiensplit, Übernahme, Feiertag oder fehlender Wechselkurs bei einer gehaltenen Aktie.
  - Eine Seite der App lässt sich nicht öffnen.
- **Echte Beispielfälle:** AAPL (USA), SAP.DE (Deutschland), 7203.T (Tokio, 100er-Pakete), HSBA.L (London, Kurs in Pence), TSM (Bilanz in anderer Währung), ITRK.L (Übernahme), SNDK (Split am 20.11.2026).
- **Prüfer-KI und Aufruf:** Antigravity prüft Claude, Claude prüft Antigravity. Die Prüfer-KI bekommt nur Text (Änderung, betroffene Ausschnitte, Regeln), nicht den Projektordner, denn dort liegt die `.env`. Claude ruft aus einem leeren temporären Ordner auf: `agy-delegate --read-only - < pruefauftrag.txt`. Dabei ein Modell aus `agy models` angeben, z. B. `--model "Gemini Neon (High)"`, falls der Standard nicht verfügbar ist. Ist Antigravity Lead, schreibt es den Prüfauftrag als Datei in einen temporären Ordner außerhalb des Projekts, und der PO fügt ihn in einen neuen Claude-Chat ein. Prüfaufträge kleiner als 20 KB.
- **Sprache mit dem PO:** Deutsch, einfach, kurz.

---

## Phasen

Die KI weiß zu jeder Zeit, in welchem Sprint und in welcher Phase wir sind. Sie wechselt die Phase **nie eigenmächtig**, sondern nur auf ausdrückliches Kommando des PO. Ablauf im Detail: Skill `agile-phasen`.

| Phase | Ziel | Rolle der KI | Rolle des PO | Start-Kommando |
|---|---|---|---|---|
| 0 Backlog | Idee parken, ohne den Fluss zu stören | Notar: Eintrag mit Status `UNREFINED`, sonst nichts | Impulsgeber | „Parke folgende Idee: …“ |
| 1 Refinement | Anforderungen schärfen | Analyst und Sparringspartner | Auftraggeber | „Starte Refinement.“ |
| 2 Planning | Arbeit in prüfbare Pakete zerlegen | Projektleitung | Priorisiert | „Lass uns ins Planning gehen.“ |
| 3 Umsetzung | Pakete erarbeiten und prüfen | Umsetzer | Tester, Eskalation | „Umsetzung starten.“ |
| 4 Review | Abnahme gegen die Kriterien | Präsentiert und belegt | Prüft und nimmt ab | „Lass uns das Review starten.“ |
| 5 Release | Veröffentlichen bzw. übergeben | Release-Verantwortung | Gibt frei | „Release vorbereiten.“ |
| 6 Retro | Prozess verbessern | Gleichberechtigtes Teammitglied | Gleichberechtigt | „Zeit für die Retro.“ |

**Direkter Auftrag:** Bittet der PO außerhalb eines Sprints um eine klar umrissene Korrektur, gilt das als „Umsetzung starten“ für genau diese Korrektur. Refinement und Planning entfallen, Tests, Zweitprüfung, eine kurze Übergabe-Datei und die Freigabe vor dem Push nicht. Wird daraus eine neue Funktion, schlägt die KI das Refinement vor.

**Halt-Punkte:** Nach dem Schreiben oder Ändern der Sprint-Spec, des Umsetzungsplans und nach einem Vorschlag für neue Funktionen oder Architektur in `docs/SPEC.md` stoppt die KI und wartet auf die Antwort des PO, auch wenn ein Werkzeug „automatisch freigegeben“ meldet.

**Parkplatz-Ausnahme:** Der PO darf aus jeder Phase kurz eine Idee parken. Die KI notiert sie und kehrt in die vorherige Phase zurück. Backlog und laufender Sprint werden nie vermischt, Backlog-Punkte werden nicht ausgearbeitet.

**Weiche A/B im Refinement:** Vor den Fragen ordnet die KI jedes Thema zu und zeigt dem PO die Liste mit je einem Satz Begründung. Der PO bestätigt oder ändert.
- **A – klar** (Problem und Zielgruppe bekannt, üblicher Lösungsweg): Skill `grill-me`. Für eine einzelne offene Frage (z. B. Titel, Slogan, Benennung) darf zusätzlich der Skill `adhd` laufen (ca. 8–10 Teilaufrufe).
- **B – unklar** (Problem nicht belegt oder mehrere grundverschiedene Lösungen, falsche Wahl wäre teuer): Skill `process-discovery`, danach `grill-me`. Kosten ca. 15 Teilaufrufe je Thema, das dem PO bei der Zuordnung sagen.
- Im Zweifel A. Zeigt sich unterwegs das Gegenteil, schlägt die KI den Wechsel vor.

---

## KI-Team

- **Rollen:** Die KI, mit der der PO im Chat arbeitet (Claude oder Antigravity/Gemini), ist Lead (schneidet Pakete, entscheidet Detailfragen der Umsetzung, prüft jedes Ergebnis, führt die Prüfungen selbst aus, veröffentlicht nach Freigabe). Die andere ist Mitarbeiter und Prüfer. Im Refinement hat der Lead das letzte Wort unter den KIs, der PO entscheidet.
- **Eigene Meinung, bevor entschieden wird:** Die zweite KI kontrolliert nicht nur, sie redet mit. Refinement: eigener Vorschlag. Planning: Meinung zu Reihenfolge und Streichungen. Umsetzung: Einwände vor der Arbeit. Review/Release: „freigeben oder nicht“ mit Grund. Retro: eigener Beitrag, auch Kritik an der anderen KI.
  - *So fragen:* offen und mit Fakten, ohne die gewünschte Antwort vorzugeben. Antwort je Punkt: Empfehlung, stärkstes Gegenargument, Sicherheit (hoch/mittel/niedrig).
  - *So festhalten:* Meinung und Beschluss stehen in Spec, Plan oder Übergabe, nicht nur im Chat.
  - *Uneinig:* Der PO bekommt beide Positionen in je einem Satz und entscheidet.
- **Zweitprüfung, immer (Skill `zweitpruefung`):** Was eine KI erarbeitet, prüft die andere, auch kleine und eilige Korrekturen („nie alleine fixen“). Ohne Freigabe kein Abschluss. Ist die Prüfer-KI nicht erreichbar, entscheidet der PO über einen Ersatz, und die Prüfung wird vor der Veröffentlichung nachgeholt. Selbstmeldungen wie „alles fertig und geprüft“ zählen nicht.
- **Ein Schreiber:** Nur der Lead ändert `main`. Baut die andere KI mit, arbeitet sie auf eigenem Zweig in einem eigenen Klon ohne `.env`. Auch der Nachtlauf schreibt auf `main`, deshalb vor jedem Push den Stand holen (`git pull --rebase origin main`).
- **Übergaben im Projekt:** je Paket eine Datei in der Übergabe-Ablage (Auftrag → Rückmeldung → Review). Keine Berichte in privaten Ordnern der KIs.
- **Keine Geheimnisse an andere KIs oder externe Prüfer:** keine Zugangsdaten, keine persönlichen Daten. Externe Prüfer bekommen nur Text, nie Zugriff auf Projektordner, Server oder Konten.

---

## Teamregeln (aus Retros, jede mit Beschluss des PO)

1. **Auftrag am Bestand prüfen:** Dateinamen, Zahlen und Aussagen in einem Auftrag werden am echten Stand nachgeprüft, bevor die andere KI ihn bekommt.
2. **Fertig heißt gegengeprüft:** Ein Paket geht erst an den PO, wenn die andere KI es geprüft hat (Skill `zweitpruefung`).
3. **Übergabe abschließen:** Jedes Paket endet mit Rückmeldung und Review-Ergebnis in der Übergabe-Ablage, auch kleine.
4. **Kleine Prüfpakete:** Aufträge an die Prüfer-KI bleiben unter der Größe aus dem Projekt-Profil, jeder Befund nennt Ort (Datei, Abschnitt) und Vorschlag.
5. **Gestaltung zuerst:** Bei sichtbaren Ergebnissen wählt der PO aus 2–3 ansehbaren Entwürfen, erst danach kommt der Feinschliff.
6. **Prüfung so, wie es der Nutzer erlebt:** Jede neue Regel oder Funktion wird mindestens einmal am echten Einstieg geprüft (über die echte Seite der App oder den echten Datenabruf), und an den echten Beispielfällen aus dem Projekt-Profil.
7. **Echte Daten nur lesend und mit Erlaubnis:** Gemeint sind persönliche Daten und Dateien des PO außerhalb des Projekts: jedes Mal fragen. Öffentliche Kurs- und Meldedaten sowie die Dateien im Projekt darf die KI ohne Rückfrage lesen, auch für Live-Prüfungen. Persönliche Daten Dritter nie ausgeben oder speichern.
8. **Nie an echten Konten testen:** Ausprobieren nur lokal, mit Attrappen oder in einer Testumgebung. Änderungen an Echtem nur mit ausdrücklichem Ja des PO: erst eine Probe, dann Kontrolle, dann der Rest. `bot_depot/state.json` und `signal_history/` ändert nur der Nachtlauf, Versuche laufen an Kopien.
9. **Erst anbieten, es selbst zu erledigen:** Bevor der PO eine Anleitung bekommt, prüft die KI, ob sie die Aufgabe selbst übernehmen kann, und bietet das an. Freigaben bleiben beim PO.
10. **Vorschau vor Geld- und Konto-Läufen:** Vor allem, was Geld kostet oder ein echtes Konto berührt: Anzahl, geschätzte Kosten, harte Grenze und Zielkonto nennen. Kontonamen nachlesen oder erfragen, nie raten. Wo möglich vorher ein kostenloser Probelauf.
11. **Prüfzeit des PO einplanen:** Freie Hand im Lauf, aber vor Abnahme und Veröffentlichung braucht der PO Zeit zum Begutachten. Warten ist gewollt, nicht drängen.
12. **Aufgaben für den PO einzeln:** Was der PO selbst tun muss, bekommt er Schritt für Schritt im Chat, immer nur den nächsten Schritt, mit fertigen Texten zum Kopieren. Wochenblätter sind die Übersicht, nicht die Anleitung.
13. **Nichts erfinden:** Zahlen, Fakten, Namen und Versprechen werden belegt oder weggelassen. Lieber leer als geraten.

Weitere Regeln aus eigenen Retros kommen hier dazu, mit Datum und Anlass.

---

## Schutzregeln (immer)

- **Kein Endprodukt vor Phase 3:** In Refinement und Planning entstehen nur Spec, Plan und Notizen, kein Code. Code ändert sich nur in Phase 3 oder bei einem direkten Auftrag. Findet Review oder Release einen Fehler, geht es für die Korrektur zurück in Phase 3, mit Tests und Zweitprüfung.
- **Prüfungen nie umgehen:** Keine Prüfung überspringen oder abschalten (z. B. `--no-verify`, `pytest.skip`, gelöschte Tests), kein „prüfen wir später“. Schlägt etwas fehl, wird repariert, nicht umgangen.
- **Veröffentlichen nur mit ausdrücklichem Ja:** Release, Versand, Livegang, Zahlungen und Nachrichten an Dritte nur nach Freigabe des PO im Chat. Eine Freigabe gilt für genau diesen Schritt. **Ein Push auf `main` ist eine Veröffentlichung:** Streamlit stellt die App sofort um, und der nächste Nachtlauf nutzt den neuen Code.
- **Zugangsdaten** bleiben geschützt und lokal (lokal in `.env`, auf GitHub als Secrets). Nie in Ergebnisse, Doku oder Prompts.
- **Kurz antworten,** passend zur Rolle. Fragen nach Freigaben stehen als eigener Schlussabsatz.

---

## Sprint-Abschluss

**In der Umsetzung (Phase 3):** Hilfe-Seite der App und `README.md` gehören zum Paket und werden mitgeprüft.

**Vor der Veröffentlichung (Phase 5):**
1. Sprint-Spec: was tatsächlich umgesetzt wurde, Abweichungen, Prüfergebnisse. Status auf „abgeschlossen“, damit dafür kein zweiter Push nötig ist.
2. `docs/SPEC.md` mit dem tatsächlichen Stand abgleichen.
3. Alles einchecken, `git pull --rebase origin main`, danach alle Tests laufen lassen.
4. Nach dem Ja des PO pushen und prüfen, ob der Push angekommen ist. Schlägt die Veröffentlichung fehl, wird der Status zurückgesetzt.

Die Retro ist eine eigene Phase (6) und startet erst auf Kommando des PO. Ihre Beschlüsse kommen als neue Teamregeln in diese Datei.
