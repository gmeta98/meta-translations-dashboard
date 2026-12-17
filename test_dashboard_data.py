import unittest
from unittest.mock import patch
from decimal import Decimal
from dashboard_data import authorized, balances, DashboardError, demo_data, fetch_dashboard, open_sales, validate

class DashboardDataTests(unittest.TestCase):
    def test_demo_contract_and_balances(self):
        data = validate(demo_data())
        self.assertEqual(data["summary"]["total_jobs"], len(data["jobs"]))
        self.assertEqual(balances(open_sales(data["invoices"])), {"ALL": Decimal("5000")})

    def test_reject_wrong_tenant_expired_unlisted(self):
        claims = {"tid":"t","oid":"u","iss":"https://login.microsoftonline.com/t/v2.0","exp":100}
        config = {"tenant_id":"t","allowed_object_ids":["u"]}
        self.assertTrue(authorized(claims, config, now=99))
        self.assertFalse(authorized(claims, config, now=100))
        self.assertFalse(authorized(dict(claims, oid="other"), config, now=99))
        self.assertFalse(authorized(dict(claims, tid="other"), config, now=99))
        self.assertFalse(authorized(claims, {"tenant_id":"t","allowed_object_ids":[]}, now=99))

    def test_reject_malformed_contract(self):
        with self.assertRaises(DashboardError):
            validate({"schema_version":"1.0"})

    def test_no_unsafe_url_or_test_endpoint(self):
        with patch("dashboard_data.build_opener") as opener:
            for url in ["http://example.com/webhook/mt-dashboard-data",
                        "https://example.com/webhook-test/mt-dashboard-data",
                        "https://example.com/webhook/mt-dashboard-data?secret=1"]:
                with self.assertRaises(DashboardError):
                    fetch_dashboard(url, "dummy")
            opener.assert_not_called()

    def test_only_posted_positive_sales(self):
        def row(**changes):
            return dict({"move_type":"out_invoice","invoice_status":"posted",
                         "payment_status":"not_paid","outstanding_amount":10,"currency":"EUR"}, **changes)
        rows = [row(), row(move_type="out_refund"), row(invoice_status="draft"),
                row(payment_status="reversed"), row(outstanding_amount=0),
                row(outstanding_amount=None)]
        self.assertEqual(balances(open_sales(rows)), {"EUR": Decimal(10)})

if __name__ == "__main__":
    unittest.main()
