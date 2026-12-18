#!/usr/bin/env python3
from __future__ import annotations

import hmac
import json
import os
import secrets
import threading
import time
import uuid
from functools import wraps
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory, session

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
DATA = ROOT / "data"
UPLOADS = ROOT / "uploads"
DB = DATA / "portfolio.json"
DATA.mkdir(exist_ok=True)
UPLOADS.mkdir(exist_ok=True)

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

def _secret_key() -> str:
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    f = DATA / "secret.key"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
        f.chmod(0o600)
    return f.read_text().strip()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=_secret_key(),
    MAX_CONTENT_LENGTH=10 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 7,
)

_lock = threading.Lock()

def load() -> list[dict]:
    if not DB.exists():
        return []
    return json.loads(DB.read_text(encoding="utf-8"))

def save(items: list[dict]) -> None:
    tmp = DB.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(DB)

MAGIC = {
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".gif": [b"GIF87a", b"GIF89a"],
    ".webp": [b"RIFF"],
}

def store_image(file) -> str:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in MAGIC:
        abort(400, "image must be png, jpg, gif or webp")
    head = file.stream.read(12)
    file.stream.seek(0)
    if not any(head.startswith(m) for m in MAGIC[ext]) or (ext == ".webp" and head[8:12] != b"WEBP"):
        abort(400, "file doesn't look like a real image")
    name = f"{uuid.uuid4().hex}{ext}"
    file.save(UPLOADS / name)
    return f"/uploads/{name}"

def delete_image(url: str | None) -> None:
    if url and url.startswith("/uploads/"):
        (UPLOADS / Path(url).name).unlink(missing_ok=True)

def clean(form) -> dict:
    title = (form.get("title") or "").strip()[:120]
    if not title:
        abort(400, "title is required")
    url = (form.get("url") or "").strip()[:500]
    if url and not url.startswith(("https://", "http://")):
        abort(400, "link must start with https://")
    tags = [t.strip()[:30] for t in (form.get("tags") or "").split(",") if t.strip()][:8]
    return {
        "title": title,
        "description": (form.get("description") or "").strip()[:600],
        "year": (form.get("year") or "").strip()[:12],
        "tags": tags,
        "url": url,
    }

_fails: dict[str, list[float]] = {}

def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("admin"):
            abort(401, "log in first")
        if request.headers.get("X-Requested-With") != "admin":
            abort(403, "missing admin header")
        return fn(*a, **kw)
    return wrapper

@app.post("/api/login")
def login():
    if not ADMIN_PASSWORD:
        abort(503, "admin is disabled: set ADMIN_PASSWORD on the server")
    ip = request.remote_addr or "?"
    recent = [t for t in _fails.get(ip, []) if time.time() - t < 600]
    if len(recent) >= 5:
        abort(429, "too many attempts, try again in a few minutes")
    pw = (request.get_json(silent=True) or {}).get("password", "")
    if not hmac.compare_digest(str(pw).encode(), ADMIN_PASSWORD.encode()):
        _fails[ip] = recent + [time.time()]
        abort(401, "wrong password")
    _fails.pop(ip, None)
    session.clear()
    session["admin"] = True
    session.permanent = True
    return jsonify(ok=True)

@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)

@app.get("/api/me")
def me():
    return jsonify(admin=bool(session.get("admin")), enabled=bool(ADMIN_PASSWORD))

@app.get("/api/portfolio")
def list_items():
    return jsonify(load())

@app.post("/api/portfolio")
@admin_required
def create_item():
    item = {"id": uuid.uuid4().hex[:12], **clean(request.form), "image": None, "created": int(time.time())}
    if (f := request.files.get("image")) and f.filename:
        item["image"] = store_image(f)
    with _lock:
        items = load()
        items.insert(0, item)
        save(items)
    return jsonify(item), 201

@app.put("/api/portfolio/<item_id>")
@admin_required
def update_item(item_id: str):
    with _lock:
        items = load()
        item = next((i for i in items if i["id"] == item_id), None)
        if not item:
            abort(404)
        item.update(clean(request.form))
        if (f := request.files.get("image")) and f.filename:
            delete_image(item.get("image"))
            item["image"] = store_image(f)
        elif request.form.get("remove_image") == "1":
            delete_image(item.get("image"))
            item["image"] = None
        save(items)
    return jsonify(item)

@app.post("/api/portfolio/<item_id>/move")
@admin_required
def move_item(item_id: str):
    step = -1 if (request.get_json(silent=True) or {}).get("dir") == "up" else 1
    with _lock:
        items = load()
        idx = next((n for n, i in enumerate(items) if i["id"] == item_id), None)
        if idx is None:
            abort(404)
        j = idx + step
        if 0 <= j < len(items):
            items[idx], items[j] = items[j], items[idx]
            save(items)
    return jsonify(ok=True)

@app.delete("/api/portfolio/<item_id>")
@admin_required
def delete_item(item_id: str):
    with _lock:
        items = load()
        item = next((i for i in items if i["id"] == item_id), None)
        if not item:
            abort(404)
        delete_image(item.get("image"))
        save([i for i in items if i["id"] != item_id])
    return jsonify(ok=True)

@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
@app.errorhandler(429)
@app.errorhandler(503)
def err(e):
    if request.path.startswith("/api/"):
        return jsonify(error=getattr(e, "description", "error")), e.code
    return e

@app.get("/")
def index():
    return send_from_directory(DIST, "index.html")

@app.get("/admin")
def admin_page():
    resp = send_from_directory(DIST, "admin.html")
    resp.headers["X-Robots-Tag"] = "noindex"
    return resp

@app.get("/uploads/<path:name>")
def uploads(name: str):
    resp = send_from_directory(UPLOADS, name)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp

if __name__ == "__main__":
    if not ADMIN_PASSWORD:
        print("⚠  ADMIN_PASSWORD isn't set, so the admin login is disabled.")
    port = int(os.environ.get("PORT", "5173"))
    print(f"formulas portfolio → http://localhost:{port}  (admin: /admin)")
    app.run(host="0.0.0.0", port=port, debug=False)
