from __future__ import annotations
import time
import pandas as pd
import streamlit as st
from dashboard_data import authorized, balances, DashboardError, demo_data, fetch_dashboard, open_sales
from catalog_data import make_fetcher
from workspace_views import review_hub, explorer, query_lab, quotations_view

st.set_page_config(page_title="Meta Translations | Paneli", page_icon="📋", layout="wide")
st.markdown("""<style>
.block-container {max-width: 1480px; padding-top: 1.5rem; padding-bottom: 3rem;}
[data-testid="stSidebar"] {min-width: 240px;}
[data-testid="stMarkdownContainer"] p {line-height: 1.5;}
[data-testid="stMetric"] {border: 1px solid #DCE5E5; border-radius: 12px; padding: 16px; background:rgba(0,120,115,.045);}
[data-testid="stMetricValue"] {font-size: 1.9rem; font-weight: 650;}
[data-testid="stSidebar"] {border-right: 1px solid #DCE5E5;}
h1,h2,h3 {letter-spacing: -.025em;}
[data-testid="stMetricLabel"] {font-weight: 600;}
[data-testid="stTabs"] button {font-weight: 550;}
[data-testid="stDataFrame"] {border-radius: 8px;}
div[data-testid="stSidebar"] [data-testid="stRadio"] label {padding: 4px 0;}
</style>""", unsafe_allow_html=True)

LABELS = {
    "confirmed": "Konfirmuar", "in_progress": "Në proces", "delivered": "Dorëzuar",
    "invoiced": "Faturuar", "unknown": "E papërcaktuar", "cancelled": "Anuluar",
    "per_job": "Për porosi", "monthly": "Mujore", "verified": "Verifikuar",
    "active": "Aktiv", "inactive": "Joaktiv", "posted": "Postuar", "draft": "Draft",
    "paid": "Paguar", "not_paid": "Pa paguar", "partial": "Pjesërisht paguar",
    "in_payment": "Në pagesë", "reversed": "Anuluar / kthyer", "out_invoice": "Faturë shitje",
    "out_refund": "Notë krediti", "client_unverified": "Klient i paverifikuar",
    "suggested_match": "Përputhje e sugjeruar", "suggested_monthly_match": "Përputhje mujore e sugjeruar",
    "multiple_candidates": "Disa përputhje të mundshme", "multiple_monthly_candidates": "Disa përputhje mujore",
    "no_candidate_found": "Nuk u gjet përputhje", "billing_arrangement_unknown": "Mënyra e faturimit e panjohur",
    "billing_period_open": "Periudha e faturimit e hapur", "approved": "Miratuar",
    "Albanian": "Shqip", "Italian": "Italisht", "English": "Anglisht", "translation": "Përkthim",
}
def label(value):
    return LABELS.get(value, value) if isinstance(value, str) else value

def show_table(rows, columns, translated=(), key=None):
    if not rows:
        st.info("Nuk ka të dhëna për këtë përzgjedhje.")
        return
    frame = pd.DataFrame(rows).reindex(columns=list(columns))
    for col in translated:
        frame[col] = frame[col].map(label)
    frame = frame.rename(columns=columns)
    st.dataframe(frame, hide_index=True, width="stretch", key=key)

def match(rows, search, fields):
    q = search.strip().casefold()
    return [r for r in rows if not q or any(q in str(r.get(f) or "").casefold() for f in fields)]

def mode_config():
    try:
        return dict(st.secrets.get("dashboard", {}))
    except (FileNotFoundError, KeyError):
        return {}
    except Exception:
        return {}

def clear_private_state():
    for k in list(st.session_state.keys()):
        if str(k).startswith(("_mt_", "adv_", "catalog_", "emaildb_", "translatordb_")):
            st.session_state.pop(k,None)

config = mode_config()
mode = config.get("mode", "unconfigured")
st.sidebar.title("Meta Translations")
st.sidebar.caption("Qendra operative · Meta Translations")
identity = ("demo", "demo")
if mode == "demo":
    st.info("DEMO — të gjitha të dhënat janë fiktive. Nuk lidhet me AED ose email.")
    data = demo_data()
elif mode in ("live", "auth_test"):
    if not st.user.is_logged_in:
        clear_private_state()
        st.title("Mirë se vini")
        st.write("Hyni me llogarinë tuaj të autorizuar të Microsoft.")
        if st.button("Hyr me Microsoft", type="primary"):
            st.login()
        st.stop()
    claims = st.user.to_dict()
    if not authorized(claims, config):
        clear_private_state()
        st.error("Nuk keni akses ose sesioni ka skaduar.")
        if st.button("Dil / hyr përsëri"):
            st.logout()
        st.stop()
    identity = (claims.get("tid"), claims.get("oid"))
    if st.session_state.get("_mt_identity") != identity:
        clear_private_state()
        st.session_state["_mt_identity"] = identity
    if st.sidebar.button("Dil nga llogaria", width="stretch"):
        clear_private_state()
        st.logout()
        st.stop()
    if mode == "auth_test":
        st.session_state.pop("_mt_snapshot", None)
        st.success("Hyrja u verifikua. Modaliteti i testimit përdor vetëm të dhëna fiktive.")
        data = demo_data()
    else:
        refresh = st.sidebar.button("Përditëso të dhënat", width="stretch")
        snapshot = st.session_state.get("_mt_snapshot")
        if refresh or not snapshot or snapshot[0] != identity or time.monotonic() - snapshot[1] >= 60:
            st.session_state.pop("_mt_snapshot", None)
            try:
                with st.spinner("Duke lexuar të dhënat..."):
                    data = fetch_dashboard(config.get("api_url", ""), config.get("api_key", ""))
                    st.session_state["_mt_snapshot"] = (identity, time.monotonic(), data)
            except DashboardError as exc:
                st.error(str(exc))
                st.stop()
            except Exception:
                st.error("Të dhënat nuk mund të ngarkohen.")
                st.stop()
        else:
            data = snapshot[2]
else:
    st.title("Paneli Meta Translations")
    st.info("Aplikacioni nuk është konfiguruar ende.")
    st.stop()

jobs = data["jobs"]
clients = data["clients"]
invoices = data["invoices"]
reviews = data["pending_reviews"]
links = data["invoice_links"]
opened = open_sales(invoices)
summary = data["summary"]
fetcher = make_fetcher(data,mode,config)
page = st.sidebar.radio("Menuja", ["Përmbledhje", "Qendra e verifikimit", "Ofertat", "Porositë", "Klientët", "Faturimi", "Faturat", "Email & historik", "Përkthyesit", "Bazat e të dhënave", "Asistenti AI"])
st.sidebar.divider()
st.sidebar.caption("Vetëm lexim · v2.1 · Katalog i autentikuar")
st.sidebar.caption("Përditësuar: " + str(data.get("generated_at", "—")).replace("T", " ")[:19] + " UTC")

JOB_COLS = {
    "job_reference": "Porosia", "client_name": "Klienti", "document_type": "Dokumenti",
    "source_language": "Nga", "target_language": "Në", "declared_page_count": "Faqe të deklaruara",
    "agreed_price": "Çmimi", "currency": "Monedha", "deadline_date": "Afati",
    "delivered_date": "Dorëzimi", "job_status": "Statusi", "invoice_status": "Faturimi"
}
INVOICE_COLS = {
    "invoice_number": "Numri", "client_name": "Klienti", "move_type": "Lloji",
    "invoice_date": "Data", "due_date": "Afati", "currency": "Monedha", "total": "Totali",
    "outstanding_amount": "Mbetja", "invoice_status": "Statusi", "payment_status": "Pagesa"
}
REVIEW_COLS = {
    "client_name": "Klienti", "review_type": "Faturimi", "job_count": "Porosi",
    "billing_period": "Periudha", "expected_amount": "Shuma e pritur", "currency": "Monedha",
    "reconciliation_status": "Statusi i verifikimit"
}

if page == "Përmbledhje":
    st.title("Përmbledhje")
    st.caption("Qendra e kontrollit për porositë, klientët, faturimin dhe rrjedhën e punës.")
    if summary.get("translator_directory_ready") is False:
        st.warning("Regjistri i përkthyesve mbetet për plotësim. Importi historik është në verifikim.")
    cols = st.columns(4)
    for col, text, key in zip(cols, ["Porosi aktive", "Dorëzuar", "Për verifikim faturimi", "Fatura me mbetje pozitive"],
                              ["active_jobs", "delivered_jobs", "awaiting_invoice_reconciliation", "open_sales_invoices"]):
        col.metric(text, summary.get(key, "—"))
    secondary=st.columns(4)
    for col,text,key in zip(secondary,["Porosi për miratim","Klientë për konfigurim","Ngjarje përkthyesish","Historik për verifikim"],
                              ["pending_job_candidates","clients_requiring_setup","pending_translator_reviews","historical_import_exceptions"]):
        col.metric(text,summary.get(key,"—"))
    st.subheader("Mbetja e faturave të shitjes")
    totals = balances(opened)
    if totals:
        for col, (currency, total) in zip(st.columns(len(totals)), sorted(totals.items())):
            col.metric(currency, f"{total:,.2f}")
    else:
        st.write("Nuk ka fatura shitjeje me mbetje pozitive të regjistruar.")
    st.caption("Sipas monedhës; nuk përfshin kompensimin e notave të kreditit. Nuk është saldo neto kontabël.")
    left, right = st.columns([1, 1])
    with left:
        st.subheader("Porositë sipas statusit")
        if jobs:
            counts = pd.Series([label(r.get("job_status") or "Pa status") for r in jobs]).value_counts()
            st.bar_chart(counts)
        else:
            st.info("Nuk ka porosi.")
    with right:
        st.subheader("Faturimi për verifikim")
        show_table(reviews, {k: REVIEW_COLS[k] for k in ("client_name", "billing_period", "job_count", "reconciliation_status")},
                   ["reconciliation_status"], key="overview_reviews")
    st.subheader("Porositë")
    show_table(jobs[:15], JOB_COLS, ["source_language","target_language","job_status","invoice_status"], key="overview_jobs")
elif page == "Qendra e verifikimit":
    review_hub(data,mode,config)
elif page == "Ofertat":
    quotations_view(fetcher,mode,config)
elif page == "Porositë":
    st.title("Porositë")
    search = st.text_input("Kërko klient, dokument ose numër porosie")
    options = sorted({r.get("job_status") for r in jobs if isinstance(r.get("job_status"), str)})
    selected = st.multiselect("Statusi", options, format_func=label)
    found = [r for r in match(jobs, search, ["client_name","document_type","job_reference"])
             if not selected or r.get("job_status") in selected]
    st.caption(f"{len(found)} porosi")
    show_table(found, JOB_COLS, ["source_language","target_language","job_status","invoice_status"], key="jobs")
elif page == "Klientët":
    st.title("Klientët")
    st.caption("Regjistri operacional. Klientët e faturave që nuk janë lidhur ende me këtë regjistër nuk shfaqen këtu.")
    search = st.text_input("Kërko klient")
    show_table(match(clients, search, ["client_name", "legal_name"]), {
        "client_name":"Klienti", "legal_name":"Emri ligjor", "billing_frequency":"Faturimi",
        "billing_currency":"Monedha", "payment_terms_days":"Afati i pagesës (ditë)",
        "identity_status":"Identiteti", "status":"Statusi"
    }, ["billing_frequency","identity_status","status"], key="clients")
elif page == "Faturimi":
    st.title("Faturimi")
    st.info("Përputhjet janë sugjerime. Asnjë faturë nuk konsiderohet e konfirmuar pa miratim.")
    search = st.text_input("Kërko klient ose periudhë")
    found = match(reviews, search, ["client_name","billing_period","reconciliation_status"])
    show_table(found, REVIEW_COLS, ["review_type","reconciliation_status"], key="reviews")
    for r in found:
        candidates = r.get("candidates")
        if isinstance(candidates, list) and candidates:
            with st.expander(f"{r.get('client_name') or 'Klient'} · {r.get('billing_period') or 'Pa periudhë'} · {len(candidates)} kandidatë"):
                show_table(candidates, {"invoice_number":"Numri", "invoice_date":"Data",
                           "invoice_total":"Totali", "currency":"Monedha", "payment_status":"Pagesa"},
                           ["payment_status"])
    st.subheader("Lidhje të miratuara")
    by_job = {j.get("job_key"): j.get("job_reference") for j in jobs}
    by_inv = {i.get("invoice_key"): i.get("invoice_number") for i in invoices}
    displayed = [dict(r, job_reference=by_job.get(r.get("job_key")), invoice_number=by_inv.get(r.get("invoice_key"))) for r in links]
    show_table(displayed, {"job_reference":"Porosia","invoice_number":"Fatura",
        "allocated_amount":"Shuma","currency":"Monedha","approved_at":"Miratuar më"}, key="approved")
elif page == "Faturat":
    st.title("Faturat")
    search = st.text_input("Kërko klient ose numër fature")
    view = st.radio("Shfaq", ["Të gjitha", "Fatura me mbetje pozitive", "Notat e kreditit"], horizontal=True)
    base = opened if view == "Fatura me mbetje pozitive" else (
        [r for r in invoices if r.get("move_type") == "out_refund"] if view == "Notat e kreditit" else invoices)
    found = match(base, search, ["client_name","invoice_number"])
    st.caption(f"{len(found)} dokumente")
    show_table(found, INVOICE_COLS, ["move_type","invoice_status","payment_status"], key="invoices")

elif page == "Email & historik":
    st.title("Email & historik")
    st.caption("Korespondencë operative, klasifikim AI dhe import i kontrolluar nga Yahoo.")
    explorer(fetcher,["emails","email_analysis","yahoo_history","yahoo_review"],"emaildb")
elif page == "Përkthyesit":
    st.title("Përkthyesit")
    st.caption("Regjistri, caktimet, përgjigjet dhe ngjarjet për verifikim.")
    explorer(fetcher,["translators","translator_events"],"translatordb")
elif page == "Bazat e të dhënave":
    st.title("Bazat e të dhënave")
    st.caption("Kërko, filtro dhe inspekto të 15 bazat operative. Tabelat QA nuk përfshihen.")
    explorer(fetcher)
elif page == "Asistenti AI":
    query_lab(data,fetcher,mode,identity)
