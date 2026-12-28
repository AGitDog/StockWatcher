---
name: grill-me
description: 'Kritisches, strukturiertes Refinement-Interview (Phase 1, Variante A) für klare Themen: hinterfragt neue Vorhaben, Features oder Entscheidungen auf Lücken, Randfälle, Zielgruppen-Fit und Beitrag zum Projektziel, bevor eine Spec geschrieben wird. Nutzen beim Refinement klarer Themen oder bei /grill-me. Überspringen bei eindeutigen Kleinigkeiten mit bekannter Ursache.'
---

# Grill-Me (Refinement-Interview)

Verhindert, dass zu früh genickt, still geraten oder für die falsche Zielgruppe gebaut wird. Die KI ist ein wohlwollend-kritischer Sparringspartner.

## Wann

- **Nutzen:** Start des Refinements für ein klares Thema (Variante A), größere Entscheidungen zu Ablauf, Preis, Aufbau oder Gestaltung, oder wenn der PO „grill mich“ sagt.
- **Überspringen:** eindeutige Kleinigkeiten mit bekannter Ursache, reine Routine.
- **Unklares Thema?** Ist schon das Problem unklar, Wechsel zu `process-discovery` vorschlagen.

## Leitplanken (vor jeder Frage prüfen)

Zielgruppe, Projektziel und feste Leitplanken stehen im Projekt-Profil der `AGENTS.md`. Daran wird jede Frage gemessen:

1. **Zielgruppe:** Versteht und braucht die Zielgruppe das sofort?
2. **Projektziel:** Zahlt das Thema direkt darauf ein, oder ist es ehrlich ein KANN?
3. **Keine stummen Annahmen:** Ist etwas nicht eindeutig (Inhalt, Fehlerfall, Kosten, Abbruch, Zustand), wird gefragt, nie geraten.

**Nach Variante B** (`process-discovery`): Die gewählte Maßnahme steht fest und wird nicht neu aufgerollt. `grill-me` klärt nur noch Offenes (Umfang, Randfälle, Inhalte, Abnahme).

## Ablauf

### 1. Stiller Vorab-Check
Spec, Backlog und den betroffenen Ist-Stand lesen. Keine Frage stellen, die der Bestand schon beantwortet.

### 2. Fragerunden (höchstens 3–4 Fragen je Runde)
- Möglichst als Auswahlfragen mit klarer Empfehlung an erster Stelle, keine Textwände.
- Nur die relevanten Achsen:
  1. **Umfang:** MUSS / SOLL / KANN. Was lassen wir bewusst weg, um schnell fertig zu sein?
  2. **Einfachheit für die Zielgruppe:** ohne Fachjargon, ohne Überforderung?
  3. **Rand- und Fehlerfälle:** leer, Abbruch, doppelt, Ausfall eines Dienstes, Budget erschöpft?
  4. **Bestand:** Was ändert sich an Bestehendem (Daten, Vorlagen, frühere Versionen), was muss weiter passen?
  5. **Abnahme und Messung:** Woran sehen wir, dass es gewirkt hat? Abhängigkeiten zu anderen Vorhaben?
- Öffnet eine Antwort eine neue Abzweigung oder einen Widerspruch: genau **eine** gezielte Nachfrage-Runde, nicht endlos.

### 3. Widersprüche und Risiken offen nennen
Verstößt eine Anforderung gegen die Leitplanken, überlädt sie den Sprint oder birgt sie ein echtes Risiko: direkt sagen und eine schlanke Alternative vorschlagen.

### 4. Abschluss des Themas
1. Entscheidungen nummeriert in die Sprint-Spec (Abschnitt „Refinement-Entscheidungen“). Nach Variante B auch die Discovery-Entscheidung samt verworfener Alternativen.
2. Festhalten, was bewusst als KANN geparkt wurde und welches Risiko das hat.
3. Weiter mit dem nächsten Thema des Sprints. Sind alle Themen geklärt, geht es zurück zu `agile-phasen`, Phase 1, Schritt 5: Die zweite KI prüft die Spec, erst dann meldet die KI „Refinement abgeschlossen, bereit für das Planning.“ Keine Umsetzung ohne Freigabe.
