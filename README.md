# Etappe

Persönlicher Sprint-Planer zum Selbsthosten, angelehnt an Jira: Epics, Stories, Unteraufgaben und Sprints. Python, SQLite, ein Container.

## Start

    mkdir etappe && cd etappe
    curl -fsSLO https://raw.githubusercontent.com/faolan-exe/etappe/main/compose.yaml
    curl -fsSL https://raw.githubusercontent.com/faolan-exe/etappe/main/.env.example -o .env
    docker compose up -d
    docker compose exec app python manage.py create-user NAME

Das Image `ghcr.io/faolan-exe/etappe` gibt es für amd64 und arm64.

Danach http://IP-DES-SERVERS:8080 öffnen. Es gibt kein Standardpasswort und keine Registrierung im Browser.

## Bedienung

- Das Sprint-Board hat eigene Spalten. Jede gehört zu einer Kategorie (offen, in Arbeit, fertig) und kann ein Limit haben, das nur warnt. Anlegen über „Spalte“, ändern über die drei Punkte, umsortieren durch Ziehen am Spaltennamen. Alle Spalten stehen auch unter „Mehr“.
- Stories haben Priorität, Story Points und ein Fälligkeitsdatum. In breiten Fenstern öffnen sie sich rechts neben dem Board, sonst als Dialog. Ein Klick auf den Schlüssel oben in der rechten Leiste (zum Beispiel ET-17) zeigt die Story als eigene, verlinkbare Ansicht.
- Im Backlog zieht man Stories in einen Sprint, zwischen Sprints und zurück. Ohne Ziehen geht es über die Auswahl „Sprint“ in der Story.
- „Sprint anlegen“ im Backlog plant kommende Sprints, auch während einer läuft. Gestartet wird von Hand, sobald der laufende abgeschlossen ist. Dessen offene Stories gehen auf Wunsch in den nächsten.
- Ein Klick auf einen Namen unter „Frühere Sprints“ zeigt den abgeschlossenen Sprint mit Ergebnis und Stories. In schmalen Fenstern steht der Kasten unter dem Board und unter dem Backlog.
- In einem Epic blendet „Fertige ausblenden“ die fertigen Stories aus und wieder ein. Die Wahl gilt für alle Epics in diesem Browser.
- „Daten exportieren“ unter „Mehr“ speichert alles als JSON-Datei, „Daten importieren“ liest sie wieder ein. Der Import ersetzt alle eigenen Epics, Stories, Unteraufgaben, Sprints und Spalten, entweder ganz oder gar nicht. ET-Nummern bleiben gleich, außer sie gehören inzwischen einem anderen Benutzer.
- Verschobene Stories lassen sich über die Meldung unten zurückholen.
- Tastenkürzel zeigt die Taste `?`.

## Einstellungen in .env

| Name | Standard | Bedeutung |
|---|---|---|
| BIND_ADDRESS | 0.0.0.0 | Adresse des Servers, auf der der Port lauscht |
| PORT | 8080 | Port auf dem Server |
| HTTPS_ONLY | false | true: Cookie nur über HTTPS, HSTS aktiv. Login über http geht dann nicht mehr |
| PROXY_HOPS | 0 | Anzahl der Reverse Proxys davor, die X-Forwarded-For setzen |
| ETAPPE_VERSION | latest | Tag des Images, zum Beispiel `sha-1a2b3c4` für einen festen Stand |

Nach Änderungen: `docker compose up -d`

## Hinter einem Reverse Proxy mit HTTPS

1. Im Proxy auf http://IP-DES-SERVERS:8080 weiterleiten und den Host-Header durchreichen (Nginx Proxy Manager macht das von selbst).
2. In .env `HTTPS_ONLY=true` und `PROXY_HOPS=1` setzen. Bei Traefik vor Nginx Proxy Manager ist es 2.
3. Port 8080 per Firewall nur für den Proxy freigeben. Sonst lässt sich die Absenderadresse fälschen und die Login-Sperre pro IP umgehen.

Importdateien dürfen bis zu 16 MB groß sein. Viele Proxys lassen weniger durch, Nginx ohne eigene Einstellung nur 1 MB. Scheitert ein größerer Import daran, dort die Grenze anheben, bei Nginx mit `client_max_body_size 16m;`.

Vor einer Freigabe ins Internet zusätzlich einen zweiten Faktor davorschalten, zum Beispiel Authelia. Die App selbst hat keinen.

## Verwaltung

    docker compose exec app python manage.py set-password NAME
    docker compose exec app python manage.py backup
    docker compose cp app:/data/backups ./backups
    docker compose logs -f

Backups liegen unter /data/backups und damit im selben Volume wie die Daten. Geht das Volume verloren, sind auch sie weg. `docker compose cp` legt deshalb eine Kopie außerhalb an. Von den Backups, die Etappe selbst anlegt, bleiben die letzten zehn vor einer Änderung am Schema und die letzten zehn vor einem Import. Mit `manage.py backup` angelegte löscht Etappe nie.

Vor jedem Import in der Oberfläche legt Etappe selbst ein Backup an, erkennbar am Namen, zum Beispiel `etappe-2027-01-02-101500-import.db`. Es enthält die Daten aller Benutzer. Scheitert es, wird nicht importiert.

`docker compose down -v` löscht das Volume und damit alle Daten. Ohne `-v` bleiben sie erhalten.

## Wiederherstellen

    docker compose stop app
    docker compose run --rm --no-deps -v ./backups:/restore:ro app sh -c 'rm -f /data/etappe.db-wal /data/etappe.db-shm && cp /restore/DATEI.db /data/etappe.db'
    docker compose start app

## Aktualisieren

    docker compose pull && docker compose up -d

Das Schema wird beim Start angepasst. Steht dabei eine Änderung an, legt Etappe vorher selbst ein Backup an, zum Beispiel `/data/backups/etappe-2027-01-02-101500-schema-3.db`. Die Zahl am Ende ist die bisherige Schemaversion. Scheitert das Backup, etwa weil der Platz fehlt, startet die neue Version nicht und die Daten bleiben unverändert. Den Grund zeigt `docker compose logs app`.

Zurück zur alten Version geht es nach einer Änderung am Schema nur mit diesem Backup: erst mit `docker compose cp` herausholen, dann wie unter Wiederherstellen einspielen und in .env mit `ETAPPE_VERSION` den alten Stand festlegen.

Das automatische Backup liegt im selben Volume und ersetzt keine Kopie außerhalb. Die vor dem Aktualisieren anlegen:

    docker compose exec app python manage.py backup
    docker compose cp app:/data/backups ./backups

Wer Etappe bisher selbst gebaut hat, ersetzt vorher einmal die compose.yaml durch die aus diesem Repo. Die Daten im Volume bleiben erhalten.

## Entwicklung

Einrichten, Tests, Lint und Regeln stehen in [CONTRIBUTING.md](CONTRIBUTING.md).

## Aufbau

- app/main.py: Schnittstelle und Regeln
- app/checks.py: Prüfungen für einzelne Werte
- app/importer.py: Prüfung der Exportdatei beim Import
- app/auth.py: Anmeldung, Sitzungen, Login-Sperre
- app/db.py: Schema und Migrationen. Neue Migrationen hinten an die Liste anhängen, bestehende nicht ändern
- app/manage.py: Befehle für Benutzer und Backup
- app/static: Oberfläche ohne Build-Schritt. app.js enthält Ansichten und Dialoge, insights.js die Infoleiste rechts
- docs/adr: Entscheidungen mit Begründung

Jede Tabelle mit Inhalten hat eine user_id, und jede Abfrage filtert danach. Weitere Benutzer mit getrennten Daten gehen über create-user. Gemeinsame Projekte bräuchten eine zusätzliche Mitgliedertabelle.

## Fremde Bestandteile

SortableJS (MIT) und die Schrift Barlow (SIL Open Font License 1.1) liegen bei, die Lizenztexte stehen in [licenses](licenses).
