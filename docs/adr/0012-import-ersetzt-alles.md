# 0012: Import ersetzt alles

- Status: vorgeschlagen
- Datum: 2027-01-02

## Kontext

Der JSON-Export unter „Mehr“ ließ sich nicht wieder einlesen. Ein Import muss mit dem umgehen, was schon da ist, und mit IDs, die inzwischen einem anderen Benutzer gehören: IDs gelten über alle Benutzer hinweg. Die Datei kann von Hand geändert oder beschädigt sein.

## Entscheidung

- Der Import ersetzt alle Epics, Stories, Unteraufgaben, Sprints und Spalten des angemeldeten Benutzers. Benutzername, Passwort, Sitzungen und andere Benutzer bleiben unberührt.
- Export, Import und wieder Export ergibt bis auf das Exportdatum dasselbe.
- Die Datei wird vollständig geprüft, bevor etwas passiert. Falsche, fehlende und unbekannte Felder, doppelte IDs und Verweise ins Leere lehnt der Server mit 400 ab, ebenso Widersprüche wie einen Status, der nicht zur Spalte passt. `stories.status` setzt auch hier `column_fields()` ([ADR 1](0001-eigene-board-spalten.md)).
- Danach laufen Backup und Ersetzen unter einer Schreibsperre. Das Backup heißt `etappe-JJJJ-MM-TT-HHMMSS-import.db` und liest wie in [ADR 10](0010-backup-vor-migration.md) über eine zweite Verbindung. Scheitert es, wird nicht importiert. Scheitert das Ersetzen, gilt der alte Stand.
- Eine ID aus der Datei bleibt, wenn sie frei ist. Gehört sie einem anderen Benutzer, bekommt der Eintrag eine neue, und die Verweise ziehen mit. Haben sich ET-Nummern geändert, sagt das die Meldung nach dem Import.
- IDs über 2^52 werden ebenfalls neu vergeben. SQLite zählt ab der höchsten ID weiter, für alle Benutzer, und JavaScript kann Zahlen über 2^53 nicht genau darstellen. Eine einzige solche Datei würde sonst die neuen Einträge aller unbrauchbar machen.
- Datumswerte müssen echte Kalendertage sein. Den Jahresbereich aus [ADR 4](0004-datumsbereich.md) prüft der Import nicht, weil ältere Werte außerhalb im Bestand bleiben dürfen und jeder eigene Export importierbar sein muss. Aus demselben Grund lehnt er ein Fertig-Datum in der Zukunft nicht ab: Server in verschiedenen Zeitzonen haben nicht immer denselben Tag.
- Angenommen wird nur Version 2. Ältere Exporte dieser Version kennen `done_at` bei Unteraufgaben nicht. Dann gilt dieselbe Regel wie in der Migration aus [ADR 9](0009-unteraufgaben-im-fortschritt.md): das Fertig-Datum der Story, sonst heute.
- Nur diese Route nimmt bis zu 16 MB an, und nur nach der Anmeldung. Überall sonst bleibt es bei 256 KB.

## Verworfene Alternativen

- Zusammenführen mit dem Bestand: Für jeden Eintrag müsste klar sein, welche Fassung gilt, und Gelöschtes käme zurück.
- Immer neue IDs: ET-Nummern in Notizen und gespeicherte Links würden nicht mehr stimmen.
- Unbekannte Felder übergehen: Daten gingen still verloren, und ein `user_id` in der Datei fiele nicht auf.
- Die Datenbankdatei hochladen: Sie enthält alle Benutzer samt Passwörtern.

## Folgen

- Ein neues Feld in einer der Tabellen muss auch in app/importer.py stehen, sonst lehnt der Import den eigenen Export ab. Das fällt in tests/test_import.py auf. Ältere Exporte ohne das Feld brauchen eine Regel oder eine neue Version.
- Zurücknehmen lässt sich ein Import nur mit einem vorher gemachten Export oder über das Backup. Das spielt zurück, wer den Server verwaltet, und zwar für alle Benutzer.
- Jeder Import legt ein Backup der ganzen Datenbank an. Die letzten zehn davon bleiben ([ADR 10](0010-backup-vor-migration.md)).
- Während Backup und Ersetzen warten andere Schreibzugriffe, höchstens 10 Sekunden.
- Bei gleicher Position entscheidet die ID über die Reihenfolge. Bekommt ein solcher Eintrag eine neue, kann er den Platz mit dem anderen tauschen.
