"""Windows-only synthetic authenticated session fixture. No browser or live adapter."""
from contextlib import closing, contextmanager
import hashlib
from importlib.metadata import version
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time

import httpx
import win32crypt

from .core import Denied, check_state_path

ORIGIN = "https://fixture.invalid"
TTL = 60
MAX_READS = 3
_APP = 0x41554658
_SCHEMA = """CREATE TABLE sessions (
    account TEXT PRIMARY KEY, state TEXT NOT NULL, nonce TEXT NOT NULL,
    issued INTEGER NOT NULL, updated INTEGER NOT NULL, remaining INTEGER NOT NULL,
    blob BLOB)"""
_LOCK = threading.Lock()
_NO_UI = 1


def _account(name):
    if type(name) is not str or name not in ("alpha", "beta"):
        raise ValueError("Synthetic account reference required")
    return name


def _entropy(account):
    return ("AUREX.fixture.v1|" + ORIGIN + "|" + _account(account)).encode()


def _seal(account, raw):
    return win32crypt.CryptProtectData(raw, "AUREX.fixture.v1", _entropy(account),
                                       None, None, _NO_UI)


def _open(account, blob):
    if type(blob) is not bytes or not 32 <= len(blob) <= 4096:
        raise Denied("Invalid protected state")
    try:
        desc, raw = win32crypt.CryptUnprotectData(blob, _entropy(account), None, None, _NO_UI)
        if desc == "AUREX.fixture.v1" and re.fullmatch(b"[a-f0-9]{64}", raw):
            return raw
    except Exception:
        pass
    raise Denied("Invalid protected state")


def validate(request):
    if ((request.method, str(request.url)) not in (
            ("POST", ORIGIN + "/enroll"), ("GET", ORIGIN + "/inbox"))
            or request.headers.get("host") != "fixture.invalid"
            or request.content or "authorization" in request.headers):
        raise Denied("Outside fixture scope")


class Site:
    """In-memory synthetic issuer. It accepts no supplied credentials."""
    def __init__(self):
        self.calls = 0
        self.mode = "ok"
        self._sessions = {}

    def handle(self, request):
        validate(request)
        account = _account(request.headers["x-fixture"])
        self.calls += 1
        if request.method == "POST":
            raw = secrets.token_hex(32)
            self._sessions[account] = (hashlib.sha256(raw.encode()).digest(), int(time.time()))
            return httpx.Response(204, headers={"Set-Cookie":
                "fixture=" + raw + "; Path=/; Secure; HttpOnly; SameSite=Strict"})
        cookie = request.headers.get("cookie", "")
        active = self._sessions.get(account)
        if (not active or not re.fullmatch("fixture=[a-f0-9]{64}", cookie)
                or not secrets.compare_digest(active[0], hashlib.sha256(cookie[8:].encode()).digest())
                or not 0 <= int(time.time())-active[1] < TTL):
            return httpx.Response(401)
        if self.mode == "redirect":
            return httpx.Response(302, headers={"Location": "https://blocked.invalid/"})
        if self.mode == "oversize":
            return httpx.Response(200, content=b"x"*1025)
        if self.mode == "changed":
            return httpx.Response(200, json={"unexpected": "redact"})
        if self.mode != "ok":
            return httpx.Response({"challenge": 428, "denied": 403, "expired": 401}[self.mode])
        return httpx.Response(200, json={"count": 2 if account == "alpha" else 1})


class Fixture:
    def __init__(self, root, site):
        if type(site) is not Site or version("pywin32") != "312" or version("httpx") != "0.28.1":
            raise Denied("Unsupported fixture environment")
        self.site = site
        self.path = Path(root).absolute() / "aurex-synthetic-web.sqlite"
        check_state_path(self.path)
        with _LOCK:
            try:
                with self.path.open("xb"):
                    pass
                new = True
            except FileExistsError:
                new = False
            with self._db(new):
                pass

    @contextmanager
    def _db(self, new=False):
        check_state_path(self.path)
        try:
            with closing(sqlite3.connect(self.path.as_uri()+"?mode=rw", uri=True, timeout=2)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA secure_delete=ON")
                db.execute("BEGIN IMMEDIATE")
                if new:
                    if db.execute("SELECT 1 FROM sqlite_master").fetchone():
                        raise Denied("Unexpected state")
                    db.execute(f"PRAGMA application_id={_APP}")
                    db.execute(_SCHEMA)
                if (db.execute("PRAGMA application_id").fetchone()[0] != _APP
                        or [r[0] for r in db.execute(
                            "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")] != [_SCHEMA]):
                    raise Denied("Wrong fixture database")
                yield db
                db.commit()
        except sqlite3.DatabaseError:
            raise Denied("Fixture state unavailable") from None

    def enroll(self, account):
        return self._run(_account(account), True)

    def read(self, account):
        return self._run(_account(account), False)

    def reset(self, account):
        with _LOCK, self._db() as db:
            db.execute("DELETE FROM sessions WHERE account=?", (_account(account),))
            self.site._sessions.pop(account, None)

    def _run(self, account, enroll):
        with _LOCK:
            nonce = secrets.token_hex(16)
            now = int(time.time())
            raw = None
            unavailable = False
            with self._db() as db:
                row = db.execute("SELECT * FROM sessions WHERE account=?", (account,)).fetchone()
                if enroll:
                    if row:
                        raise Denied("Explicit reset required")
                    db.execute("INSERT INTO sessions VALUES (?,'pending',?,?,?,?,NULL)",
                               (account, nonce, now, now, MAX_READS))
                else:
                    if not row or row["state"] != "ready":
                        raise Denied("Session unavailable")
                    if (not 1 <= row["remaining"] <= MAX_READS
                            or not row["issued"] <= row["updated"] <= now < row["issued"]+TTL):
                        unavailable = True
                    else:
                        try:
                            raw = _open(account, row["blob"])
                        except Denied:
                            unavailable = True
                    if unavailable:
                        db.execute("UPDATE sessions SET state='stopped',blob=NULL WHERE account=?", (account,))
                        self.site._sessions.pop(account, None)
                    else:
                        db.execute("""UPDATE sessions SET state='pending', nonce=?, updated=?,
                                   remaining=remaining-1 WHERE account=?""", (nonce, now, account))
            if unavailable:
                raise Denied("Session unavailable")
            # Commit the pending state before any dispatch. A crash cannot trigger replay.
            try:
                result, blob = self._exchange(account, raw)
                end = int(time.time())
                if not now <= end < (now if enroll else row["issued"])+TTL:
                    result, blob = {"status": "stopped", "reason": "expired"}, None
            except Exception:
                result, blob = {"status": "stopped", "reason": "interrupted"}, None
            with self._db() as db:
                state = "stopped" if result["status"] == "stopped" else "ready"
                if state == "stopped":
                    self.site._sessions.pop(account, None)
                elif not enroll:
                    blob = row["blob"]
                changed = db.execute("""UPDATE sessions SET state=?,blob=? WHERE account=?
                                     AND nonce=? AND state='pending'""", (state, blob, account, nonce))
                if changed.rowcount != 1:
                    raise Denied("Fixture reservation lost")
            return result

    def _exchange(self, account, raw):
        headers = {"X-Fixture": account}
        method, path = "POST", "/enroll"
        if raw is not None:
            method, path = "GET", "/inbox"
            headers["Cookie"] = "fixture=" + raw.decode("ascii")
        with httpx.Client(transport=httpx.MockTransport(self.site.handle),
                          trust_env=False, follow_redirects=False, timeout=2) as client:
            req = client.build_request(method, ORIGIN+path, headers=headers)
            validate(req)
            response = client.send(req)
            code = response.status_code
            if len(response.content) > 1024:
                reason = "oversize"
            elif raw is None and code == 204:
                token = response.cookies.get("fixture", "")
                if not re.fullmatch("[a-f0-9]{64}", token):
                    raise Denied("Invalid fixture enrollment")
                return {"status": "ready"}, _seal(account, token.encode("ascii"))
            elif raw is not None and code == 200:
                data = response.json()
                if (type(data) is dict and data.keys() == {"count"} and type(data["count"]) is int
                        and 0 <= data["count"] <= 100):
                    return {"status": "ok", "count": data["count"]}, None
                reason = "changed"
            else:
                reason = "redirect" if 300 <= code < 400 else {
                    401: "expired", 403: "denied", 428: "challenge"}.get(code, "changed")
            return {"status": "stopped", "reason": reason}, None
