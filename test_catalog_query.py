import unittest
from unittest.mock import patch
from decimal import Decimal
from catalog_schema import DATASETS
from catalog_data import catalog_url, make_fetcher, load_all, validate_page
from dashboard_data import DashboardError,demo_data,open_sales
from data_query import blank_plan,validate_plan,execute_query,QueryError,fields_for,RELATIONS

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.fetch = make_fetcher(demo_data(),"demo",{})
    def test_every_dataset_and_projection(self):
        self.assertEqual(len(DATASETS),16)
        for source,spec in DATASETS.items():
            rows=load_all(self.fetch,source)
            for r in rows:
                self.assertEqual(set(r),set(spec["fields"]))
                self.assertNotIn("body_text",r)
                self.assertNotIn("evidence",r)
                self.assertNotIn("events_json",r)
    def test_quotation_pipeline_query(self):
        p=blank_plan("quotations")
        p.update(operation="sum",metric_field="quoted_amount",group_by=["currency"],
                 filters=[{"field":"quote_status","op":"eq","value":"quote_sent"}])
        r=execute_query(self.fetch,p)
        self.assertEqual(r["matched"],1)
        self.assertEqual(r["rows"][0]["currency"],"EUR")
        self.assertEqual(Decimal(str(r["rows"][0]["value"])),Decimal("80"))
    def test_only_fixed_path(self):
        url=catalog_url("https://example.invalid/webhook/mt-dashboard-data","jobs",0,50,"a&b")
        self.assertTrue(url.startswith("https://example.invalid/webhook/mt-dashboard-catalog?"))
        self.assertIn("search=a%26b",url)
        with self.assertRaises(DashboardError):catalog_url("https://example.invalid/evil","jobs")
        with self.assertRaises(DashboardError):catalog_url("https://example.invalid/webhook/mt-dashboard-data","MT_QA_Emails")
        with self.assertRaises(DashboardError):catalog_url("http://example.invalid/webhook/mt-dashboard-data","jobs")
    def test_expected_contract(self):
        p=self.fetch("jobs",0,50,"")
        self.assertEqual(validate_page(p,"jobs",0,50)["total"],3)
        p["rows"][0]["secret"]="not allowed"
        with self.assertRaises(DashboardError):validate_page(p,"jobs",0,50)
    def test_incomplete_pagination_fails(self):
        def broken(*_):
            return {"total":6,"rows":[{"record_id":1}],"has_more":False}
        with self.assertRaises(DashboardError):load_all(broken,"jobs")
    def test_demo_makes_no_network(self):
        with patch("catalog_data.fetch_page",side_effect=RuntimeError("network forbidden")):
            self.assertEqual(self.fetch("invoices",0,50,"")["total"],2)
    def test_generic_count(self):
        p=blank_plan("jobs")
        p.update(operation="count",group_by=["job_status"])
        r=execute_query(self.fetch,p)
        self.assertEqual(r["matched"],3)
        self.assertEqual(sum(x["value"] for x in r["rows"]),3)
    def test_many_to_one_join(self):
        p=blank_plan("invoice_lines");p.update(joins=["line_invoice"],select=["product_name","line_invoice.client_name","total"])
        r=execute_query(self.fetch,p)
        self.assertEqual(r["matched"],1)
        self.assertEqual(r["rows"][0]["line_invoice.client_name"],"Klienti Demo A")
    def test_cross_database_link(self):
        p=blank_plan("invoice_links");p.update(joins=["link_job","link_invoice"],select=["link_job.job_reference","link_invoice.invoice_number"])
        r=execute_query(self.fetch,p)
        self.assertEqual(r["rows"][0]["link_job.job_reference"],"DEMO-003")
        self.assertEqual(r["rows"][0]["link_invoice.invoice_number"],"DEMO-F001")
    def test_currency_must_be_separate(self):
        p=blank_plan("invoices");p.update(operation="sum",metric_field="total")
        p=validate_plan(p)
        self.assertIn("currency",p["group_by"])
        r=execute_query(self.fetch,p)
        self.assertEqual({(x["currency"],Decimal(x["value"])) for x in r["rows"]},{("ALL",Decimal("5000")),("EUR",Decimal("30"))})
    def test_filter_boolean_and_date(self):
        p=blank_plan("email_analysis");p.update(filters=[{"field":"needs_review","op":"eq","value":"true"}])
        self.assertEqual(execute_query(self.fetch,p)["matched"],1)
        p=blank_plan("emails");p.update(filters=[{"field":"received_at","op":"gte","value":"2099-01-01"}])
        self.assertEqual(execute_query(self.fetch,p)["matched"],0)
    def test_reject_unknown_and_malformed(self):
        for source in ("__proto__","MT_QA_Emails","sql"):
            with self.assertRaises(QueryError):validate_plan(blank_plan(source))
        p=blank_plan("emails");p["select"]=["body_text"]
        with self.assertRaises(QueryError):validate_plan(p)
        p=blank_plan("invoices");p.update(operation="sum",metric_field="invoice_id")
        with self.assertRaises(QueryError):validate_plan(p)
        p=blank_plan("jobs");p["joins"]=["link_invoice"]
        with self.assertRaises(QueryError):validate_plan(p)
        p=blank_plan("jobs");p["limit"]=True
        with self.assertRaises(QueryError):validate_plan(p)
    def test_ambiguous_join_does_not_multiply(self):
        def fake(dataset,offset,limit,search):
            p=self.fetch(dataset,offset,limit,search)
            if dataset=="invoices":
                dup=dict(p["rows"][0],record_id=999)
                p["rows"]=p["rows"]+[dup];p["total"]+=1
            return p
        p=blank_plan("invoice_lines");p.update(joins=["line_invoice"],select=["line_invoice.client_name"])
        r=execute_query(fake,p)
        self.assertEqual(r["matched"],1)
        self.assertEqual(r["ambiguous"],1)
        self.assertIsNone(r["rows"][0]["line_invoice.client_name"])
    def test_all_direct_relations_valid(self):
        for name,(source,left,target,right) in RELATIONS.items():
            self.assertIn(left,DATASETS[source]["fields"])
            self.assertIn(right,DATASETS[target]["fields"])
            self.assertIn(name+"."+right,fields_for(source,[name]))
    def test_reversed_invoice_not_open(self):
        inv={"move_type":"out_invoice","invoice_id":1,"invoice_status":"posted","outstanding_amount":20}
        credit={"move_type":"out_refund","invoice_status":"posted","reversed_invoice_id":1}
        self.assertEqual(open_sales([inv,credit]),[])

if __name__=="__main__":unittest.main()
