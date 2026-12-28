---
name: zweitpruefung
description: 'Pflicht vor jedem Abschluss eines Pakets (Commit, Versand, Veröffentlichung, „fertig“-Meldung, Spec und Plan), auch bei kleinen und eiligen Korrekturen: Plan und Ergebnis von einer zweiten KI oder einem isolierten Agenten prüfen lassen, Befunde abarbeiten, Ergebnis dem PO nennen. Für Code, Texte, Folien und Regeln. Nicht für reine Leseaufgaben.'
---

# Zweitprüfung: nie das eigene Werk prüfen

Wer etwas erarbeitet, prüft es nicht selbst ab. Gilt für Code, Folien, Texte nach außen, Regeln und Pläne, auch für kleine und eilige Korrekturen („nie alleine fixen“). Ausgenommen sind reine Leseaufgaben (Fragen beantworten, nachsehen).

Welche KI prüft und wie sie aufgerufen wird, steht im Projekt-Profil der `AGENTS.md`.

## Ablauf

1. **Plan abgleichen:** Vor der Arbeit Ziel bzw. Ursache und den geplanten Weg kurz an die Prüfer-KI geben und nach Einwänden fragen. Offen fragen, ohne die gewünschte Antwort vorzugeben.
2. **Erarbeiten und selbst prüfen:** Die Prüfungen aus der `AGENTS.md` sind erfüllt, **bevor** die Zweitprüfung beginnt. Fakten sind am Bestand oder an der Quelle nachgesehen.
3. **Ergebnis prüfen lassen:** Den noch nicht abgeschlossenen Stand übergeben (siehe unten). Antwort: nummerierte Befunde (Ort, Schwere, Vorschlag), letzte Zeile `FREIGABE` oder `ABLEHNUNG`.
4. **Befunde abarbeiten:** Jeden Befund nachprüfen und beheben oder mit Grund ablehnen. Eigene Prüfungen erneut durchführen. Die Korrekturen erneut kurz prüfen lassen, bis `FREIGABE` kommt oder ein Streitpunkt beim PO liegt.
5. **Erst dann abschließen** (einchecken, versenden, veröffentlichen nach den Regeln des Projekts).
6. **Dem PO berichten** in 1–2 Sätzen: was die Prüfung fand und was daraus wurde. Bei Uneinigkeit: beide Positionen, der PO entscheidet.

Ohne Freigabe kein Abschluss. Ist die Prüfer-KI nicht erreichbar: dem PO sagen, er entscheidet, ob ersatzweise ein isolierter Agent prüft. Die eigentliche Zweitprüfung wird dann vor der Veröffentlichung nachgeholt.

## Auftrag an die Prüfer-KI

- **Klein halten:** unter der Größe aus dem Projekt-Profil, mit klarem Zeitlimit.
- **Inhalt:** was sich geändert hat und warum, die betroffenen Dateien, Abschnitte oder Folien, die geltenden Regeln zum Thema (damit auch Regelverstöße gefunden werden), konkrete Prüffragen.
- **Nur lesen:** Die Prüfer-KI ändert nichts und führt keine Befehle aus. Das ausdrücklich in den Auftrag schreiben, sonst versuchen manche Werkzeuge es und brechen ab.
- **Selbstmeldungen** wie „alles fertig und geprüft“ zählen nicht. Die eigenen Prüfungen führt immer die Lead-KI selbst durch.
- **Antwortformat** vorgeben: Befunde mit Ort und Vorschlag, letzte Zeile `FREIGABE` oder `ABLEHNUNG`.

**Wege zur Prüfer-KI**

- **Ohne Technik:** einen neuen, leeren Chat einer anderen KI öffnen, den Prüfauftrag und das Ergebnis einfügen, die Antwort zurück in den Arbeits-Chat kopieren.
- **Isolierter Agent:** ein Unter-Agent, der nur den Prüfauftrag als Kontext bekommt.
- **Eigenes Kommandozeilen-Werkzeug** (nur ein Beispiel, kein Standardbefehl): `<eigenes-ki-werkzeug> --nur-lesen "$(cat prompt.txt)" > antwort.txt`

Prompts und Antworten nicht im Projekt ablegen, sondern in einem temporären Ordner.

## Optional: externer Vorprüfer

Eine dritte KI kann zusätzlich vorprüfen. Ihre Freigabe ersetzt die Zweitprüfung nicht.

- Sie bekommt **nur Text** (Änderung, betroffene Ausschnitte, Regeln), nie Zugriff auf Projekt, Server oder Konten.
- Vorher durchsehen: keine Zugangsdaten, keine persönlichen Daten.
- Sie sieht nur den Ausschnitt, deshalb jeden Befund am Bestand nachprüfen. Erfahrungswert: etwa ein Drittel der Einwände trifft nicht zu.
