"""Durable speculative hypotheses and deterministic, advisory prioritisation."""
from contextlib import contextmanager, closing
from pathlib import Path
import hashlib
import json
import sqlite3
import unicodedata

from .core import Denied, check_state_path

WEIGHTS={"potential_return":25,"low_effort":20,"speed":20,"automation":15,"capability":10,"evidence":10}
ORIGINS=frozenset(("owner","sentinel","research","experiment"))
MAX_ROWS=1000
APP_ID=0x41555248
SCHEMA="aurex-hypotheses-v1"
SCHEMAS={
    "aurex_hypothesis_identity":"CREATE TABLE aurex_hypothesis_identity (id INTEGER PRIMARY KEY CHECK(id=1), name TEXT NOT NULL)",
    "hypotheses":"CREATE TABLE hypotheses (id TEXT PRIMARY KEY, title TEXT NOT NULL, method TEXT, origin TEXT NOT NULL, upfront_cents INTEGER, scores TEXT NOT NULL)"
}

def text(value,maximum):
    if type(value) is not str or len(value)>maximum or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError("Invalid hypothesis text")
    normalized=" ".join(unicodedata.normalize("NFKC",value).split())
    if not normalized or len(normalized)>maximum:
        raise ValueError("Invalid hypothesis text")
    return normalized

def rank(scores):
    if type(scores) is not dict or not scores.keys()<=WEIGHTS.keys():
        raise ValueError("Unknown ranking criteria")
    values={}
    for name in WEIGHTS:
        value=scores.get(name)
        if value is not None and (type(value) is not int or not 0<=value<=100):
            raise ValueError("Score must be an integer from 0 to 100 or unknown")
        values[name]=value
    unknown=[name for name in WEIGHTS if values[name] is None]
    # Neutral estimate for unknown feasibility/return, zero evidence bonus until assessed.
    score=sum(weight*(values[name] if values[name] is not None else (0 if name=="evidence" else 50))
              for name,weight in WEIGHTS.items())
    return {"scores":values,"unknown":unknown,"priority":score,"priority_scale":10000,
            "ranking_basis":"unverified_estimates"}

def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)

def _record(title,method,origin,upfront_cents,scores):
    title=text(title,240)
    if method is not None:method=text(method,500)
    if type(origin) is not str or origin not in ORIGINS:
        raise ValueError("Unknown hypothesis origin")
    if upfront_cents is not None and (type(upfront_cents) is not int or not 0<=upfront_cents<=100_000_000):
        raise ValueError("Invalid cost estimate")
    ranking=rank(scores)
    ident=hashlib.sha256(title.casefold().encode("utf-8")).hexdigest()
    return {"id":ident,"title":title,"method":method,"origin":origin,"upfront_cents":upfront_cents,
            **ranking,"maturity":"L0","commercial_evidence":"unverified","executable":False,
            "actual_profit_cents":None}

class Registry:
    """AUREX-owned local database. No model, provider, payment or action authority."""
    def __init__(self,path):
        self.path=Path(path).absolute()
        check_state_path(self.path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        check_state_path(self.path)
        try:
            with self.path.open("xb"):pass
            new=True
        except FileExistsError:
            new=False
        check_state_path(self.path)
        if not self.path.is_file() or (not new and self.path.stat().st_size==0):
            raise Denied("Unowned empty or invalid hypothesis database")
        try:
            with closing(sqlite3.connect(self.path,timeout=10)) as conn:
                conn.execute("PRAGMA trusted_schema=OFF")
                conn.execute("BEGIN IMMEDIATE")
                if new:
                    objects=conn.execute("SELECT name FROM sqlite_master").fetchall()
                    if objects or conn.execute("PRAGMA application_id").fetchone()[0]!=0:
                        raise Denied("New hypothesis database not empty")
                    conn.execute("PRAGMA application_id="+str(APP_ID))
                    for sql in SCHEMAS.values():conn.execute(sql)
                    conn.execute("INSERT INTO aurex_hypothesis_identity VALUES (1,?)",(SCHEMA,))
                self._identity(conn)
                conn.commit()
        except sqlite3.DatabaseError:
            raise Denied("Invalid hypothesis database") from None

    @staticmethod
    def _identity(conn):
        rows=conn.execute("SELECT name,type,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
        if (conn.execute("PRAGMA application_id").fetchone()[0]!=APP_ID or
                len(rows)!=len(SCHEMAS) or
                any(kind!="table" or SCHEMAS.get(name)!=sql for name,kind,sql in rows)):
            raise Denied("Foreign or changed hypothesis schema")
        if conn.execute("SELECT id,name FROM aurex_hypothesis_identity").fetchall()!=[(1,SCHEMA)]:
            raise Denied("Hypothesis database identity mismatch")

    @contextmanager
    def _db(self):
        check_state_path(self.path)
        if not self.path.is_file() or self.path.stat().st_size==0:
            raise Denied("Hypothesis database unavailable")
        try:
            with closing(sqlite3.connect(self.path,timeout=10)) as conn:
                conn.execute("PRAGMA trusted_schema=OFF")
                conn.execute("BEGIN IMMEDIATE")
                self._identity(conn)
                yield conn
                conn.commit()
        except sqlite3.DatabaseError:
            raise Denied("Hypothesis database operation failed") from None

    @staticmethod
    def _decode(row):
        ident,title,method,origin,cost,encoded=row
        try:
            if type(encoded) is not str or len(encoded)>2048:
                raise ValueError("Invalid stored scores")
            value=_record(title,method,origin,cost,json.loads(encoded))
            if (value["id"]!=ident or value["title"]!=title or value["method"]!=method or
                    _canonical(value["scores"])!=encoded):
                raise ValueError("Stored hypothesis identity changed")
            return value
        except (ValueError,TypeError,RecursionError):
            raise Denied("Stored hypothesis invalid") from None

    def add(self,title,*,method=None,origin="owner",upfront_cents=None,scores=None):
        value=_record(title,method,origin,upfront_cents,{} if scores is None else scores)
        with self._db() as conn:
            row=conn.execute("SELECT * FROM hypotheses WHERE id=?",(value["id"],)).fetchone()
            if row is not None:
                return {**self._decode(row),"created":False}
            if conn.execute("SELECT count(*) FROM hypotheses").fetchone()[0]>=MAX_ROWS:
                raise Denied("Hypothesis backlog full")
            conn.execute("INSERT INTO hypotheses VALUES (?,?,?,?,?,?)",
                (value["id"],value["title"],value["method"],value["origin"],
                 value["upfront_cents"],_canonical(value["scores"])))
        return {**value,"created":True}

    def ranked(self,*,limit=100):
        if type(limit) is not int or not 1<=limit<=MAX_ROWS:
            raise ValueError("Invalid hypothesis result limit")
        with self._db() as conn:
            rows=conn.execute("SELECT * FROM hypotheses LIMIT ?",(MAX_ROWS+1,)).fetchall()
            if len(rows)>MAX_ROWS:
                raise Denied("Hypothesis backlog exceeds bound")
            records=[self._decode(row) for row in rows]
        records.sort(key=lambda row:(-row["priority"],row["id"]))
        return records[:limit]
