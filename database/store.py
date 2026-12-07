import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class Store:
    def __init__(self, storage):
        self.storage = Path(storage).resolve()
        self.documents = self.storage / "documents"
        self.documents.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.storage / "civic_invoice.sqlite3"

    @contextmanager
    def connection(self, write=False):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self):
        with self.connection() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                conn.execute("PRAGMA journal_mode=WAL")
                sql = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
                conn.executescript("BEGIN IMMEDIATE;\n" + sql + "\nCOMMIT;")
            elif version != 1:
                raise RuntimeError("Unsupported invoice database schema version.")

    def rows(self, query, args=()):
        with self.connection() as conn:
            return [dict(row) for row in conn.execute(query, args)]


def audit(conn, invoice_id, event, reviewer, details=None):
    from services.verification import now
    conn.execute(
        "INSERT INTO audit_events(invoice_id,event,reviewer,details,created_at) VALUES(?,?,?,?,?)",
        (invoice_id, event, reviewer, encode(details or {}), now()),
    )
