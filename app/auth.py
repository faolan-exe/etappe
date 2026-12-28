import hashlib
import secrets
import time

from flask import g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

SESSION_SECONDS = 30 * 24 * 3600
WINDOW_SECONDS = 15 * 60
MAX_PER_IP = 8
MAX_PER_USERNAME = 40
MIN_PASSWORD = 12
MAX_PASSWORD = 256
DUMMY_HASH = generate_password_hash(secrets.token_hex(16))


def check_new_password(password):
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise ValueError(f"Das Passwort muss {MIN_PASSWORD} bis {MAX_PASSWORD} Zeichen lang sein.")


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def cookie_name(secure):
    return "__Host-etappe" if secure else "etappe"


def set_cookie(response, token, secure, max_age=SESSION_SECONDS):
    response.set_cookie(
        cookie_name(secure), token, max_age=max_age, httponly=True,
        secure=secure, samesite="Strict", path="/",
    )
    return response


def open_session(db, user_id):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest(token), user_id, now + SESSION_SECONDS))
    return token


def load_user(db, secure):
    token = request.cookies.get(cookie_name(secure))
    if not token:
        return None
    now = int(time.time())
    row = db.execute(
        "SELECT u.id, u.username, s.expires_at, s.token_hash FROM sessions s "
        "JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND s.expires_at > ?",
        (digest(token), now),
    ).fetchone()
    if row and row["expires_at"] - now < SESSION_SECONDS - 86400:
        with db:
            db.execute("UPDATE sessions SET expires_at = ? WHERE token_hash = ?",
                       (now + SESSION_SECONDS, row["token_hash"]))
        g.refresh_token = token
    return row


def verify_login(db, username, password):
    now = int(time.time())
    ip = request.remote_addr or "unknown"
    db.execute("BEGIN IMMEDIATE")
    with db:
        db.execute("DELETE FROM login_attempts WHERE at < ?", (now - WINDOW_SECONDS,))
        by_ip = db.execute("SELECT count(*) FROM login_attempts WHERE ip = ?", (ip,)).fetchone()[0]
        by_name = db.execute("SELECT count(*) FROM login_attempts WHERE username = ?", (username,)).fetchone()[0]
        blocked = by_ip >= MAX_PER_IP or by_name >= MAX_PER_USERNAME
        if not blocked:
            db.execute("INSERT INTO login_attempts (ip, username, at) VALUES (?, ?, ?)", (ip, username, now))
    if blocked:
        return None, (jsonify(error="Zu viele Versuche. Warte 15 Minuten."), 429)
    user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    valid = check_password_hash(user["password_hash"] if user else DUMMY_HASH, password)
    if not user or not valid:
        return None, (jsonify(error="Benutzername oder Passwort stimmt nicht."), 401)
    with db:
        db.execute("DELETE FROM login_attempts WHERE ip = ? AND username = ?", (ip, username))
    return user, None
