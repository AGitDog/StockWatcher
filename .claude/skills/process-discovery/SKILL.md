---
name: process-discovery
description: 'Refinement Variante B (Phase 1) für unklare Themen: Problem klären, mit dem adhd-Skill Ideen in die Breite treiben, der PO wählt genau eine Maßnahme, Prüfung in vier Rollen, Übergabe an grill-me. Nur nutzen, wenn der PO Variante B für ein Thema bestätigt hat oder den Skill beim Namen nennt. Nicht für klare Aufgaben, Fehlerbehebungen oder Routine.'
---

# Discovery (Refinement Variante B)

## Wann

Für **unklare** Themen in Phase 1: Das Problem ist nicht belegt, oder es gibt mehrere grundverschiedene Lösungen und die falsche Wahl wäre teuer. Klare Themen gehen direkt zu `grill-me` (Variante A).

Nur nach Bestätigung durch den PO, immer für **ein** Thema, nie für einen ganzen Sprint. Während der Discovery wird nichts gebaut, nur gelesen. Notizen oder Prototypen nur auf Wunsch des PO. Mit dem PO in seiner Sprache und einfach reden.

Kosten: etwa 15 Teilaufrufe je Thema. Das sagt die KI dem PO schon bei der Zuordnung A/B (siehe `AGENTS.md`).

## Schritt 1: Problem klären (Design Thinking)

Zuerst Spec, Backlog und Ist-Stand lesen. Dann klären:

- Wer ist der Nutzer bzw. Betroffene?
- Welches konkrete Problem oder Bedürfnis hat er?
- Was **belegt** das Problem (Rückmeldungen, Zahlen, Fälle), und was ist nur Annahme?
- Woran erkennen wir Erfolg? Was steht fest, was darf hinterfragt werden?

Feste Leitplanken aus der `AGENTS.md` gelten, solange der PO nichts anderes sagt.

Höchstens **drei** Fragen stellen, dann auf die Antworten warten. Eine unbelegte Annahme nie als Erkenntnis ausgeben. Stellt sich das Problem als klar mit einer üblichen Lösung heraus: das sagen und zu `grill-me` wechseln.

## Schritt 2: Ideen in die Breite (adhd-Skill)

Dem Skill [`adhd`](../adhd/SKILL.md) folgen, Phase 1 und 2. Die bestätigte Variante B gilt als ausdrücklicher Aufruf, seine Vorab-Prüfung entfällt. Verbindlich:

1. Fünf unterschiedliche, zum Problem passende Blickwinkel wählen.
2. Fünf **getrennte** Agenten parallel starten. Jeder bekommt nur Problem, Kontext und seinen einen Blickwinkel, keine Ideen der anderen. Jeder liefert sechs kurze, verschiedene Ideen, ohne zu bewerten.
3. Danach bewerten (Neuheit, Machbarkeit, Passung), Fallen mit kurzem Grund markieren, nach zugrunde liegendem Ansatz bündeln. Aufhören, wenn sich Muster nur noch wiederholen.
4. Die drei stärksten Kandidaten ohne Falle vertiefen: wie es funktioniert, Hauptrisiko, erster Schritt, Varianten.
5. Die zweite KI um ihre **eigene** Empfehlung bitten, ohne den eigenen Favoriten zu nennen.
6. Dem PO eine kurze Auswahl von 2–4 Maßnahmen mit beiden Empfehlungen zeigen. Er wählt **genau eine**. Dann warten.

Kein stilles Ersetzen durch ein Einzel-Brainstorming. Gibt es keine parallelen, getrennten Agenten: das sagen und fragen, ob eine klar gekennzeichnete Annäherung gewünscht ist.

## Schritt 3: Prüfung der gewählten Maßnahme in vier Rollen

Erst nach der Wahl des PO einen knappen Entwurf schreiben. Die Rollen 1–3 prüfen ihn **nacheinander**, jede als getrennter Prüfer. Danach führt die Lead-KI als Rolle 4 zusammen.

1. **Skeptiker:** Angenommen, die Maßnahme scheitert: welche Annahmen, Randfälle, unnötige Teile? Keine neuen Funktionen vorschlagen. Diese Rolle bekommt die KI, die den Entwurf **nicht** geschrieben hat. Gibt es keine zweite KI oder ist sie nicht erreichbar, übernimmt ein isolierter Agent, und das wird vermerkt.
2. **Rahmenwächter:** Zeit, Aufwand, Machbarkeit, Recht und Datenschutz, Sicherheit, Kosten, Wartbarkeit gegen die Leitplanken. Keinen Umfang hinzufügen.
3. **Fürsprecher der Nutzer:** Verständlichkeit, Aufwand, Reibung für jemanden, der es zum ersten Mal nutzt. Nicht umbauen.
4. **Zusammenführung (Lead-KI):** jeden Einwand mit „angenommen / abgelehnt, weil …“ beantworten und als Entscheidungsprotokoll festhalten. Bleiben die KIs uneinig, bekommt der PO beide Positionen in je einem Satz.

Ergebnis ist genau eines: `APPROVED`, `REVISE` oder `REJECT`. Offene Einwände bedeuten `REVISE`, dann geht es nicht weiter. Nur `APPROVED` geht weiter.

## Schritt 4: Entscheidung und Übergabe

Im Chat:

```markdown
### Discovery-Entscheidung: [Thema]
- **Problem und Zielgruppe:** …
- **Gewählte Maßnahme:** …
- **Verworfene Alternativen und Grund:** …
- **Prüfergebnis:** APPROVED | REVISE | REJECT
- **Einwände und Auflösung:** …
- **Risiken und Gegenmaßnahmen:** …
- **Nächster Schritt:** Bei APPROVED genau diese Maßnahme mit grill-me fertig klären.
```

Dann auf das Go des PO warten. Danach klärt `grill-me` nur noch das Offene (Umfang, Randfälle, Daten, Abnahme), ohne die Wahl neu aufzurollen, und schreibt alles samt verworfener Alternativen in die Sprint-Spec. Das Planning beginnt erst auf Kommando des PO.

## Vorbilder

Angepasst, nicht kopiert:

- [Microsoft HVE Core, Method 4: Brainstorming](https://microsoft.github.io/hve-core/docs/design-thinking/method-04-brainstorming/): erst breit, dann bewerten, bündeln nach Ansatz.
- [ADHD coding-agent skill](https://github.com/UditAkhourii/adhd): getrennte parallele Blickwinkel, dann Bewertung, Bündelung, Fallen, Vertiefung.
- [Multi-Agent Brainstorming skill](https://github.com/ranbot-ai/awesome-skills/blob/main/skills/multi-agent-brainstorming/SKILL.md): Entwurf, dann nacheinander Prüfer mit festem Auftrag und eine ausdrückliche Zusammenführung.
