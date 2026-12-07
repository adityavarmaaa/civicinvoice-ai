import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from shutil import which

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from pydantic import ValidationError

from config.settings import VERSION
from models.invoice import FIELDS, LINE_FIELDS, number
from services import ai, documents
from services.workflow import ReviewError

STATUS = {
    "RECEIVED": "Received", "PROCESSING": "Processing", "NEEDS_REVIEW": "Needs review",
    "APPROVED": "Approved", "REJECTED": "Rejected", "DUPLICATE": "Duplicate",
}
COLORS = ["#d5e3ef", "#83a3bb", "#d89943", "#138076", "#9d4658", "#5c567d"]
SAMPLES = Path(__file__).resolve().parents[1] / "sample_invoices"


def inline_text(value):
    """Keep invoice and reviewer text inert in Markdown-capable widgets."""
    punctuation = r"([\\`*_{}\[\]()#+.!|<>~])"
    return re.sub(punctuation, r"\\\1", str(value).replace("\r", " ").replace("\n", " "))


def heading(title, description):
    st.title(title)
    st.caption(description)


def navigate(page, invoice=None):
    st.session_state.page = page
    if invoice is not None:
        st.session_state.invoice_choice = invoice


def notify(kind, message):
    st.session_state.notice = (kind, message)


def attempt(action, message):
    try:
        action()
    except (ReviewError, documents.DocumentError, OSError, sqlite3.Error, ValidationError) as error:
        st.error(str(error) if isinstance(error, (ReviewError, documents.DocumentError)) else
                 "The action could not be saved. Check field lengths, storage and database availability.")
    else:
        notify("success", message)
        st.rerun()


def all_invoices(workflow):
    rows = workflow.store.rows("SELECT id,filename,status,fields,updated_at FROM invoices ORDER BY id DESC")
    for row in rows:
        row["fields"] = json.loads(row["fields"])
    return rows


def risks(workflow):
    return workflow.store.rows("""
        SELECT m.*,i.status AS invoice_status,i.fields AS fields,i.document_hash AS document_hash,
               j.status AS matched_status,j.fields AS other_fields,j.document_hash AS other_hash,
               d.decision,d.reviewer,d.reason
        FROM duplicate_matches m JOIN invoices i ON i.id=m.invoice_id
        JOIN invoices j ON j.id=m.matched_id LEFT JOIN duplicate_decisions d ON d.match_id=m.id
        ORDER BY m.id DESC
    """)


def current_risks(workflow):
    # Recompute pending comparisons because a counterparty may have changed since detection.
    ids = workflow.store.rows("SELECT id FROM invoices WHERE status='NEEDS_REVIEW'")
    return [match for row in ids for match in workflow.detail(row["id"])["matches"] if not match["decision"]]


def amounts(rows):
    totals = defaultdict(int)
    for row in rows:
        value = number(row["fields"].get("total"))
        if value is not None:
            totals[row["fields"].get("currency") or "Unspecified"] += value
    return " · ".join(f"{currency} {total:,.2f}" for currency, total in sorted(totals.items())) or "—"


def financial_signals(workflow):
    rows = workflow.store.rows("""
        SELECT invoice_id, results FROM validation_results
        WHERE id IN (SELECT MAX(id) FROM validation_results GROUP BY invoice_id)
    """)
    labels = {}
    for row in rows:
        levels = {rule["level"] for rule in json.loads(row["results"])}
        labels[row["invoice_id"]] = "Critical failure" if "FAIL" in levels else "Warning" if "WARNING" in levels else "Passed"
    return labels


def present(rows, signals=None, financial=None):
    return [{
        "ID": row["id"], "Invoice number": row["fields"].get("number"), "Supplier": row["fields"].get("supplier"),
        "Invoice date": row["fields"].get("invoice_date"), "Due date": row["fields"].get("due_date"),
        "Currency": row["fields"].get("currency"),
        "Amount": format(value, "f") if (value := number(row["fields"].get("total"))) is not None else None,
        "Status": STATUS[row["status"]],
        "Financial checks": (financial or {}).get(row["id"], "—"),
        "Duplicate risk": (signals or {}).get(row["id"], "—"),
    } for row in rows]


def audit_table(workflow, limit=200, invoice_id=None, offset=0):
    if invoice_id is None:
        query, args = "SELECT * FROM audit_events ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
    else:
        query, args = "SELECT * FROM audit_events WHERE invoice_id=? ORDER BY id DESC LIMIT ? OFFSET ?", (invoice_id, limit, offset)
    rows = workflow.store.rows(query, args)
    if not rows:
        st.info("No audit events in this view.")
        return
    st.dataframe([{"UTC time": row["created_at"], "Event": row["event"], "Invoice": row["invoice_id"],
                   "Reviewer": row["reviewer"], "Details": row["details"]} for row in rows], hide_index=True)


def overview(workflow):
    st.markdown("""<div class="civic-hero">
    <h1>CivicInvoice AI</h1><p>Intelligent Invoice Processing. Verified Before Approval.</p></div>""",
                unsafe_allow_html=True)
    st.button("Upload invoice", type="primary", on_click=navigate, args=("Upload Invoice",))
    rows = all_invoices(workflow)
    counts = Counter(row["status"] for row in rows)
    pending = {"RECEIVED", "PROCESSING", "NEEDS_REVIEW"}
    matches = current_risks(workflow)
    financial = financial_signals(workflow)
    blocked = sum(r["status"] in pending and financial.get(r["id"]) == "Critical failure" for r in rows)
    repeats = workflow.store.rows("""SELECT COUNT(*) AS n FROM audit_events
         WHERE event='Duplicate detection' AND json_extract(details,'$.reason')='Exact SHA-256 repeat prevented'""")[0]["n"]
    metrics = [
        ("Total invoices received", len(rows)), ("Pending review", sum(counts[state] for state in pending)),
        ("Approved invoices", counts["APPROVED"]), ("Rejected invoices", counts["REJECTED"]),
        ("Confirmed duplicates", counts["DUPLICATE"] + repeats + len({m["invoice_id"] for m in matches if m["classification"].startswith("CONFIRMED")})),
        ("Potential duplicates", len({m["invoice_id"] for m in matches if m["classification"].startswith("POTENTIAL")})),
        ("Total invoice value", amounts(rows)),
        ("Amount requiring review", amounts([r for r in rows if r["status"] in pending])),
    ]
    for start in (0, 4):
        for column, (label, value) in zip(st.columns(4), metrics[start:start + 4]):
            column.metric(label, value)
    st.caption("Totals include saved amounts at every status, grouped by currency. Review amounts cover pending records. Exact-repeat attempts count as confirmed duplicates.")
    chart, summary = st.columns([1.65, 1])
    with chart:
        with st.container(border=True):
            st.subheader("Invoice status")
            if rows:
                figure = go.Figure(go.Bar(x=list(STATUS.values()), y=[counts[key] for key in STATUS],
                                          marker_color=COLORS, hovertemplate="%{x}: %{y}<extra></extra>"))
                figure.update_layout(height=250, margin=dict(l=12, r=12, t=10, b=12),
                                     yaxis=dict(rangemode="tozero", dtick=1), paper_bgcolor="rgba(0,0,0,0)",
                                     plot_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(figure, config={"displayModeBar": False})
            else:
                st.info("Upload your first invoice to populate the status chart.")
    with summary:
        with st.container(border=True):
            st.subheader("Risk summary")
            st.write(f"**{blocked}** pending invoices with critical failures")
            st.write(f"**{len(matches)}** unresolved matching pairs")
            st.write(f"**{repeats}** exact-repeat submissions prevented")
            st.button("Investigate duplicate risk", on_click=navigate, args=("Duplicate Detection",))
    st.subheader("Recent invoice activity")
    if rows:
        st.dataframe(present(rows[:8], financial=financial), hide_index=True)
    else:
        st.caption("No invoices have been submitted.")
    st.subheader("Recent audit events")
    audit_table(workflow, 5)


def upload(workflow):
    heading("Upload invoice", "Add a source document to the verification queue.")
    st.info("Source documents and extracted text are retained in this workspace. Use fictional invoices for demonstration.")
    st.caption("Supported currencies · INR and USD")
    cfg = workflow.cfg
    with st.container(border=True):
        st.subheader("Select document")
        upload_file = None
        if not cfg.demo_public:
            upload_file = st.file_uploader(f"PDF, PNG or JPEG · up to {cfg.max_mb} MB", type=["pdf", "png", "jpg", "jpeg"],
                                           max_upload_size=cfg.max_mb)
        choices = sorted(path for path in SAMPLES.iterdir() if path.suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg"))
        sample = st.selectbox("Or use a bundled synthetic sample", [None, *choices], format_func=lambda p: p.name if p else "Select a sample")
        selected = upload_file or sample
        if st.button("Process invoice", type="primary", disabled=selected is None):
            status = st.progress(0, text="Validating file")
            progress = lambda value, label: status.progress(value, text=label)
            try:
                if upload_file:
                    invoice_id, repeated = workflow.ingest(upload_file.name, upload_file.getvalue(), progress)
                else:
                    invoice_id, repeated = workflow.sample(sample, progress)
            except (ReviewError, documents.DocumentError, OSError, sqlite3.Error) as error:
                status.empty()
                st.error(str(error) if isinstance(error, (ReviewError, documents.DocumentError)) else
                         "Could not store the document. Check storage permissions and database availability.")
                return
            status.progress(100, text="Processing complete")
            st.session_state.latest_upload = invoice_id
            if repeated:
                st.warning("Confirmed exact duplicate. The existing invoice was retained and the repeat attempt was audited.")
            else:
                st.success(f"Invoice #{invoice_id} is ready for human review.")
        if invoice_id := st.session_state.get("latest_upload"):
            st.button("Open invoice review", on_click=navigate, args=("Invoice Review", invoice_id))


def preview_invoice(workflow, item):
    st.subheader("Original document")
    st.caption(f"{inline_text(item['filename'])} · {item['source']}")
    st.code(item["document_hash"], language=None, wrap_lines=True)
    metadata = item["document"]
    pages = metadata.get("pages", [])
    count = metadata.get("count", len(pages))
    if not count and item["extension"] == "pdf":
        try:
            import pymupdf
            with pymupdf.open(workflow.store.documents / f"{item['document_hash']}.pdf") as pdf:
                count = len(pdf)
        except (OSError, RuntimeError, ValueError):
            count = 0
    if metadata.get("method"):
        st.caption(f"{metadata['method']} · {metadata['processed']}/{count} pages processed · {metadata['seconds']} s")
    if metadata.get("failed_pages") or metadata.get("empty_pages"):
        st.warning(f"Failed pages {metadata['failed_pages']} · Empty pages {metadata['empty_pages']}")
    selected = st.selectbox("Page", list(range(1, max(1, count) + 1)), key=f"page_{item['id']}")
    path = workflow.store.documents / f"{item['document_hash']}.{item['extension']}"
    try:
        st.image(documents.preview(path, item["extension"], selected), width="stretch")
    except (OSError, RuntimeError, ValueError, IndexError):
        st.warning("Source preview is unavailable. Check the local document store.")
    with st.expander(f"Extracted text · page {selected}"):
        page = next((p for p in pages if p["number"] == selected), None)
        if page and page["error"]:
            st.warning(page["error"])
        if page and page["confidence"] is not None:
            st.caption(f"Tesseract mean word confidence {page['confidence']} / 100. This measures OCR recognition only.")
        text = page["text"] if page and page["text"] else "No text was extracted for this page."
        text = re.sub(r"(?im)^.*\b(?:bank account|account (?:no\.?|number)|sort code|routing number|iban|swift|bic)\b.*$",
                      "[Bank details hidden in text view]", text)
        st.text(text)


def field_editor(workflow, item, editable, reviewer):
    invoice_id = item["id"]
    token = f"{invoice_id}_{item['revision']}"
    fields = {}
    evidence = item["evidence"]
    methods = {page["number"]: page["method"] for page in item["document"].get("pages", [])}
    with st.form(f"fields_{token}"):
        columns = st.columns(2)
        for index, (key, label) in enumerate(FIELDS.items()):
            extracted = evidence.get(key, {})
            source = extracted.get("value")
            saved = item["fields"].get(key)
            page = extracted.get("page")
            with columns[index % 2]:
                fields[key] = st.text_input(label, saved or "", max_chars=2000, disabled=not editable,
                                            help="Review dates in YYYY-MM-DD and amounts as decimal numbers." if key in ("invoice_date", "due_date", "subtotal", "tax", "total") else None).strip() or None
                if source:
                    citation = f"page {page} · {methods[page]}" if page in methods else "page unavailable"
                    st.caption(f"Original {inline_text(source)} · {citation}")
                if saved and saved != source:
                    st.caption("Manually entered or corrected")
        st.markdown("#### Line items")
        frame = pd.DataFrame(item["lines"], columns=list(LINE_FIELDS), dtype="string")
        edited = st.data_editor(frame, column_config={key: st.column_config.TextColumn(label, max_chars=2000)
                                                      for key, label in LINE_FIELDS.items()},
                                num_rows="dynamic" if editable else "fixed", disabled=not editable, hide_index=True,
                                key=f"lines_{token}")
        submitted = st.form_submit_button("Save corrections", type="primary", disabled=not editable)
        if submitted:
            lines = [{key: str(v).strip() or None if pd.notna(v) else None for key, v in line.items()}
                     for line in edited.to_dict("records")]
            attempt(lambda: workflow.correct(invoice_id, item["revision"], fields, lines, reviewer),
                    "Corrections saved and financial and duplicate checks refreshed.")
    if evidence.get("lines"):
        with st.expander("Original extracted line values"):
            st.dataframe([{LINE_FIELDS[k]: f"{v['value'] or '—'} · p. {v['page'] or '—'}" for k, v in row.items()}
                          for row in evidence["lines"]], hide_index=True)


def match_card(match, fields, digest):
    details = match["details"]
    other = match["other_fields"]
    st.markdown(f"**Invoice #{match['matched_id']} · {match['classification'].replace('_', ' ').title()}**")
    st.write(" · ".join(details["reasons"]))
    st.caption(f"Supplier similarity {details['supplier_similarity']:.0%} · Invoice number similarity {details['number_similarity']:.0%}"
               + (f" · {details['days_apart']} day(s) apart" if details["days_apart"] is not None else ""))
    st.dataframe([{
        "Record": label, "Supplier": record.get("supplier"), "Invoice": record.get("number"),
        "Date": record.get("invoice_date"), "Currency": record.get("currency"), "Total": record.get("total"), "SHA-256": hash_value,
    } for label, record, hash_value in [("Current", fields, digest), (f"#{match['matched_id']}", other, match["other_hash"])]], hide_index=True)
    if match["decision"]:
        st.success(f"Decision recorded by {inline_text(match['reviewer'])} · {match['decision']} · {inline_text(match['reason'])}")


def review(workflow):
    heading("Invoice review", "Compare the source document to the saved record before making a decision.")
    rows = all_invoices(workflow)
    if not rows:
        st.info("No invoices to review. Upload a document or select a synthetic sample.")
        st.button("Go to upload", on_click=navigate, args=("Upload Invoice",))
        return
    lookup = {row["id"]: row for row in rows}
    invoice_id = st.selectbox("Invoice", list(lookup), key="invoice_choice",
                              format_func=lambda value: f"#{value} · {lookup[value]['fields'].get('number') or lookup[value]['filename']} · {STATUS[lookup[value]['status']]}")
    item = workflow.detail(invoice_id)
    token = f"{invoice_id}_{item['revision']}"
    editable = item["status"] == "NEEDS_REVIEW"
    reviewer = st.text_input("Reviewer name · demo identity", workflow.cfg.reviewer, max_chars=100)
    left, right = st.columns([1, 1.15])
    with left:
        preview_invoice(workflow, item)
    with right:
        st.subheader("Invoice fields")
        st.caption(f"{STATUS[item['status']]} · Extraction source {item['source']} · Field-level confidence unavailable")
        if item["ai_error"]:
            st.warning(item["ai_error"])
        if editable:
            st.info("Unverified record. Save changes before approving. Check each field against the original.")
        missing = [label for field, label in FIELDS.items() if not item["fields"].get(field)]
        if missing:
            st.caption("Missing values · " + ", ".join(missing))
        if editable or item["fields"]:
            field_editor(workflow, item, editable, reviewer)
        if item["status"] == "PROCESSING":
            with st.expander("Recover interrupted processing"):
                reason = st.text_area("Why is this job interrupted?")
                if st.button("Open manual review"):
                    attempt(lambda: workflow.recover(invoice_id, reviewer, reason), "Manual recovery saved.")
    st.divider()
    validation, duplicates = st.tabs(["Financial validation", "Duplicate review"])
    with validation:
        counts = Counter(row["level"] for row in item["rules"])
        st.caption(" · ".join(f"{counts[level]} {level.lower()}" for level in ("FAIL", "WARNING", "PASS")))
        if counts["FAIL"]:
            st.error("Critical failures block approval.")
        if item["rules"]:
            st.dataframe(item["rules"], hide_index=True)
        if editable and st.button("Rerun validation"):
            attempt(lambda: workflow.revalidate(invoice_id, reviewer), "Financial and duplicate checks refreshed.")
    with duplicates:
        if not item["matches"]:
            st.info("No active duplicate matches. Historical results are available in Duplicate Detection.")
        for match in item["matches"]:
            with st.container(border=True):
                match_card(match, item["fields"], item["document_hash"])
                if not match["decision"]:
                    with st.form(f"match_{match['id']}"):
                        options = ["duplicate"] if match["classification"].startswith("CONFIRMED") else ["different", "duplicate"]
                        decision = st.radio("Decision", options, format_func=lambda d: "Confirm duplicate" if d == "duplicate" else "Mark as different invoice")
                        reason = st.text_area("Investigation reason")
                        if st.form_submit_button("Save duplicate decision"):
                            attempt(lambda: workflow.decide(invoice_id, match["id"], decision, reviewer, reason), "Duplicate decision recorded.")
    with st.container(key="review_actions", border=True):
        st.subheader("Human decision")
        st.caption("Approval records a review decision. CivicInvoice AI cannot issue payments.")
        if editable:
            verified = st.checkbox("I checked the saved values against the original.", key=f"verified_{token}")
            acknowledged = st.checkbox("I reviewed the warnings.", key=f"warn_{token}") if counts["WARNING"] else False
            override = st.text_area("Warning override reason", key=f"override_{token}") if counts["WARNING"] and workflow.cfg.allow_override else ""
            rejection = st.text_area("Rejection reason", key=f"reject_{token}")
            approve, reject = st.columns(2)
            if approve.button("Approve saved invoice", type="primary", disabled=not verified or bool(counts["FAIL"]) or
                              any(not m["decision"] for m in item["matches"])):
                attempt(lambda: workflow.approve(invoice_id, item["revision"], reviewer, verified, acknowledged, override),
                        "Human approval recorded.")
            if reject.button("Reject invoice"):
                attempt(lambda: workflow.reject(invoice_id, item["revision"], reviewer, rejection), "Rejection recorded.")
        with st.form(f"comment_{invoice_id}", clear_on_submit=True):
            comment = st.text_area("Review comment", max_chars=2000)
            if st.form_submit_button("Add comment"):
                attempt(lambda: workflow.comment(invoice_id, reviewer, comment), "Comment recorded.")
        comments = workflow.store.rows("SELECT reviewer,comment,created_at FROM review_comments WHERE invoice_id=? ORDER BY id DESC", (invoice_id,))
        for entry in comments:
            st.caption(f"{inline_text(entry['reviewer'])} · {entry['created_at']}")
            st.text(entry["comment"])


def register(workflow):
    heading("Invoice register", "Search, filter and export saved invoice records.")
    signals = {m["invoice_id"]: m["classification"].replace("_", " ").title() for m in current_risks(workflow)}
    rows = present(all_invoices(workflow), signals, financial_signals(workflow))
    if not rows:
        st.info("No invoices have been submitted.")
        return
    filters = st.columns([2, 1, 1])
    query = filters[0].text_input("Search supplier, number or ID").casefold().strip()
    statuses = filters[1].multiselect("Status", list(STATUS.values()))
    currency = filters[2].multiselect("Currency", sorted({r["Currency"] for r in rows if r["Currency"]}))
    rows = [r for r in rows if (not statuses or r["Status"] in statuses) and (not currency or r["Currency"] in currency)
            and (not query or any(query in str(r[key] or "").casefold() for key in ("Supplier", "Invoice number", "ID")))]
    if not rows:
        st.info("No records match these filters.")
        return
    sort = st.selectbox("Sort by", ["ID", "Supplier", "Invoice date", "Due date", "Amount", "Status"])
    descending = st.toggle("Descending", value=True)
    frame = pd.DataFrame(rows).sort_values(sort, ascending=not descending, na_position="last",
                                          key=(lambda column: column.map(number)) if sort == "Amount" else None)
    pages = (len(frame) + 19) // 20
    page = int(st.number_input(f"Page of {pages}", 1, pages, key=f"register_{pages}"))
    st.dataframe(frame.iloc[(page - 1) * 20:page * 20], hide_index=True)
    safe = frame.map(lambda value: "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value)
    safe["Amount"] = frame["Amount"]
    st.download_button("Export filtered CSV", safe.to_csv(index=False).encode("utf-8-sig"), "civic-invoice-register.csv", "text/csv")


def duplicate_page(workflow):
    heading("Duplicate detection", "Investigate invoice identity, matching amounts and upload repeats.")
    pending = current_risks(workflow)
    history = risks(workflow)
    open_ids = {match["id"] for match in pending}
    repeated = workflow.store.rows("""SELECT created_at,invoice_id,reviewer,details FROM audit_events
       WHERE event='Duplicate detection' AND json_extract(details,'$.reason')='Exact SHA-256 repeat prevented' ORDER BY id DESC""")
    if not history and not repeated:
        st.info("No duplicate matches or repeat submissions have been recorded.")
    current, prior, exact = st.tabs(["Open investigations", "Match history", "Exact upload repeats"])
    with current:
        if not pending:
            st.caption("The investigation queue is clear.")
        for row in history:
            if row["id"] in open_ids:
                with st.container(border=True):
                    row["details"] = json.loads(row["details"])
                    row["other_fields"] = json.loads(row["other_fields"])
                    match_card(row, json.loads(row["fields"]), row["document_hash"])
                    st.button(f"Review invoice #{row['invoice_id']}", key=f"open_{row['id']}",
                              on_click=navigate, args=("Invoice Review", row["invoice_id"]))
    with prior:
        if history:
            st.dataframe([{key: row[key] for key in ("created_at", "invoice_id", "matched_id", "classification",
                                                   "decision", "reviewer", "reason", "details")} for row in history], hide_index=True)
        else:
            st.caption("No identity or similarity checks have recorded matches.")
    with exact:
        if repeated:
            st.dataframe(repeated, hide_index=True)
        else:
            st.caption("No identical documents have been resubmitted.")


def audit_page(workflow):
    heading("Audit trail", "Review upload, validation and decision events in reverse chronological order.")
    ids = [row["id"] for row in all_invoices(workflow)]
    selected = st.selectbox("Invoice filter", [None, *ids], format_func=lambda value: f"#{value}" if value else "All invoices")
    if selected:
        total = workflow.store.rows("SELECT COUNT(*) AS n FROM audit_events WHERE invoice_id=?", (selected,))[0]["n"]
    else:
        total = workflow.store.rows("SELECT COUNT(*) AS n FROM audit_events")[0]["n"]
    pages = max(1, (total + 49) // 50)
    page = int(st.number_input(f"Page of {pages}", 1, pages, key=f"audit_{selected}_{pages}"))
    audit_table(workflow, 50, selected, (page - 1) * 50)


def questions(workflow):
    heading("Questions & assumptions", "Council decisions and working assumptions for the prototype.")
    markdown = (SAMPLES.parent / "QUESTIONS_AND_ASSUMPTIONS.md").read_text(encoding="utf-8")
    st.markdown(markdown.split("\n", 1)[1])


@st.cache_data(ttl=15, show_spinner=False)
def ai_status(cfg):
    return ai.health(cfg)


def system_health(workflow):
    heading("System health", "Check runtime dependencies and the active processing policy.")
    cfg = workflow.cfg
    st.dataframe([
        {"Component": "Python application", "Status": "Running"},
        {"Component": "SQLite", "Status": "Ready" if workflow.store.rows("SELECT 1") else "Unavailable"},
        {"Component": "Installed version", "Status": VERSION},
        {"Component": "Ollama", "Status": ai_status(cfg)},
        {"Component": "Configured model", "Status": cfg.model},
        {"Component": "Tesseract binary", "Status": "Found" if which(cfg.ocr) else "Missing · install Tesseract or set TESSERACT_CMD"},
        {"Component": "Document limits", "Status": f"{cfg.max_mb} MB · {cfg.max_pages} pages · {cfg.processing_seconds}s budget"},
        {"Component": "OCR language", "Status": cfg.ocr_lang},
        {"Component": "AI timeout", "Status": f"{cfg.timeout}s"},
        {"Component": "Storage", "Status": "Local filesystem · SQLite metadata and source files"},
        {"Component": "Warning policy", "Status": "Reasoned override required" if cfg.allow_override else
         "Warnings block approval" if cfg.require_warning_override else "Explicit acknowledgement required"},
    ], hide_index=True)
    st.info("Reviewer names are self-reported. The application does not authenticate users or connect to a payment system.")


VIEWS = {
    "Overview": overview, "Upload Invoice": upload, "Invoice Review": review, "Invoice Register": register,
    "Duplicate Detection": duplicate_page, "Audit Trail": audit_page, "Questions & Assumptions": questions,
    "System Health": system_health,
}
