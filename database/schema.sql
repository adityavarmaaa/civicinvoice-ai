CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY, filename TEXT NOT NULL, extension TEXT NOT NULL,
    document_hash TEXT NOT NULL UNIQUE REFERENCES documents(hash) CHECK(length(document_hash)=64), status TEXT NOT NULL
    CHECK(status IN ('RECEIVED','PROCESSING','NEEDS_REVIEW','APPROVED','REJECTED','DUPLICATE')),
    source TEXT NOT NULL DEFAULT 'Manual entry', evidence TEXT NOT NULL DEFAULT '{}',
    fields TEXT NOT NULL DEFAULT '{}', document TEXT NOT NULL DEFAULT '{}', ai_error TEXT,
    revision INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    hash TEXT PRIMARY KEY CHECK(length(hash)=64), extension TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS invoices_status ON invoices(status);
CREATE TABLE IF NOT EXISTS line_items (
    invoice_id INTEGER REFERENCES invoices(id), position INTEGER NOT NULL,
    values_json TEXT NOT NULL, PRIMARY KEY(invoice_id, position)
);
CREATE TABLE IF NOT EXISTS validation_results (
    id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    event_revision INTEGER NOT NULL, results TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS validations_invoice ON validation_results(invoice_id,id);
CREATE TABLE IF NOT EXISTS duplicate_matches (
    id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    matched_id INTEGER NOT NULL REFERENCES invoices(id), fingerprint TEXT NOT NULL,
    classification TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL,
    CHECK(invoice_id <> matched_id), UNIQUE(invoice_id, matched_id, fingerprint)
);
CREATE TABLE IF NOT EXISTS duplicate_decisions (
    id INTEGER PRIMARY KEY, match_id INTEGER NOT NULL REFERENCES duplicate_matches(id),
    decision TEXT NOT NULL CHECK(decision IN ('duplicate','different')),
    reviewer TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(match_id)
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY, invoice_id INTEGER REFERENCES invoices(id),
    event TEXT NOT NULL, reviewer TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_invoice ON audit_events(invoice_id,id);
CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS review_comments (
    id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    reviewer TEXT NOT NULL, comment TEXT NOT NULL, created_at TEXT NOT NULL
);
PRAGMA user_version=1;
