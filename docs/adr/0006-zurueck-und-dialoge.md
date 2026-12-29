# 0006: Zurück schließt zuerst den Dialog

- Status: vorgeschlagen
- Datum: 2026-12-28

## Kontext

Browser-Zurück und die Zurück-Geste haben bei offenem Dialog die Ansicht dahinter gewechselt, der Dialog blieb stehen. Auf dem Handy ist die Story selbst ein Dialog, dort erwartet man, dass Zurück sie schließt.

## Entscheidung

- Solange mindestens ein Dialog offen ist, liegt im Verlauf ein eigener Eintrag mit derselben Adresse. Es ist immer genau einer, auch wenn Dialoge übereinander stehen.
- Zurück schließt den obersten Dialog wie Esc, bei geänderten Eingaben also erst nach Rückfrage. Bleibt danach noch einer offen, geht der Verlauf wieder auf den Eintrag vor.
- Schließt ein Dialog anders, geht der Verlauf von selbst einen Schritt zurück. Führt der Dialog in eine andere Ansicht, etwa nach dem Anlegen eines Epics, ersetzt sie seinen Eintrag. So verschluckt kein übrig gebliebener Eintrag ein Zurück.
- Vorwärts öffnet keinen Dialog wieder. Wer auf dem alten Eintrag landet, auch nach dem Neuladen, kommt sofort zurück zur Ansicht.
- Die Story in der rechten Spalte breiter Fenster ist kein Dialog, Zurück wechselt dort weiter die Ansicht.

## Verworfene Alternativen

- Eigene Adresse je Dialog (`#/story/5`): verlinkbar, verlangt aber für jeden Dialog eine Regel zum Öffnen aus der Adresse.
- Ein Eintrag je Dialog: Beim Schließen mehrerer Dialoge auf einmal müssten mehrere Schritte zurück aufeinander warten.
- CloseWatcher: behandelt nur die Zurück-Geste auf Android, nicht die Zurück-Taste im Browser.

## Folgen

- Ansichten dürfen aus einem Dialog heraus nur über `visit()` gewechselt werden, nicht über `location.hash`.
- Wer während eines offenen Dialogs selbst eine Adresse eintippt, hat danach einen Eintrag mehr im Verlauf. Er wird beim Zurückgehen übersprungen.
