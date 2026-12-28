---
name: agile-phasen
description: 'Phasenbasierter Arbeitsprozess für Projekte mit einem menschlichen Product Owner (PO) und KIs, für Software wie für Präsentationen, Texte, Kampagnen oder Recherche: Backlog, Refinement, Planning, Umsetzung, Review, Release, Retro. Nutzen, wenn das Projekt eine AGENTS.md mit diesem Phasenmodell hat oder der PO ein Phasen-Kommando gibt („Starte Refinement“, „Planning“, „Umsetzung starten“, „Review“, „Release“, „Retro“, „Parke folgende Idee“). Nicht für einzelne Fragen ohne Projektbezug.'
---

# Agile Phasen (universell)

Dieser Skill steuert, **was** die KI in welcher Phase tun darf. Alle projektspezifischen Werte (Ziel, Zielgruppe, Leitplanken, Prüfungen, Ablage, Prüfer-KI) stehen in der `AGENTS.md` des Projekts. Lies sie zu Beginn jeder Sitzung und bei jedem Phasenwechsel, dazu das Gesamtkonzept und die aktuelle Sprint-Spec.

Vorlagen liegen in diesem Skill unter [`vorlagen/`](vorlagen/). Kopiere sie beim ersten Gebrauch in die Ablage des Projekts.

## Grundsätze

- **Phase kennen:** Nenne dem PO bei Unklarheit in einem Satz Sprint und Phase. Wechsle nur auf sein ausdrückliches Kommando.
- **Halt-Punkte:** Nach Spec und nach Plan stoppen und auf die Antwort warten.
- **Zweite Meinung vor Entscheidungen:** In jeder Phase holt die KI vor einer Entscheidung die Meinung der zweiten KI ein und hält sie schriftlich fest (siehe AGENTS.md, „KI-Team“).
- **Rückkehr-Garantie:** Parkt der PO zwischendurch eine Idee, notiert die KI sie und macht danach genau dort weiter, wo sie war.

## Phase 0 – Backlog

1. Idee knapp in die Backlog-Datei eintragen ([Vorlage](vorlagen/IDEAS_BACKLOG.md)): Datum, ein Satz, Status `UNREFINED`.
2. Kurz bestätigen. Nicht ausarbeiten, nicht bewerten, nicht planen.
3. Zur vorherigen Phase zurückkehren.

## Phase 1 – Refinement

1. Vorhandenes lesen (Gesamtkonzept, Spec, Backlog, Ist-Stand), damit keine Frage gestellt wird, die schon beantwortet ist.
2. Die zweite KI um ihren eigenen Vorschlag zu Nutzen, Zuschnitt und offenen Fragen bitten.
3. **Weiche A/B:** Themen zuordnen, dem PO die Liste zeigen (bei B mit Kostenhinweis: ca. 15 Teilaufrufe je Thema), Bestätigung abwarten.
   - A → Skill `grill-me`. Für eine einzelne offene Frage (Titel, Slogan, Benennung) optional Skill `adhd`.
   - B → Skill `process-discovery`, danach `grill-me`.
4. Wenn alle Themen geklärt sind: Ergebnis in die Sprint-Spec schreiben ([Vorlage](vorlagen/SPRINT_SPEC.md)): Ziel mit Messgröße, MUSS/SOLL/KANN, bewusst weggelassen mit Risiko, Abnahmekriterien, Discovery-Entscheidungen samt verworfener Alternativen.
5. Die zweite KI prüft die Spec (Skill `zweitpruefung`). Danach **Halt**: „Refinement abgeschlossen, bereit für das Planning.“

## Phase 2 – Planning

1. Die Spec in Pakete zerlegen ([Vorlage](vorlagen/UMSETZUNGSPLAN.md)). Je Paket: Ziel, wer erarbeitet, wer prüft, Abnahmekriterien, Termin, geschätzter Aufwand.
2. Reihenfolge begründen: Was die längste Prüfkette hat oder andere blockiert, kommt nach vorn.
3. Die Meinung der zweiten KI zu Reihenfolge, Aufteilung und Streichungen einholen und im Plan festhalten.
4. Offene Fragen an den PO sammeln (höchstens 4 je Runde, mit Empfehlung).
5. Die zweite KI prüft den fertigen Plan (Skill `zweitpruefung`).
6. **Halt.** Erst auf „Umsetzung starten“ geht es weiter.

## Phase 3 – Umsetzung

Je Paket, ohne Abkürzung:

1. **Auftrag am Bestand prüfen** (Dateien, Zahlen, Aussagen stimmen?).
2. **Erarbeiten** bzw. die andere KI mit einer Übergabe-Datei beauftragen ([Vorlage](vorlagen/UEBERGABE.md)).
3. **Selbst prüfen:** die Prüfungen aus der AGENTS.md selbst durchführen, an den echten Beispielfällen. Fremde Erfolgsmeldungen zählen nicht.
4. **Zweitprüfung** nach Skill `zweitpruefung`, bis „FREIGABE“ kommt oder ein Streitpunkt beim PO liegt.
5. **Abschließen:** Übergabe-Datei mit Rückmeldung und Review ergänzen, ablegen bzw. einchecken, in den Vorschau-Stand bringen (Software: Testumgebung; sonst z. B. Entwurfsordner oder geteilte Vorschau).
6. **Dem PO in 1–2 Sätzen berichten:** was fertig ist, was die Prüfung fand, was offen bleibt.

Aufgaben, die nur der PO erledigen kann (Konten anlegen, Mails versenden, Anrufe, Termine), bekommt er als **Wochenblatt** ([Vorlage](vorlagen/WOCHENBLATT.md)) zur Übersicht. Wenn er sie erledigt, führt ihn die KI im Chat Schritt für Schritt, immer nur durch den nächsten Schritt.

## Phase 4 – Review

1. Zeigen, wie der Stand jedes Abnahmekriterium erfüllt, mit Beleg (Link, Bildschirmfoto, Prüfergebnis).
2. Ehrlich nennen, was nicht erreicht wurde, und warum.
3. Die zweite KI gibt ihre Einschätzung „freigeben oder nicht“ mit Grund.
4. Dem PO Zeit zum Prüfen lassen, nicht drängen.

## Phase 5 – Release

1. Alle Prüfungen vollständig durchführen, dazu die Störfall-Liste aus dem Projekt-Profil. Ein Fehlschlag blockiert.
2. Sprint-Abschluss „vor der Veröffentlichung“ nach AGENTS.md: Spec und Nutzer-Doku aktualisieren, alles ablegen bzw. einchecken.
3. Release-Notiz schreiben (was ändert sich für Nutzer bzw. Publikum).
4. **Nur mit ausdrücklichem Ja des PO** veröffentlichen bzw. übergeben. Die Frage steht als eigener Schlussabsatz und nennt genau, was wohin geht.
5. Danach prüfen, ob es wirklich angekommen ist (Software: erreichbar und richtiger Versionsstand; sonst z. B. Datei öffnet beim Empfänger, Link funktioniert). Spec-Status auf „abgeschlossen“.

Die Retro startet erst auf Kommando des PO.

## Phase 6 – Retro

1. Jede Seite (PO, jede KI) beantwortet ehrlich: Was lief gut? Was lief schlecht? Was ändern wir? Die KIs dürfen sich gegenseitig kritisieren.
2. Fragen des PO nicht beschönigen, auch „Wie findest du die Zusammenarbeit?“ ehrlich beantworten.
3. Höchstens 3 konkrete Vorschläge. Der PO beschließt.
4. Beschlüsse als nummerierte Teamregel mit Datum in die AGENTS.md, den Rest ins Backlog ([Vorlage](vorlagen/RETRO.md)).
