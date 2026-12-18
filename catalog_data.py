"""Bounded, read-only data catalog client. The API key remains on the server."""
from __future__ import annotations
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit, urlencode
from urllib.request import Request, build_opener

from dashboard_data import DashboardError, NoRedirect, demo_data
from catalog_schema import DATASETS

PAGE_SIZE = 500
MAX_TOTAL = 15000
MAX_BYTES = 8 * 1024 * 1024

def catalog_url(api_url, dataset, offset=0, limit=100, search=""):
    if dataset not in DATASETS or type(offset) is not int or not 0 <= offset <= 100000:
        raise DashboardError("Baza ose faqja e kërkuar nuk mbështetet.")
    if type(limit) is not int or not 1 <= limit <= PAGE_SIZE or not isinstance(search, str) or len(search) > 200:
        raise DashboardError("Parametrat e kërkimit nuk janë të vlefshëm.")
    parsed = urlsplit(api_url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment or
            parsed.path != "/webhook/mt-dashboard-data"):
        raise DashboardError("Konfiguroni adresën HTTPS të panelit.")
    return urlunsplit((parsed.scheme, parsed.netloc, "/webhook/mt-dashboard-catalog",
                       urlencode(dict(dataset=dataset, offset=offset, limit=limit, search=search)), ""))

def validate_page(data, dataset, offset, limit):
    expected = DATASETS[dataset]["fields"]
    if (not isinstance(data, dict) or data.get("schema_version") != "catalog-1.0"
            or data.get("dataset") != dataset or data.get("fields") != expected
            or data.get("offset") != offset or data.get("limit") != limit):
        raise DashboardError("Versioni ose struktura e katalogut nuk përputhet me aplikacionin.")
    rows, total = data.get("rows"), data.get("total")
    if (type(total) is not int or total < 0 or not isinstance(rows, list) or len(rows) > limit
            or not all(isinstance(r, dict) and set(r) == set(expected) for r in rows)
            or data.get("has_more") is not (offset + len(rows) < total)):
        raise DashboardError("Faqja e katalogut nuk ka strukturën e pritur.")
    if rows and (offset >= total or offset + len(rows) > total):
        raise DashboardError("Faqja e katalogut nuk ka numër të vlefshëm rreshtash.")
    return data

def fetch_page(api_url, key, dataset, offset=0, limit=100, search=""):
    url = catalog_url(api_url, dataset, offset, limit, search)
    if not isinstance(key, str) or not key or "\r" in key or "\n" in key:
        raise DashboardError("Çelësi i API-së nuk është konfiguruar.")
    request = Request(url, headers={"X-MT-Api-Key": key, "Accept": "application/json"}, method="GET")
    try:
        with build_opener(NoRedirect()).open(request, timeout=45) as res:
            if res.status != 200 or res.headers.get_content_type() != "application/json":
                raise DashboardError("Katalogu nuk ktheu një përgjigje JSON të vlefshme.")
            raw = res.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise DashboardError("Faqja e katalogut është tepër e madhe.")
            return validate_page(json.loads(raw), dataset, offset, limit)
    except HTTPError as e:
        raise DashboardError(f"Katalogu nuk u përgjigj me sukses (HTTP {e.code}).") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise DashboardError("Nuk u arrit të lexohej katalogu.") from None

def load_all(fetcher, dataset):
    """Refuse incomplete or drifting paginated results rather than reporting partial totals."""
    offset, total, rows, seen = 0, None, [], set()
    while True:
        p = fetcher(dataset, offset, PAGE_SIZE, "")
        count = p["total"]
        if count > MAX_TOTAL:
            raise DashboardError("Baza është tepër e madhe për analizë të plotë. Përdorni kërkimin me faqe.")
        if total is None:
            total = count
        if total != count:
            raise DashboardError("Të dhënat ndryshuan gjatë leximit. Rifreskoni dhe provoni përsëri.")
        for row in p["rows"]:
            row_id = row.get("record_id")
            if type(row_id) is not int or row_id in seen:
                raise DashboardError("Ka identifikues të përsëritur në katalog.")
            seen.add(row_id)
            rows.append(row)
        if not p["has_more"]:
            if len(rows) != total:
                raise DashboardError("Leximi i katalogut nuk ishte i plotë.")
            return rows
        if not p["rows"]:
            raise DashboardError("Faqja e katalogut është e paplotë.")
        offset += len(p["rows"])

def demo_catalog(snapshot=None):
    """Entirely invented, internally related data; never read company records."""
    d = snapshot or demo_data()
    today = d["business_date"]
    rows = {
        "jobs": [dict(x, source_message_key="demo:mail:1", conversation_id="demo:thread:1",
                      source_candidate_key="demo:candidate:1") for x in d["jobs"]],
        "clients": [dict(x,aed_billing_partner_id=i+1) for i,x in enumerate(d["clients"])],
        "invoices": [dict(x,commercial_partner_id=(1 if i==0 else 2)) for i,x in enumerate(d["invoices"])],
        "reconciliation": d["pending_reviews"],
        "invoice_links": d["invoice_links"],
        "job_candidates": [dict(candidate_key="demo:candidate:1",message_key="demo:mail:1",
            conversation_id="demo:thread:1",client_name="Klienti Demo A",service_type="translation",
            target_language="Italian",price_amount=7500,currency="ALL",review_status="pending",
            event_type="new_assignment",deadline_date=today)],
        "aed_clients": [dict(aed_client_key=f"demo:aed:{i+1}",aed_partner_id=i+1,commercial_partner_id=i+1,
            client_name=x["client_name"],active=True,email=f"demo{i+1}@example.invalid") for i,x in enumerate(d["clients"])],
        "client_matches": [dict(client_id="D-2",client_name="Klienti Demo B",candidate_count=1,
            match_status="suggested",requires_approval=True,identity_status="unverified")],
        "invoice_lines": [dict(invoice_line_key="demo:line:1",invoice_line_id=1,invoice_id=1,
            invoice_key="demo:invoice:1",currency="EUR",quantity=2,unit_price=15,
            product_name="Përkthim",subtotal=30,total=30)],
        "emails": [dict(message_key="demo:mail:1",direction="inbound",sender_email="client@example.invalid",
            subject="Kërkesë për përkthim",received_at=today+"T10:00:00Z",has_attachments=True,conversation_id="demo:thread:1")],
        "email_analysis": [dict(message_key="demo:mail:1",conversation_id="demo:thread:1",
            event_types="new_assignment",event_count=1,needs_review=True,analyzed_at=today+"T10:05:00Z")],
        "translators": [dict(translator_email="translator@example.invalid",translator_name="Përkthyes Demo",languages="IT / SQ",status="active")],
        "translator_events": [dict(translator_event_key="demo:te:1",job_key="demo:job:1",job_reference="DEMO-001",
            translator_email="translator@example.invalid",event_type="translator_assignment",review_status="pending",
            participant_role="translator",event_at=today+"T11:00:00Z",message_key="demo:mail:1")],
        "yahoo_history": [dict(message_key="demo:history:1",source_position=1,direction="inbound",
            subject="Historik demo",sent_at=today+"T08:00:00Z",source_folder="inbox",
            stage_status="awaiting_translator_directory",attachment_count=1,has_readable_body=True),
            dict(message_key="demo:history:2",source_position=2,direction="inbound",subject="Mesazh bosh demo",sent_at=today+"T08:30:00Z",source_folder="inbox",stage_status="awaiting_translator_directory",attachment_count=0,has_readable_body=False)],
        "quotations": [dict(quote_key="demo:quote:1",conversation_id="demo:thread:1",client_name="Klienti Demo A",client_email="client@example.invalid",document_type="Kontratë",service_type="translation",source_language="Albanian",target_language="Italian",request_message_key="demo:mail:1",request_at=today+"T08:00:00Z",quote_status="awaiting_quote",follow_up_required=True,needs_review=False,is_test=False),
            dict(quote_key="demo:quote:2",client_name="Klienti Demo B",document_type="Certifikatë",quote_status="quote_sent",quoted_amount=80,currency="EUR",quoted_at=today+"T10:00:00Z",needs_review=False,is_test=False,follow_up_required=False),
            dict(quote_key="demo:quote:3",quote_status="converted",client_name="Klienti Demo A",quoted_amount=3000,currency="ALL",job_key="demo:job:1",job_reference="DEMO-001",needs_review=False,is_test=False,follow_up_required=False)],
        "yahoo_review": [dict(message_key="demo:history:1",source_position=1,direction="inbound",
            review_status="ready_after_directory",subject="Historik demo",message_date=today+"T08:00:00Z",
            eligible_for_import=False,directory_ready=False),
            dict(message_key="demo:history:2",source_position=2,direction="inbound",review_status="empty_body_review",subject="Mesazh bosh demo",message_date=today+"T08:30:00Z",eligible_for_import=False,directory_ready=False)],
    }
    projected = {}
    for name, spec in DATASETS.items():
        projected[name] = [{k: (i+1 if k=="record_id" else row.get(k)) for k in spec["fields"]}
                           for i,row in enumerate(rows.get(name, []))]
    return projected

def make_fetcher(snapshot, mode, config):
    if mode in ("demo", "auth_test"):
        demo = demo_catalog(snapshot)
        def fetcher(dataset, offset=0, limit=100, search=""):
            q = search.strip().casefold()
            rows = [r for r in demo[dataset] if not q or any(q in str(v).casefold() for v in r.values() if v is not None)]
            return dict(schema_version="catalog-1.0",dataset=dataset,label=DATASETS[dataset]["label"],
                        fields=DATASETS[dataset]["fields"],offset=offset,limit=limit,total=len(rows),
                        rows=rows[offset:offset+limit],has_more=offset+limit<len(rows),
                        generated_at="DEMO")
        return fetcher
    if mode != "live":
        raise DashboardError("Katalogu nuk është i disponueshëm.")
    return lambda dataset, offset=0, limit=100, search="": fetch_page(
        config.get("api_url",""),config.get("api_key",""),dataset,offset,limit,search)
