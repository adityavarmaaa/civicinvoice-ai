import json
import logging
import os
import tempfile
from hashlib import sha256

from database.store import audit, encode
from models.invoice import Correction, FIELDS, Invoice
from services import ai, documents
from services.duplicates import CLEAR, CONFIRMED, POTENTIAL, compare
from services.verification import now, verify

ACTIVE = ("APPROVED", "NEEDS_REVIEW", "PROCESSING", "RECEIVED")
TERMINAL = ("APPROVED", "REJECTED", "DUPLICATE")


class ReviewError(ValueError):
    pass


class Workflow:
    def __init__(self, store, cfg):
        self.store, self.cfg = store, cfg

    def ingest(self, name, data, progress=lambda *_: None):
        if self.cfg.demo_public:
            raise ReviewError("Public demo mode accepts only bundled synthetic samples.")
        return self._ingest(name, data, progress)

    def sample(self, path, progress=lambda *_: None):
        return self._ingest(path.name, path.read_bytes(), progress)

    def _ingest(self, name, data, progress):
        name = name.replace("\\", "/").split("/")[-1][:180]
        try:
            ext, digest = documents.validate_file(name, data, self.cfg)
        except documents.DocumentError:
            with self.store.connection(write=True) as conn:
                audit(conn, None, "Upload rejected", self.cfg.reviewer, {"reason": "File validation failed"})
            raise
        timestamp = now()
        with self.store.connection(write=True) as conn:
            original = conn.execute(
                "SELECT id,status FROM invoices WHERE document_hash=? ORDER BY id LIMIT 1", (digest,),
            ).fetchone()
            if original is not None:
                audit(conn, original["id"], "Duplicate detection", self.cfg.reviewer,
                      {"classification": CONFIRMED, "reason": "Exact SHA-256 repeat prevented", "hash": digest})
                return original["id"], True
            self._save_document(data, digest, ext)
            conn.execute("INSERT INTO documents(hash,extension) VALUES(?,?)", (digest, ext))
            invoice_id = conn.execute(
                "INSERT INTO invoices(filename,extension,document_hash,status,created_at,updated_at) VALUES(?,?,?,'RECEIVED',?,?)",
                (name, ext, digest, timestamp, timestamp),
            ).lastrowid
            audit(conn, invoice_id, "Upload", self.cfg.reviewer, {"status": "RECEIVED", "hash": digest})
            conn.execute("UPDATE invoices SET status='PROCESSING' WHERE id=?", (invoice_id,))
            audit(conn, invoice_id, "Processing", self.cfg.reviewer)
        progress(25, "Reading document pages")
        document = {}
        try:
            document = documents.extract(data, ext, self.cfg)
        except (RuntimeError, OSError, ValueError):
            logging.error("Invoice document processing failed for record %s", invoice_id)
            document = {"pages": [], "method": "Unavailable", "count": 0, "processed": 0, "failed_pages": [],
                        "empty_pages": [], "seconds": 0, "success": False}
        progress(60, "Extracting structured invoice fields")
        extraction, ai_error = Invoice(), None
        try:
            extraction = ai.extract(document["pages"], self.cfg)
        except ai.AIError as exc:
            ai_error = str(exc)
        source = "Manual entry" if ai_error else "Ollama"
        fields = {key: getattr(extraction, key).value for key in FIELDS}
        lines = [{key: field.value for key, field in line} for line in extraction.lines]
        progress(85, "Checking financial rules and duplicate risks")
        with self.store.connection(write=True) as conn:
            if self._load(conn, invoice_id)["status"] != "PROCESSING":
                return invoice_id, False
            conn.execute(
                "UPDATE invoices SET evidence=?,fields=?,document=?,source=?,ai_error=?,status='NEEDS_REVIEW',updated_at=? WHERE id=?",
                (extraction.model_dump_json(), encode(fields), encode(document), source, ai_error, now(), invoice_id),
            )
            self._write_lines(conn, invoice_id, lines)
            audit(conn, invoice_id, "Extraction" if not ai_error and document["success"] else "Extraction failure",
                  self.cfg.reviewer, {"source": source, "method": document["method"], "pages": document["count"],
                                      "failed_pages": document["failed_pages"], "manual_entry": bool(ai_error)})
            self._validate(conn, self._load(conn, invoice_id), lines, self.cfg.reviewer)
            self._matches(conn, self._load(conn, invoice_id), self.cfg.reviewer, record=True)
        progress(100, "Ready for human review")
        return invoice_id, False

    def _save_document(self, data, digest, ext):
        with tempfile.NamedTemporaryFile(dir=self.store.documents, suffix=".tmp", delete=False) as temp:
            temp_path = temp.name
            try:
                temp.write(data)
                temp.close()
                os.replace(temp_path, self.store.documents / f"{digest}.{ext}")
            finally:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)

    def _load(self, conn, invoice_id):
        row = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
        if row is None:
            raise ReviewError("Invoice was not found.")
        item = dict(row)
        for key in ("fields", "document", "evidence"):
            item[key] = json.loads(item[key])
        return item

    def _lines(self, conn, invoice_id):
        return [json.loads(row["values_json"]) for row in conn.execute(
            "SELECT values_json FROM line_items WHERE invoice_id=? ORDER BY position", (invoice_id,),
        )]

    def _write_lines(self, conn, invoice_id, lines):
        conn.execute("DELETE FROM line_items WHERE invoice_id=?", (invoice_id,))
        conn.executemany("INSERT INTO line_items(invoice_id,position,values_json) VALUES(?,?,?)",
                         [(invoice_id, index, encode(line)) for index, line in enumerate(lines)])

    def _validate(self, conn, item, lines, reviewer):
        rules = verify(item["fields"], lines, item["document"], self.cfg)
        conn.execute("INSERT INTO validation_results(invoice_id,event_revision,results) VALUES(?,?,?)",
                     (item["id"], item["revision"], encode([rule.model_dump() for rule in rules])))
        audit(conn, item["id"], "Validation", reviewer,
              {level: sum(rule.level == level for rule in rules) for level in ("PASS", "WARNING", "FAIL")})
        return rules

    def _matches(self, conn, item, reviewer, record=False):
        candidates = conn.execute(
            "SELECT id,fields,document_hash,status FROM invoices WHERE id<>? AND status IN (?,?,?,?) ORDER BY id",
            (item["id"], *ACTIVE),
        )
        matches = []
        keys = ("supplier", "number", "invoice_date", "currency", "total")
        for candidate in candidates:
            # The earlier pending submission is canonical. An approved record always wins.
            if candidate["id"] > item["id"] and candidate["status"] != "APPROVED":
                continue
            other = json.loads(candidate["fields"])
            label, details = compare(item["fields"], other, item["document_hash"], candidate["document_hash"])
            if label == CLEAR:
                continue
            details["comparison"] = {
                "current": {key: item["fields"].get(key) for key in keys},
                "matched": {key: other.get(key) for key in keys},
                "current_hash": item["document_hash"], "matched_hash": candidate["document_hash"],
                "matched_status": candidate["status"],
            }
            fingerprint = sha256(encode([[item["fields"].get(k), other.get(k)] for k in keys]).encode()).hexdigest()
            inserted = conn.execute(
                "INSERT OR IGNORE INTO duplicate_matches(invoice_id,matched_id,fingerprint,classification,details,created_at) VALUES(?,?,?,?,?,?)",
                (item["id"], candidate["id"], fingerprint, label, encode(details), now()),
            ).rowcount
            match = dict(conn.execute(
                """SELECT m.*,d.decision,d.reviewer,d.reason FROM duplicate_matches m
                   LEFT JOIN duplicate_decisions d ON d.match_id=m.id
                   WHERE m.invoice_id=? AND m.matched_id=? AND m.fingerprint=?""",
                (item["id"], candidate["id"], fingerprint),
            ).fetchone())
            match.update(details=details, other_fields=other, other_hash=candidate["document_hash"],
                         other_status=candidate["status"])
            matches.append(match)
            record |= bool(inserted)
        if record:
            audit(conn, item["id"], "Duplicate detection", reviewer,
                  {"match_record_ids": [m["id"] for m in matches],
                   "matched_invoice_ids": [m["matched_id"] for m in matches],
                   "classification": CONFIRMED if any(m["classification"] == CONFIRMED for m in matches)
                   else POTENTIAL if matches else CLEAR})
        return matches

    def _reviewable(self, conn, invoice_id, revision=None):
        item = self._load(conn, invoice_id)
        if item["status"] != "NEEDS_REVIEW":
            raise ReviewError("Only invoices awaiting review can be changed.")
        if revision is not None and revision != item["revision"]:
            raise ReviewError("This invoice changed. Reload it before repeating the action.")
        return item

    def _identity(self, reviewer):
        reviewer = (reviewer or self.cfg.reviewer).strip()
        if not reviewer or len(reviewer) > 100:
            raise ReviewError("A reviewer name of 1–100 characters is required.")
        return reviewer

    def _reason(self, reason):
        reason = reason.strip()
        if not reason or len(reason) > 2000:
            raise ReviewError("Enter a reason of 1–2,000 characters.")
        return reason

    def detail(self, invoice_id):
        with self.store.connection(write=True) as conn:
            item = self._load(conn, invoice_id)
            item["lines"] = self._lines(conn, invoice_id)
            latest = conn.execute("SELECT results FROM validation_results WHERE invoice_id=? ORDER BY id DESC LIMIT 1",
                                  (invoice_id,)).fetchone()
            item["rules"] = json.loads(latest["results"]) if latest else []
            item["matches"] = self._matches(conn, item, self.cfg.reviewer) if item["status"] == "NEEDS_REVIEW" else []
            return item

    def correct(self, invoice_id, revision, fields, lines, reviewer):
        correction = Correction(fields=fields, lines=lines)
        reviewer = self._identity(reviewer)
        with self.store.connection(write=True) as conn:
            item = self._reviewable(conn, invoice_id, revision)
            changed = [key for key in FIELDS if fields[key] != item["fields"][key]]
            lines_changed = self._lines(conn, invoice_id) != correction.lines
            if changed or lines_changed:
                conn.execute("UPDATE invoices SET fields=?,revision=revision+1,updated_at=? WHERE id=?",
                             (encode(correction.fields), now(), invoice_id))
                self._write_lines(conn, invoice_id, correction.lines)
                audit(conn, invoice_id, "Field correction", reviewer, {"fields": changed, "line_items": lines_changed})
            self._validate(conn, self._load(conn, invoice_id), correction.lines, reviewer)
            self._matches(conn, self._load(conn, invoice_id), reviewer, record=True)

    def revalidate(self, invoice_id, reviewer):
        with self.store.connection(write=True) as conn:
            item = self._reviewable(conn, invoice_id)
            reviewer = self._identity(reviewer)
            self._validate(conn, item, self._lines(conn, invoice_id), reviewer)
            self._matches(conn, item, reviewer, record=True)

    def decide(self, invoice_id, match_id, decision, reviewer, reason):
        reviewer, reason = self._identity(reviewer), self._reason(reason)
        if decision not in ("duplicate", "different"):
            raise ReviewError("Select a duplicate decision.")
        with self.store.connection(write=True) as conn:
            item = self._reviewable(conn, invoice_id)
            match = next((m for m in self._matches(conn, item, reviewer) if m["id"] == match_id), None)
            if match is None or match["decision"]:
                raise ReviewError("The match is stale or already reviewed.")
            if decision == "different" and match["classification"] == CONFIRMED:
                raise ReviewError("Correct the supplier or invoice number before clearing a confirmed identity match.")
            conn.execute("INSERT INTO duplicate_decisions(match_id,decision,reviewer,reason,created_at) VALUES(?,?,?,?,?)",
                         (match_id, decision, reviewer, reason, now()))
            audit(conn, invoice_id, "Duplicate decision", reviewer,
                  {"match": match_id, "decision": decision, "reason": reason})
            if decision == "duplicate":
                self._finish(conn, item, "DUPLICATE", reviewer)

    def _finish(self, conn, item, status, reviewer, reason=None):
        conn.execute("UPDATE invoices SET status=?,revision=revision+1,updated_at=? WHERE id=?",
                     (status, now(), item["id"]))
        audit(conn, item["id"], {"APPROVED": "Approval", "REJECTED": "Rejection", "DUPLICATE": "Confirmed duplicate"}[status],
              reviewer, {"reason": reason} if reason else None)

    def approve(self, invoice_id, revision, reviewer, verified, acknowledged, reason=""):
        reviewer = self._identity(reviewer)
        with self.store.connection(write=True) as conn:
            item = self._reviewable(conn, invoice_id, revision)
            if not verified:
                raise ReviewError("Confirm that you verified the saved values against the original.")
            matches = self._matches(conn, item, reviewer)
            if any(m["classification"] == CONFIRMED or m["decision"] != "different" for m in matches):
                raise ReviewError("Resolve the duplicate matches before approving.")
            prior_processing = conn.execute(
                "SELECT 1 FROM invoices WHERE id<? AND status IN ('RECEIVED','PROCESSING') LIMIT 1", (invoice_id,),
            ).fetchone()
            if prior_processing:
                raise ReviewError("An earlier submission is still processing. Retry once it is ready for duplicate comparison.")
            rules = self._validate(conn, item, self._lines(conn, invoice_id), reviewer)
            if any(rule.level == "FAIL" for rule in rules):
                raise ReviewError("Correct all critical validation failures before approving.")
            warnings = [rule.id for rule in rules if rule.level == "WARNING"]
            if warnings:
                if not acknowledged:
                    raise ReviewError("Explicitly acknowledge the validation warnings.")
                if self.cfg.allow_override:
                    reason = self._reason(reason)
                    audit(conn, invoice_id, "Override", reviewer, {"rules": warnings, "reason": reason})
                elif self.cfg.require_warning_override:
                    raise ReviewError("Warnings block approval under the current policy. Resolve the warnings or configure warning overrides.")
                else:
                    audit(conn, invoice_id, "Warnings acknowledged", reviewer, {"rules": warnings})
            self._finish(conn, item, "APPROVED", reviewer)

    def reject(self, invoice_id, revision, reviewer, reason):
        with self.store.connection(write=True) as conn:
            item = self._reviewable(conn, invoice_id, revision)
            self._finish(conn, item, "REJECTED", self._identity(reviewer), self._reason(reason))

    def comment(self, invoice_id, reviewer, comment):
        reviewer, comment = self._identity(reviewer), self._reason(comment)
        with self.store.connection(write=True) as conn:
            self._load(conn, invoice_id)
            conn.execute("INSERT INTO review_comments(invoice_id,reviewer,comment,created_at) VALUES(?,?,?,?)",
                         (invoice_id, reviewer, comment, now()))
            audit(conn, invoice_id, "Comment", reviewer)

    def recover(self, invoice_id, reviewer, reason):
        reviewer, reason = self._identity(reviewer), self._reason(reason)
        with self.store.connection(write=True) as conn:
            item = self._load(conn, invoice_id)
            if item["status"] != "PROCESSING":
                raise ReviewError("Only interrupted processing can be recovered.")
            fields = {key: None for key in FIELDS}
            document = {"pages": [{"number": 1, "text": "", "method": "Unprocessed", "confidence": None,
                                   "error": "Processing was interrupted. Check the original."}]}
            conn.execute("UPDATE invoices SET fields=?,document=?,ai_error=?,status='NEEDS_REVIEW',revision=revision+1,updated_at=? WHERE id=?",
                         (encode(fields), encode(document), "Processing was interrupted. Enter fields manually.", now(), invoice_id))
            audit(conn, invoice_id, "Extraction failure", reviewer, {"reason": reason})
            self._validate(conn, self._load(conn, invoice_id), [], reviewer)
