"""Contact book REST API: Flask + SQLite with validation, pagination, search and JSON errors."""

import os
import re
import sqlite3

from flask import Flask, g, jsonify, request

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9 ()-]{6,20}$")
SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT,
    tags TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class ApiError(Exception):
    def __init__(self, message, status=400, details=None):
        super().__init__(message)
        self.message, self.status, self.details = message, status, details


def validate(payload, partial=False):
    if not isinstance(payload, dict):
        raise ApiError("Request body must be a JSON object.")
    errors, clean = {}, {}
    if "name" in payload or not partial:
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            errors["name"] = "required, 1-100 characters"
        else:
            clean["name"] = name.strip()
    if "email" in payload or not partial:
        email = payload.get("email")
        if not isinstance(email, str) or not EMAIL_RE.match(email.strip()) or len(email) > 254:
            errors["email"] = "must be a valid email address"
        else:
            clean["email"] = email.strip().lower()
    if "phone" in payload:
        phone = payload["phone"]
        if phone in (None, ""):
            clean["phone"] = None
        elif not isinstance(phone, str) or not PHONE_RE.match(phone.strip()):
            errors["phone"] = "must be 6-20 digits, spaces, + ( ) or -"
        else:
            clean["phone"] = phone.strip()
    if "tags" in payload:
        tags = payload["tags"]
        if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() and "," not in t for t in tags) or len(tags) > 10:
            errors["tags"] = "must be a list of up to 10 non-empty strings without commas"
        else:
            clean["tags"] = ",".join(t.strip().lower() for t in tags)
    if errors:
        raise ApiError("Validation failed.", 422, errors)
    return clean


def row_to_dict(row):
    d = dict(row)
    d["tags"] = [t for t in d["tags"].split(",") if t]
    return d


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DATABASE"] = db_path or os.path.join(os.path.dirname(__file__), "..", "contacts.db")
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close(exc):
        d = g.pop("db", None)
        if d is not None:
            d.close()

    with sqlite3.connect(app.config["DATABASE"]) as conn:
        conn.executescript(SCHEMA)

    @app.errorhandler(ApiError)
    def api_error(e):
        body = {"error": e.message}
        if e.details:
            body["details"] = e.details
        return jsonify(body), e.status

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Not found."}), 404

    @app.errorhandler(405)
    def bad_method(e):
        return jsonify({"error": "Method not allowed."}), 405

    @app.errorhandler(413)
    def too_big(e):
        return jsonify({"error": "Request body too large."}), 413

    @app.errorhandler(500)
    def server_error(e):
        return jsonify({"error": "Internal server error."}), 500

    def get_json():
        data = request.get_json(silent=True)
        if data is None:
            raise ApiError("Body must be valid JSON with Content-Type: application/json.")
        return data

    def fetch(contact_id):
        row = db().execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
        if row is None:
            raise ApiError("Contact not found.", 404)
        return row

    @app.get("/contacts")
    def list_contacts():
        try:
            page = max(1, int(request.args.get("page", 1)))
            per_page = min(100, max(1, int(request.args.get("per_page", 20))))
        except ValueError:
            raise ApiError("page and per_page must be integers.")
        where, params = "", []
        q = request.args.get("q", "").strip()
        if q:
            where = "WHERE name LIKE ? ESCAPE '\\' OR email LIKE ? ESCAPE '\\'"
            like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            params += [like, like]
        tag = request.args.get("tag", "").strip().lower()
        if tag:
            where += (" AND " if where else "WHERE ") + "(',' || tags || ',') LIKE ?"
            params.append(f"%,{tag},%")
        total = db().execute(f"SELECT COUNT(*) c FROM contacts {where}", params).fetchone()["c"]
        rows = db().execute(f"SELECT * FROM contacts {where} ORDER BY name COLLATE NOCASE LIMIT ? OFFSET ?",
                            params + [per_page, (page - 1) * per_page]).fetchall()
        return jsonify({"data": [row_to_dict(r) for r in rows], "page": page, "per_page": per_page, "total": total})

    @app.get("/contacts/<int:contact_id>")
    def get_contact(contact_id):
        return jsonify({"data": row_to_dict(fetch(contact_id))})

    @app.post("/contacts")
    def create_contact():
        clean = validate(get_json())
        try:
            cur = db().execute("INSERT INTO contacts (name, email, phone, tags) VALUES (?, ?, ?, ?)",
                               (clean["name"], clean["email"], clean.get("phone"), clean.get("tags", "")))
            db().commit()
        except sqlite3.IntegrityError:
            raise ApiError("A contact with that email already exists.", 409)
        return jsonify({"data": row_to_dict(fetch(cur.lastrowid))}), 201

    @app.patch("/contacts/<int:contact_id>")
    def update_contact(contact_id):
        fetch(contact_id)
        clean = validate(get_json(), partial=True)
        if not clean:
            raise ApiError("Nothing to update.")
        sets = ", ".join(f"{k} = ?" for k in clean)  # keys come from validate(), never from the client
        try:
            db().execute(f"UPDATE contacts SET {sets} WHERE id = ?", list(clean.values()) + [contact_id])
            db().commit()
        except sqlite3.IntegrityError:
            raise ApiError("A contact with that email already exists.", 409)
        return jsonify({"data": row_to_dict(fetch(contact_id))})

    @app.delete("/contacts/<int:contact_id>")
    def delete_contact(contact_id):
        fetch(contact_id)
        db().execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
        db().commit()
        return "", 204

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    return app
