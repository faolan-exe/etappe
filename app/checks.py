"""Prüfungen für Werte von außen. Jede liefert den Wert oder wirft ValueError mit einer Meldung für den Benutzer."""
from datetime import date

EPIC_STATUS = ("focus", "backlog", "paused", "done")
CATEGORIES = ("todo", "doing", "done")
PRIORITIES = range(1, 5)
YEARS = range(2000, 2101)
MAX_COLUMNS = 12


def text(data, key, limit, required=False):
    value = data.get(key, "")
    if not isinstance(value, str):
        raise ValueError("Ungültiger Text.")
    value = value.strip()
    if required and not value:
        raise ValueError("Bitte gib einen Titel ein.")
    if len(value) > limit:
        raise ValueError(f"Höchstens {limit} Zeichen.")
    return value


def choice(value, options):
    if value not in options:
        raise ValueError("Ungültige Auswahl.")
    return value


def number(value):
    if type(value) is not int:
        raise ValueError("Ungültige Zahl.")
    return value


def boolean(value):
    if type(value) is not bool:
        raise ValueError("Ungültiger Wert.")
    return value


def optional_number(value, low, high):
    if value is None:
        return None
    if not low <= number(value) <= high:
        raise ValueError(f"Die Zahl muss zwischen {low} und {high} liegen.")
    return value


def calendar_day(value, message="Ungültiges Datum."):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(message) from None


def day(value, message="Ungültiges Datum."):
    found = calendar_day(value, message)
    if found.year not in YEARS:
        raise ValueError(f"Das Jahr muss zwischen {YEARS[0]} und {YEARS[-1]} liegen.")
    return found.isoformat()
