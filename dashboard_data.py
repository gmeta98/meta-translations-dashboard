"""Read-only MT-14 data adapter. Contains no company data or credentials."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

MAX_BYTES = 8 * 1024 * 1024
ARRAYS = ("jobs", "clients", "invoices", "pending_reviews", "invoice_links")


class DashboardError(Exception):
    """Safe exception messages suitable for display without leaking secrets."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate(data):
    if not isinstance(data, dict) or data.get("schema_version") != "1.0":
        raise DashboardError("Versioni i përgjigjes së API-së nuk mbështetet.")
    if not isinstance(data.get("summary"), dict):
        raise DashboardError("Mungon përmbledhja e API-së.")
    for name in ARRAYS:
        value = data.get(name)
        if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
            raise DashboardError("Përgjigjja e API-së nuk ka strukturën e pritur.")
    for name in ("pending_job_candidates","client_match_reviews","translator_reviews","client_setup_issues","job_client_review"):
        if name in data and (not isinstance(data[name],list) or not all(isinstance(r,dict) for r in data[name])):
            raise DashboardError("Një radhë verifikimi nuk ka strukturën e pritur.")
    history=data.get("historical_import")
    if history is not None and (not isinstance(history,dict) or not isinstance(history.get("status_counts"),dict)
            or not isinstance(history.get("exceptions"),list)):
        raise DashboardError("Verifikimi i historikut nuk ka strukturën e pritur.")
    return data


def fetch_dashboard(url, key):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment or
            parsed.path != "/webhook/mt-dashboard-data"):
        raise DashboardError("Konfiguroni adresën HTTPS të API-së së prodhimit.")
    if not isinstance(key, str) or not key or "\n" in key or "\r" in key:
        raise DashboardError("Çelësi i API-së nuk është konfiguruar.")
    request = Request(url, headers={"X-MT-Api-Key": key, "Accept": "application/json"}, method="GET")
    try:
        with build_opener(NoRedirect()).open(request, timeout=35) as response:
            if response.status != 200:
                raise DashboardError("API-ja nuk u përgjigj me sukses.")
            if response.headers.get_content_type() != "application/json":
                raise DashboardError("API-ja nuk ktheu të dhëna JSON.")
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise DashboardError("Përgjigjja është tepër e madhe. Duhet ndarë në faqe.")
            return validate(json.loads(raw))
    except HTTPError as e:
        raise DashboardError(f"API-ja nuk u përgjigj me sukses (HTTP {e.code}).") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise DashboardError("Nuk u arrit të lexoheshin të dhënat nga API-ja.") from None


def authorized(claims, config, now=None):
    """Check stable Entra tenant and object ID, plus expiry, after OIDC login."""
    now = datetime.now(timezone.utc).timestamp() if now is None else now
    tenant = str(config.get("tenant_id", "")).lower()
    ids = config.get("allowed_object_ids", [])
    if not tenant or not isinstance(ids, (tuple, list)) or not ids:
        return False
    try:
        expiry = float(claims["exp"])
        issuer = str(claims["iss"]).rstrip("/").lower()
        return (
            str(claims["tid"]).lower() == tenant
            and issuer == f"https://login.microsoftonline.com/{tenant}/v2.0"
            and str(claims["oid"]).lower() in {str(v).lower() for v in ids}
            and 0 < expiry and now < expiry < float("inf")
        )
    except (KeyError, TypeError, ValueError):
        return False


def decimal_amount(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value))
        return amount if amount.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def open_sales(invoices):
    result = []
    reversed_ids = {r.get("reversed_invoice_id") for r in invoices if r.get("move_type")=="out_refund"
                    and r.get("invoice_status")=="posted" and r.get("reversed_invoice_id") is not None}
    for r in invoices:
        amount = decimal_amount(r.get("outstanding_amount"))
        if (r.get("move_type") == "out_invoice" and r.get("invoice_status") == "posted"
                and r.get("payment_status") != "reversed" and r.get("invoice_id") not in reversed_ids
                and amount is not None and amount > 0):
            result.append(r)
    return result


def balances(rows):
    totals = {}
    for r in rows:
        code = r.get("currency")
        amount = decimal_amount(r.get("outstanding_amount"))
        if isinstance(code, str) and code.strip() and amount is not None:
            totals[code] = totals.get(code, Decimal(0)) + amount
    return totals


def demo_data():
    """Entirely invented examples; never derived from real business records."""
    today = datetime.now(timezone.utc).date().isoformat()
    jobs = [
        dict(job_key="demo:job:1", job_reference="DEMO-001", client_id="D-1",
             client_name="Klienti Demo A", service_type="translation",
             document_type="contract", source_language="Albanian", target_language="Italian",
             declared_page_count=5, agreed_price=7500, currency="ALL",
             deadline_date=today, job_status="confirmed", invoice_status="unknown"),
        dict(job_key="demo:job:2", job_reference="DEMO-002", client_id="D-2",
             client_name="Klienti Demo B", service_type="translation",
             document_type="commercial documents", source_language="Italian", target_language="Albanian",
             declared_page_count=3, agreed_price=5000, currency="ALL",
             deadline_date=today, delivered_date=today, job_status="delivered", invoice_status="unknown"),
        dict(job_key="demo:job:3", job_reference="DEMO-003", client_id="D-1",
             client_name="Klienti Demo A", service_type="translation",
             document_type="certificate", source_language="English", target_language="Albanian",
             declared_page_count=2, agreed_price=30, currency="EUR",
             deadline_date=today, delivered_date=today, job_status="delivered", invoice_status="invoiced"),
    ]
    clients = [
        dict(client_id="D-1", client_name="Klienti Demo A", billing_frequency="per_job",
             billing_currency="ALL", identity_status="verified", status="active"),
        dict(client_id="D-2", client_name="Klienti Demo B", billing_frequency="monthly",
             billing_currency="ALL", identity_status="verified", status="active"),
    ]
    invoices = [
        dict(invoice_id=1, invoice_key="demo:invoice:1", invoice_number="DEMO-F001",
             client_name="Klienti Demo A", move_type="out_invoice", invoice_date=today,
             due_date=today, currency="EUR", total=30, outstanding_amount=0,
             invoice_status="posted", payment_status="paid", fiscalized=True),
        dict(invoice_id=2, invoice_key="demo:invoice:2", invoice_number="DEMO-F002",
             client_name="Klienti Demo B", move_type="out_invoice", invoice_date=today,
             due_date=today, currency="ALL", total=5000, outstanding_amount=5000,
             invoice_status="posted", payment_status="not_paid", fiscalized=True),
    ]
    reviews = [dict(reconciliation_key="demo:review:1", review_type="monthly",
                    client_name="Klienti Demo B", job_count=1, billing_period=today[:7],
                    expected_amount=5000, currency="ALL", reconciliation_status="suggested_monthly_match",
                    requires_approval=True, candidates=[dict(invoice_number="DEMO-F002",
                    invoice_date=today, invoice_total=5000, currency="ALL", payment_status="not_paid")])]
    links = [dict(link_key="demo:link:1", job_key="demo:job:3", invoice_key="demo:invoice:1",
                  allocated_amount=30, currency="EUR", link_status="approved")]
    return dict(schema_version="1.0", generated_at=datetime.now(timezone.utc).isoformat(),
                business_date=today, summary=dict(total_jobs=3, active_jobs=1, delivered_jobs=2,
                overdue_jobs=0, awaiting_invoice_reconciliation=1, invoiced_jobs=1,
                total_clients=2, monthly_clients=1, total_invoice_records=2, open_sales_invoices=1,
                pending_reviews=1, approved_invoice_links=1, pending_job_candidates=1,
                pending_client_match_reviews=1, clients_requiring_setup=1, jobs_requiring_client_review=1,
                active_translators=1, translator_directory_ready=True, pending_translator_reviews=1,
                historical_import_exceptions=1),
                jobs=jobs, clients=clients, invoices=invoices, pending_reviews=reviews, invoice_links=links,
                pending_job_candidates=[dict(candidate_key="demo:candidate:1",client_name="Klienti Demo A",event_type="new_assignment",target_language="Italian",price_amount=7500,currency="ALL",deadline_date=today,review_status="pending",review_reason="Shembull demo")],
                client_match_reviews=[dict(client_id="D-2",client_name="Klienti Demo B",match_status="suggested",candidate_count=1,review_reason="Shembull demo",candidates=[])],
                client_setup_issues=[dict(client_id="D-2",client_name="Klienti Demo B",issues=["confirm_billing_frequency"])],
                job_client_review=[dict(job_key="demo:job:2",job_reference="DEMO-002",client_name="Klienti Demo B",issues=["confirm_billing_frequency"])],
                translator_reviews=[dict(translator_event_key="demo:te:1",translator_email="translator@example.invalid",event_type="translator_assignment",job_reference="DEMO-001",review_status="pending",event_at=today+"T11:00:00Z")],
                historical_import=dict(reviewed_count=2,status_counts={"ready_after_directory":1,"empty_body_review":1},preview_directory_ready=False,current_directory_ready=True,
                exceptions=[dict(message_key="demo:history:2",direction="inbound",message_date=today,source_position=2,review_status="empty_body_review",review_reason="Shembull demo")]))
