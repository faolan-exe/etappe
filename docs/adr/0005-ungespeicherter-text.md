# 0005: Ungespeicherter Text bleibt im Arbeitsspeicher

- Status: vorgeschlagen
- Datum: 2026-12-28

## Kontext

Texte werden beim Verlassen des Feldes gespeichert. War der Server nicht erreichbar oder die Sitzung abgelaufen, hat das nächste Neuzeichnen die Eingabe mit dem alten Stand überschrieben.

## Entscheidung

- Jeder getippte Text einer Story, ihrer Unteraufgaben und der Schnelleingaben wird gemerkt, bis der Server ihn bestätigt. Er liegt nur im Arbeitsspeicher des Tabs. Vor dem Schließen des Tabs warnt der Browser.
- Nicht gespeicherter Text wird angezeigt und auf Knopfdruck erneut gesendet. Automatisch wiederholt wird nur nach einer erneuten Anmeldung desselben Benutzers, und dann einmal. Neu Angelegtes (Unteraufgabe, Story) wird nie automatisch wiederholt, sonst entstünden Duplikate.
- Meldet sich ein anderer Benutzer an oder meldet man sich bewusst ab, wird alles Gemerkte verworfen.
- Vor einem erneuten Versuch wird der aktuelle Stand geladen. Hat sich der gespeicherte Text seit Beginn der Eingabe geändert, entscheidet der Benutzer zwischen beiden Fassungen.
- Dialoge mit geänderten Eingaben schließen nur nach Rückfrage, egal ob über Esc, Klick daneben oder das Kreuz.

## Verworfene Alternativen

- localStorage: übersteht einen Absturz, hinterlässt aber Texte auf fremden Geräten und braucht Regeln zum Aufräumen.
- Versionsnummer je Eintrag, die der Server beim Speichern prüft: erkennt jede fremde Änderung, braucht aber eine Migration und Änderungen an allen Schreibrouten.

## Folgen

- Stürzt der Browser ab oder beendet das Handy den Tab, ist ungespeicherter Text verloren.
- Beim ersten Speichern wird nur mit dem zuletzt geladenen Stand verglichen. Eine Änderung aus einem anderen Tab, die dieser Tab noch nicht kennt, wird weiterhin überschrieben.
