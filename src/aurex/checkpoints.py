"""Native LangGraph SQLite persistence for the read-only AUREX candidate.

No external actions, model access or commercial authority are granted.
The checkpoint database is local trusted application state, never imported
from a remote source. It is separate from the scanner database.
"""
from contextlib import contextmanager, closing
from pathlib import Path
import os
import sqlite3
from importlib.metadata import version

from .core import Store, Denied, check_state_path

# Must be set before importing LangGraph. The explicit serializer below
# also restricts reconstruction if a caller imported the framework earlier.
os.environ["LANGGRAPH_STRICT_MSGPACK"] = "true"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

APP_ID = 0x41555258
SCHEMA = "aurex-langgraph-v1"
SAVER_VERSION = "3.2.0"
TABLES = {"aurex_graph_identity", "checkpoints", "writes"}

def _check_identity(conn, scanner_path, new):
    conn.execute("PRAGMA trusted_schema=OFF")
    conn.execute("BEGIN IMMEDIATE")
    try:
        app_id = conn.execute("PRAGMA application_id").fetchone()[0]
        objects = conn.execute(
            "SELECT name,type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
        ).fetchall()
        tables = {name for name, kind in objects if kind == "table"}
        if new:
            if objects or app_id != 0:
                raise Denied("New checkpoint file is not empty")
            conn.execute("PRAGMA application_id=1096110680")
            conn.execute("CREATE TABLE aurex_graph_identity("
                         "id INTEGER PRIMARY KEY CHECK(id=1), schema_id TEXT NOT NULL,"
                         "scanner_path TEXT NOT NULL)")
            conn.execute("INSERT INTO aurex_graph_identity VALUES (1,?,?)",
                         (SCHEMA, scanner_path))
        else:
            if app_id != APP_ID or not tables <= TABLES or "aurex_graph_identity" not in tables:
                raise Denied("Foreign checkpoint database")
            if any(kind != "table" for _,kind in objects):
                raise Denied("Unexpected checkpoint schema objects")
            rows = conn.execute("SELECT schema_id,scanner_path FROM aurex_graph_identity WHERE id=1").fetchall()
            if rows != [(SCHEMA, scanner_path)]:
                raise Denied("Checkpoint identity or scanner binding mismatch")
        conn.commit()
    except Exception:
        conn.rollback()
        raise

@contextmanager
def checkpointed_graph(path, store: Store, assumptions: dict, **kwargs):
    """Yield a compiled, checkpointed graph; caller must use it inside the context.

    Only lightweight synchronous use is supported. A missing dependency or
    incompatible state is an error, never a fallback to volatile memory.
    """
    if type(store) is not Store or "checkpointer" in kwargs:
        raise Denied("Invalid checkpoint adapter arguments")
    from .workflow import build_graph
    with _checkpoint_saver(path, store) as saver:
        yield build_graph(store, assumptions, checkpointer=saver, **kwargs)


@contextmanager
def _checkpoint_saver(path, store):
    if type(store) is not Store:
        raise Denied("Invalid checkpoint store")
    if version("langgraph-checkpoint-sqlite") != SAVER_VERSION:
        raise Denied("Unqualified SQLite saver version")
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    path = Path(path).absolute()
    check_state_path(path)
    check_state_path(store.path)
    scanner_path = str(store.path.resolve(strict=True))
    if path.resolve() == store.path.resolve() or (
        path.exists() and path.samefile(store.path)
    ):
        raise Denied("Scanner database cannot be used as checkpoint")
    path.parent.mkdir(parents=True, exist_ok=True)
    check_state_path(path)
    try:
        with path.open("xb"):
            pass
        new = True
    except FileExistsError:
        new = False
    check_state_path(path)
    if not path.is_file() or (not new and path.stat().st_size == 0):
        raise Denied("Unowned empty or invalid checkpoint file")
    with closing(sqlite3.connect(path, timeout=10, check_same_thread=False)) as conn:
        try:
            _check_identity(conn, scanner_path, new)
        except sqlite3.DatabaseError:
            raise Denied("Invalid checkpoint database") from None
        serde = JsonPlusSerializer(pickle_fallback=False, allowed_json_modules=[],
                                   allowed_msgpack_modules=[])
        saver = SqliteSaver(conn, serde=serde)
        yield saver
