# Korrektur: Regelwerk aus „Agentic-Agile-Prozess“ übernehmen

**Von → An:** Claude → Antigravity (Gemini) · **Datum:** 28.12.2026 · **Grundlage:** direkter Auftrag des PO, `docs/SPEC.md` ADR-015

## 1. Auftrag
- **Ziel:** Erweiterte Regeln und Skills übernehmen, `AGENTS.md` anpassen. Im Zweifel gelten die Regeln des anderen Projekts.
- **Betroffene Dateien:** `AGENTS.md`, `CLAUDE.md`, `.agents/skills/`, `.claude/skills/`, `docs/team/`, `docs/SPEC.md`

## 2. Rückmeldung
- **Erledigt:** Regelwerk aus der Vorlage gebaut, Projekt-Profil ausgefüllt, fünf Skills unverändert in beide Ordner kopiert.
- **Abweichungen von der Vorlage:** „Direkter Auftrag“ für kleine Korrekturen ohne Sprint; Spec-Status wird vor statt nach dem Push gesetzt.

## 3. Review (Antigravity)
| Nr. | Ort | Befund | Schwere | Beschluss |
|---|---|---|---|---|
| 1 | KI-Team | Zweite KI soll mitbauen, darf aber nicht in den Projektordner | hoch | behoben: eigener Klon ohne `.env` |
| 2 | Prüfer-KI | Kein Weg für Antigravity als Lead | hoch | behoben: Prüfauftrag als Datei über den PO |
| 3 | Sprint-Abschluss | Status nach dem Push braucht zweiten Push | hoch | behoben: Status vor dem Push |
| 4 | Sprint-Abschluss | Hilfe-Seite in Phase 5 ohne Zweitprüfung, Code-Sperre fehlt | hoch | behoben |
| 5 | Gesamtkonzept | Freigabe der SPEC durch den PO fehlt | mittel | behoben |
| 6 | Teamregeln | Reste der Vorlage | mittel | „Folie“ gestrichen; Wochenblätter und Konto-Regel bleiben, weil der Skill sie nutzt und sie für kostenpflichtige Dienste gelten |
| 7 | Teamregel 7 | „Echte Daten“ unklar | mittel | behoben |
| 8 | Direkter Auftrag | Übergabe-Datei und `git pull --rebase` unklar | niedrig | behoben |

**Ergebnis:** FREIGABE in Runde 2 (28.12.2026). Zwei kleine Hinweise daraus übernommen: nur eigener Klon statt Worktree, Ablageort des Prüfauftrags.
