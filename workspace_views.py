"""Operational workspace and constrained AI data explorer (Albanian interface)."""
from __future__ import annotations
import time
from datetime import datetime, timezone
from statistics import median
from urllib.parse import urlsplit
import pandas as pd
import streamlit as st

from catalog_schema import DATASETS
from catalog_data import make_fetcher, load_all
from dashboard_data import DashboardError, decimal_amount
from data_query import (RELATIONS, OPS, FILTER_OPS, QueryError, blank_plan, fields_for,
                        validate_plan, execute_query, plan_ai)
from business_assistant import render_assistant, business_date

OP_LABELS={"rows":"Rreshtat","count":"Numërim","sum":"Shuma","average":"Mesatarja","min":"Minimumi","max":"Maksimumi"}
FILTER_LABELS={"eq":"Është","ne":"Nuk është","contains":"Përmban","gt":"Më e madhe se","gte":"Të paktën","lt":"Më e vogël se","lte":"Deri në","empty":"Bosh","not_empty":"Jo bosh"}
REL_LABELS={k:k.replace("_"," ") for k in RELATIONS}
PENDING_LABELS={
    "awaiting_quote":"Në pritje të ofertës","quote_sent":"Ofertë dërguar","accepted":"Pranuar","converted":"Kthyer në porosi","cancelled":"Anuluar","declined":"Refuzuar","expired":"Skaduar",
    "pending":"Në pritje","ready_after_directory":"Pas regjistrit të përkthyesve",
    "ready_for_import":"Gati për import","already_in_operational_emails":"Ekziston në email-et operative",
    "possible_duplicate_review":"Dublikatë e mundshme","empty_body_review":"Pa tekst të lexueshëm",
    "thread_conflict_review":"Konflikt bisede","bcc_review":"Verifikoni BCC",
    "unmatched":"Pa përputhje","suggested":"Sugjerim","verified":"Verifikuar",
    "verify_aed_identity":"Verifikoni identitetin AED","link_operational_client":"Lidhni klientin",
    "confirm_billing_frequency":"Konfirmoni mënyrën e faturimit",
}
COL_LABELS={
    "quote_status":"Statusi i ofertës","quoted_amount":"Vlera e ofertës","request_at":"Kërkesa","quoted_at":"Oferta dërguar","accepted_at":"Pranimi","follow_up_due_at":"Afati i ndjekjes","follow_up_required":"Kërkon ndjekje","client_email":"Email i klientit","is_test":"Test",
    "job_reference":"Porosia","client_name":"Klienti","sender_email":"Dërguesi","subject":"Subjekti",
    "direction":"Drejtimi","event_type":"Ngjarja","event_types":"Ngjarjet AI","review_status":"Verifikimi",
    "review_reason":"Arsyeja","message_date":"Data","message_key":"Identifikuesi i email-it",
    "translator_email":"Email i përkthyesit","translator_name":"Përkthyesi","languages":"Gjuhët",
    "deadline_date":"Afati","invoice_status":"Faturimi","currency":"Monedha","price_amount":"Çmimi",
    "source_position":"Pozicioni","generated_at":"Përditësuar","identity_status":"Identiteti",
    "billing_frequency":"Faturimi","candidate_count":"Kandidatë","match_status":"Përputhja",
    "reconciliation_status":"Rakordimi","expected_amount":"Shuma e pritur","billing_period":"Periudha",
    "record_id":"ID i rreshtit","event_at":"Data e ngjarjes","value":"Rezultati","records":"Regjistrime",
    "issues":"Çështje","job_status":"Statusi i porosisë","invoice_number":"Numri i faturës",
}

def col_label(k):
    return COL_LABELS.get(k,k.replace("_"," ").replace("."," · ").capitalize())

def _display(v):
    if isinstance(v,list):
        return ", ".join(PENDING_LABELS.get(str(x),str(x)) for x in v)
    return PENDING_LABELS.get(v,v) if isinstance(v,str) else v

def table(rows, fields=None, key=None, height=340):
    if not rows:
        st.info("Nuk ka regjistrime për këtë përzgjedhje.")
        return
    frame=pd.DataFrame(rows)
    if fields:
        frame=frame.reindex(columns=list(fields))
    for c in frame.columns:
        if c.endswith("status") or c=="issues":
            frame[c]=frame[c].map(_display)
    frame=frame.rename(columns={c:col_label(c) for c in frame.columns})
    st.dataframe(frame,hide_index=True,width="stretch",height=height,key=key)

def review_hub(data,mode,config):
    st.title("Qendra e verifikimit")
    st.caption("Vendimet që kërkojnë kontroll njerëzor. Asnjë sugjerim nuk është miratim.")
    summary=data.get("summary",{}); history=data.get("historical_import") or {}
    labels=[("Porosi për miratim","pending_job_candidates"),("Faturim për verifikim","pending_reviews"),
            ("Klientë për verifikim","pending_client_match_reviews"),("Përkthyes · ngjarje","pending_translator_reviews"),
            ("Historik · përjashtime","historical_import_exceptions")]
    for c,(label,k) in zip(st.columns(len(labels)),labels):
        c.metric(label,summary.get(k,"—"))
    ready=summary.get("translator_directory_ready")
    if ready is False:
        st.warning("Regjistri i përkthyesve nuk është plotësuar. Importi historik mbetet i bllokuar.")
    elif ready is True:
        st.success(f"Përkthyes aktivë: {summary.get('active_translators','—')}")
    if history.get("reviewed_count"):
        st.caption("Historiku: "+str(history.get("reviewed_count"))+" mesazhe të verifikuara · "
                   +str(history.get("status_counts",{}).get("ready_after_directory",0))+" në pritje të regjistrit.")
        if history.get("preview_directory_ready") is False and history.get("current_directory_ready") is True:
            st.warning("Regjistri është plotësuar pas verifikimit; ekzekutoni përsëri MT-16 përpara importit.")
    tabs=st.tabs(["Porositë","Klientët","Faturimi","Përkthyesit","Historik"])
    with tabs[0]:
        table(data.get("pending_job_candidates",[]),
              ["client_name","event_type","document_type","source_language","target_language",
               "price_amount","currency","deadline_date","review_reason"],"queue_j")
    with tabs[1]:
        st.subheader("Identiteti i klientit")
        table(data.get("client_match_reviews",[]),["client_name","match_status","candidate_count","review_reason"],"queue_c")
        for r in data.get("client_match_reviews",[]):
            if r.get("candidates"):
                with st.expander(str(r.get("client_name") or "Klient")):table(r["candidates"])
        st.subheader("Të dhëna faturimi që mungojnë")
        table(data.get("client_setup_issues",[]),key="queue_setup")
        st.subheader("Porosi me identitet klienti të paplotë")
        table(data.get("job_client_review",[]),key="queue_job_links")
    with tabs[2]:
        table(data.get("pending_reviews",[]),["client_name","billing_period","job_count",
             "expected_amount","currency","reconciliation_status"],"queue_i")
    with tabs[3]:
        table(data.get("translator_reviews",[]),["translator_email","event_type","event_at",
             "job_reference","review_status","review_reason"],"queue_t")
    with tabs[4]:
        table(history.get("exceptions",[]),["direction","message_date","source_position","review_status","review_reason"],"queue_h")
    st.divider()
    st.caption("Për momentin, miratimet kryhen në workflow-t e kontrolluara në n8n. Nuk lejohen shkrime nga ky panel.")
    if mode=="live":
        u=urlsplit(config.get("api_url",""))
        if u.scheme=="https" and u.hostname:
            st.link_button("Hap n8n për miratime",f"{u.scheme}://{u.netloc}/home/workflows")

def explorer(fetcher, names=None, key="catalog"):
    names=tuple(names or DATASETS)
    selected=st.selectbox("Baza e të dhënave",names,format_func=lambda k:DATASETS[k]["label"],key=key+"_source")
    left,right=st.columns([3,1])
    search=left.text_input("Kërko në fushat e disponueshme",max_chars=200,key=key+"_search")
    limit=right.selectbox("Rreshta / faqe",[25,50,100,200],index=1,key=key+"_limit")
    page=st.number_input("Faqja",min_value=1,max_value=4001,value=1,step=1,key=key+"_page")
    offset=(int(page)-1)*limit
    if offset>100000:
        st.warning("Faqja është jashtë kufirit të kërkimit.")
        return
    try:
        with st.spinner("Duke lexuar katalogun..."):
            result=fetcher(selected,offset,limit,search)
    except DashboardError as exc:
        st.error(str(exc));return
    total=result["total"]
    c1,c2,c3=st.columns(3)
    c1.metric("Regjistrime",total)
    c2.metric("Fusha",len(result["fields"]))
    c3.metric("Faqja",f"{page} / {max(1,(total+limit-1)//limit)}")
    if offset>=total and total:
        st.warning("Faqja nuk ka të dhëna. Zgjidhni një faqe më të hershme.")
    rows=result["rows"]
    cols=list(result["fields"])
    defaults=[c for c in cols if c not in ("record_id","conversation_id","message_key","job_key","invoice_key","reconciliation_key")][:10]
    shown=st.multiselect("Kolonat",cols,default=defaults or cols[:8],format_func=col_label,key=key+"_cols_"+selected)
    table(rows,shown or cols,key=key+"_table",height=430)
    if rows and st.checkbox("Inspekto një regjistrim",key=key+"_inspect"):
        ids=list(range(len(rows)))
        def caption(i):
            r=rows[i];return " · ".join(str(r.get(k)) for k in ("record_id","job_reference","invoice_number","client_name","subject","event_type") if r.get(k) is not None)[:160]
        i=st.selectbox("Regjistrimi",ids,format_func=caption,key=key+"_detail")
        st.json(rows[i],expanded=False)
    st.caption("Katalogu është vetëm lexim. Trupi i email-it, dokumentet dhe shënimet konfidenciale nuk shfaqen.")

def _save_query(fetcher,identity,plan):
    p=validate_plan(plan)
    result=execute_query(fetcher,p)
    st.session_state["_mt_query_result"]=(identity,time.monotonic(),p,result)

def _show_result(identity):
    state=st.session_state.get("_mt_query_result")
    if not state or state[0]!=identity:return
    if time.monotonic()-state[1]>=60:
        st.session_state.pop("_mt_query_result",None)
        st.info("Rezultati ka skaduar. Ekzekutoni përsëri pyetjen për të dhëna aktuale.")
        return
    _,_,p,result=state
    st.divider();st.subheader("Rezultati i kërkimit")
    if result["source"]=="unsupported":
        st.info("Kjo pyetje nuk mund të kryhet në mënyrë të sigurt. Përdorni një raport tjetër.")
        return
    a,b,c=st.columns(3);a.metric("Rreshta përputhës",result["matched"]);b.metric("Rezultate",result["total"]);c.metric("Baza të lexuara",len(result.get("datasets",[])))
    st.caption("Burimet: "+", ".join(DATASETS[k]["label"] for k in result.get("datasets",[])))
    if result["ambiguous"]: st.warning(f"{result['ambiguous']} lidhje të paqarta nuk u shumëfishuan; fushat e lidhura mbetën bosh.")
    if result["unmatched"]: st.caption(f"Lidhje pa përputhje: {result['unmatched']}.")
    if result["excluded"]: st.warning(f"{result['excluded']} regjistrime pa vlerë të vlefshme u përjashtuan.")
    if result["order_warning"]: st.caption("Agregim i vlerave të përzgjedhura sipas monedhës. Nuk neton automatikisht notat e kreditit dhe nuk është matje e të ardhurave ose arkëtimeve.")
    table(result["rows"],key="advanced_result",height=430)
    if result["total"]>len(result["rows"]):st.caption(f"Shfaqen {len(result['rows'])} / {result['total']} rezultate; numrat u llogaritën nga rreshtat e plotë të përzgjedhur.")
    with st.expander("Plani i verifikueshëm i kërkimit"):
        st.json(p,expanded=False)
    st.caption("Llogaritje lokale mbi të dhënat e lexuara. Ndryshimet e njëkohshme në burim mund të kërkojnë rifreskim.")

def query_lab(data,fetcher,mode,identity):
    st.title("Asistenti AI")
    st.caption("Pyetje në shqip ose anglisht, kërkime në të gjitha bazat operative, lidhje të kontrolluara dhe llogaritje lokale.")
    try: ai_config=dict(st.secrets.get("assistant",{}))
    except Exception: ai_config={}
    ai_enabled=mode=="live" and ai_config.get("enabled") is True and bool(ai_config.get("api_key"))
    ai_tab, builder_tab, finance_tab=st.tabs(["Pyet të gjitha bazat","Ndërto kërkimin","Raporte financiare"])
    with ai_tab:
        st.markdown("**Shembuj pyetjesh**")
        st.caption("Cilat porosi të dorëzuara nuk kanë faturim të verifikuar? · Sa ngjarje përkthyesish ka sipas statusit? · Shfaq zërat e faturave dhe klientin e faturës për një periudhë.")
        if not ai_enabled:
            st.info("AI aktivizohet në modalitetin live me sekretin ekzistues të OpenAI. Ndërtuesi i kërkimit dhe raportet funksionojnë edhe pa çelës.")
        else:
            st.caption("Dërgohet vetëm pyetja dhe skema e fushave, jo regjistrimet ose rezultatet. Mos shkruani tekst dokumentesh, çelësa ose të dhëna personale në pyetje.")
            with st.form("advanced_ai",clear_on_submit=True):
                q=st.text_area("Pyetja",max_chars=1200,placeholder="Cilat porosi aktive i kanë afatet këtë javë?")
                consent=st.checkbox("Pranoj dërgimin e pyetjes te OpenAI; përdorimi i API-së mund të tarifohet.")
                submit=st.form_submit_button("Analizo",type="primary")
            if submit:
                st.session_state.pop("_mt_query_result",None)
                if not consent:st.warning("Konfirmoni dërgimin e pyetjes.")
                elif time.monotonic()-st.session_state.get("_mt_advanced_last",-100)<5:st.warning("Prisni disa sekonda para pyetjes tjetër.")
                else:
                    st.session_state["_mt_advanced_last"]=time.monotonic()
                    try:
                        with st.spinner("Duke planifikuar dhe lexuar burimet..."):
                            _save_query(fetcher,identity,plan_ai(q,business_date(data),ai_config))
                    except (QueryError,DashboardError) as exc:st.error(str(exc))
                    except Exception:st.error("Kërkimi nuk u përpunua.")
    with builder_tab:
        source=st.selectbox("Burimi",tuple(DATASETS),format_func=lambda k:DATASETS[k]["label"],key="adv_builder_source")
        options=[k for k,v in RELATIONS.items() if v[0]==source]
        joins=st.multiselect("Lidh me baza të tjera (opsionale)",options,max_selections=2,
                             format_func=lambda k:DATASETS[RELATIONS[k][2]]["label"]+" · "+REL_LABELS[k],key="adv_joins_"+source)
        fields=fields_for(source,joins)
        op=st.selectbox("Operacioni",OPS,format_func=lambda v:OP_LABELS[v],key="adv_operation")
        count=st.number_input("Numri i filtrave",0,4,0,key="adv_filter_count")
        field_key=source+"_"+"_".join(joins)
        numeric=[k for k,v in fields.items() if v=="number" and k.split(".")[-1]!="record_id" and not k.split(".")[-1].endswith("_id")]
        if op not in ("rows","count") and not numeric:
            st.info("Ky burim nuk ka fushë numerike të përshtatshme për agregim.")
        else:
            with st.form("adv_builder"):
                p=blank_plan(source);p["joins"]=joins;p["operation"]=op
                if op=="rows":
                    p["select"]=st.multiselect("Kolonat (opsionale)",list(fields),max_selections=16,format_func=col_label,key="adv_select_"+field_key)
                else:
                    if op!="count":p["metric_field"]=st.selectbox("Fusha numerike",numeric,format_func=col_label,key="adv_metric_"+field_key)
                    p["group_by"]=st.multiselect("Grupo sipas",list(fields),max_selections=3,format_func=col_label,key="adv_groups_"+field_key)
                for i in range(int(count)):
                    f1,f2,f3=st.columns([2,1.5,2])
                    field=f1.selectbox(f"Fusha {i+1}",list(fields),format_func=col_label,key=f"adv_field_{field_key}_{i}")
                    operator=f2.selectbox(f"Filtri {i+1}",FILTER_OPS,format_func=lambda v:FILTER_LABELS[v],key=f"adv_op_{i}")
                    value=f3.text_input(f"Vlera {i+1}",max_chars=200,key=f"adv_val_{i}")
                    p["filters"].append(dict(field=field,op=operator,value=value))
                sort_options=["",*fields] if op=="rows" else ["","value",*p["group_by"]]
                p["sort_by"]=st.selectbox("Rendit sipas",sort_options,format_func=lambda x:col_label(x) if x else "Parazgjedhje",key="adv_sort_"+field_key+"_"+op)
                p["descending"]=st.checkbox("Rendit zbritës");p["limit"]=st.selectbox("Rezultate maksimum",[25,50,100,200],index=2)
                submitted=st.form_submit_button("Ekzekuto kërkimin",type="primary")
            if submitted:
                st.session_state.pop("_mt_query_result",None)
                try:
                    with st.spinner("Duke lexuar bazat..."):_save_query(fetcher,identity,p)
                except (QueryError,DashboardError) as exc:st.error(str(exc))
                except Exception:st.error("Kërkimi nuk u përpunua.")
    with finance_tab:
        render_assistant(data,mode,identity)
    _show_result(identity)

def quotations_view(fetcher, mode, config):
    st.title("Ofertat")
    st.caption("Nga kërkesa për çmim deri te porosia. Pa dërgim automatik ose ndryshim çmimi.")
    try:
        rows = load_all(fetcher, "quotations")
    except DashboardError as exc:
        st.error(str(exc)); return
    show_tests = st.checkbox("Përfshi ofertat e shënuara si test", value=False)
    rows = [r for r in rows if r.get("quote_status") != "superseded" and (show_tests or r.get("is_test") is not True)]
    pending = [r for r in rows if r.get("quote_status") == "awaiting_quote"]
    sent = [r for r in rows if r.get("quote_status") == "quote_sent"]
    accepted = [r for r in rows if r.get("quote_status") == "accepted"]
    converted = [r for r in rows if r.get("quote_status") == "converted"]
    follow = [r for r in rows if r.get("follow_up_required") is True]
    review = [r for r in rows if r.get("needs_review") is True]
    closed = [r for r in rows if r.get("quote_status") in ("declined","expired","cancelled")]
    for c,label,count in zip(st.columns(5),["Pa ofertë","Oferta dërguar","Pranuar","Në porosi","Ndjekje"],[len(pending),len(sent),len(accepted),len(converted),len(follow)]):
        c.metric(label,count)
    if review:
        st.warning(f"{len(review)} oferta kërkojnë verifikim; mund të përfshijnë kërkesa të përsëritura.")
    totals = {}
    for r in sent:
        if r.get("needs_review") or not r.get("currency") or r.get("quoted_amount") is None:
            continue
        cur = r["currency"]
        totals[cur] = totals.get(cur, decimal_amount(0)) + decimal_amount(r["quoted_amount"])
    if totals:
        st.subheader("Vlera e ofertave të hapura, sipas monedhës")
        for c,(currency,total) in zip(st.columns(min(len(totals),6)),sorted(totals.items())[:6]):
            c.metric(currency,f"{total:,.2f}")
        if len(totals)>6:
            st.caption("Monedha të tjera: "+", ".join(f"{k} {v:,.2f}" for k,v in sorted(totals.items())[6:]))
    st.caption("Vlerat e ofertave nuk janë të ardhura; përjashtohen vlerat e panjohura dhe ofertat për verifikim.")
    sent_evidence = [r for r in rows if r.get("quoted_at") and not r.get("needs_review")]
    if sent_evidence:
        won = sum(r.get("quote_status") in ("accepted","converted") for r in sent_evidence)
        response_hours = []
        for r in sent_evidence:
            try:
                start = datetime.fromisoformat(str(r["request_at"]).replace("Z","+00:00"))
                end = datetime.fromisoformat(str(r["quoted_at"]).replace("Z","+00:00"))
                hours = (end-start).total_seconds()/3600
                if hours>=0:response_hours.append(hours)
            except (ValueError, TypeError, KeyError):pass
        c1,c2=st.columns(2)
        c1.metric("Pranime nga ofertat e dërguara",f"{won/len(sent_evidence):.0%}",help="Përfshin ofertat ende në pritje; vetëm me dëshmi kohore dhe pa verifikim.")
        c2.metric("Koha mediane e përgjigjes",f"{median(response_hours):.1f} orë" if response_hours else "—")

    tabs = st.tabs(["Për ndjekje","Pa ofertë","Oferta dërguar","Pranuar / Porosi","Për verifikim","Mbyllur","Të gjitha"])
    fields=["client_name","client_email","document_type","source_language","target_language","quote_status","quoted_amount","currency","request_at","quoted_at","follow_up_due_at","job_reference","needs_review","review_reason","is_test"]
    for i, (tab, selection) in enumerate(zip(tabs,[follow,pending,sent,accepted+converted,review,closed,rows])):
        with tab:
            table(selection,fields,key=f"quote_table_{i}",height=350)
    st.caption("Ndjekje: pas 24 orësh pa ofertë ose 72 orësh pa përgjigje ndaj ofertës. Asnjë email nuk dërgohet automatikisht.")
    if mode=="live":
        u=urlsplit(config.get("api_url",""))
        if u.scheme=="https" and u.hostname:
            st.link_button("Hap n8n për verifikim dhe mbyllje",f"{u.scheme}://{u.netloc}/home/workflows")
