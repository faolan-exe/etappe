# 0010: Backup vor jeder Migration

- Status: vorgeschlagen
- Datum: 2027-01-02

## Kontext

Das Schema wird beim Start angepasst, zurück geht es nur mit einem Backup ([ADR 2](0002-image-ueber-ghcr.md)). Das musste bisher jemand vor dem Aktualisieren von Hand anlegen. Server und manage.py dürfen gleichzeitig starten.

## Entscheidung

- Steht bei einer vorhandenen Datenbank eine Migration an, legt `migrate()` vorher ein vollständiges Backup in /data/backups an. Eine neue und eine aktuelle Datenbank bekommen keines.
- Ein Backup je Start, nicht je Schritt. Der Name nennt Zeitpunkt und alte Schemaversion: `etappe-JJJJ-MM-TT-HHMMSS-schema-N.db`.
- Scheitert das Backup, wird nicht migriert, und der Start bricht mit dem Fehler ab.
- Geschrieben wird erst in eine Datei mit der Endung `.part`, dann umbenannt. Was auf `.db` endet, ist vollständig. Ein vorhandenes Backup wird nie überschrieben. `manage.py backup` nutzt dieselbe Funktion.
- Backup und alle anstehenden Schritte laufen unter einer einzigen Sperre und in einer Transaktion. Bisher hatte jeder Schritt seine eigene. Ein zweiter Prozess hätte dazwischen einen Zwischenstand gesehen und gesichert, auch bei einer neuen Datenbank.
- Das Backup liest über eine zweite Verbindung. `Connection.backup` wartet endlos, wenn die eigene Verbindung die Schreibsperre hält. Die zweite sieht im WAL-Modus den Stand vor der Migration, und wegen der Sperre kann ihn niemand mehr ändern.
- Von den automatischen Backups bleiben die letzten zehn, getrennt gezählt für Migrationen und Importe ([ADR 12](0012-import-ersetzt-alles.md)). Aufgeräumt wird erst, wenn das neue fertig ist. Mit `manage.py backup` angelegte und fremde Dateien werden nie gelöscht.

## Verworfene Alternativen

- Backup vor der Sperre: Zwischen Backup und Migration könnte noch jemand schreiben, und zwei Prozesse legten beide eines an.
- Die Datei kopieren: Was nur im WAL steht, würde fehlen.
- Eine Transaktion je Schritt beibehalten und gleichzeitige Starts über eine Sperrdatei trennen: eine zweite Sperre neben der von SQLite.
- Alle automatischen Backups zusammen zählen: Startet der Container nach einer gescheiterten Migration immer wieder neu, legt jeder Versuch ein Backup an. Nach zehn Neustarts wären alle Backups vor einem Import weg.

## Folgen

- Scheitert ein Schritt, gilt wieder der Stand vor dem Start, auch wenn Schritte davor erfolgreich waren. Die alte Version läuft dann ohne Wiederherstellen weiter.
- Das Backup liegt im selben Volume wie die Daten und ersetzt keine Kopie außerhalb.
- Während Backup und Migration warten andere Prozesse auf die Sperre, höchstens 10 Sekunden. Dauert es länger, brechen sie ab und müssen neu gestartet werden.
- Wird der Prozess während des Backups hart beendet, bleibt eine Datei mit der Endung `.part` liegen. Sie kann gelöscht werden.
