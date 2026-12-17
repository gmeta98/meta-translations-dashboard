import json
import unittest
from datetime import date
from unittest.mock import patch, MagicMock

from dashboard_data import demo_data
from business_assistant import (
    AssistantError, execute_report, validate_plan, plan_question,
)

def plan(kind, **overrides):
    return dict({"report": kind, "client": "", "start": "", "end": "",
                 "compare_start": "", "compare_end": "", "language": "en"}, **overrides)

class AssistantTests(unittest.TestCase):
    def test_outstanding_separate_currency_and_only_posted_sales(self):
        data = demo_data()
        invoice = data["invoices"][1]
        data["invoices"] += [
            dict(invoice, currency="EUR", outstanding_amount=21),
            dict(invoice, invoice_status="draft", outstanding_amount=10000),
            dict(invoice, move_type="out_refund", outstanding_amount=5000),
        ]
        rows = execute_report(data, plan("outstanding"))["rows"]
        self.assertEqual({r["currency"]: r["amount"] for r in rows}, {"EUR":"21.00", "ALL":"5,000.00"})

    def test_billing_comparison_and_credits(self):
        data = demo_data()
        invoice = data["invoices"][1]
        data["invoices"] = [
            dict(invoice, invoice_date="2026-12-01", total=1000),
            dict(invoice, invoice_date="2026-12-02", total=200, move_type="out_refund"),
            dict(invoice, invoice_date="2026-12-03", total=5000, invoice_status="draft"),
            dict(invoice, invoice_date="2025-12-09", total=600),
        ]
        result = execute_report(data, plan("billing", start="2026-12-01", end="2026-12-31",
                                            compare_start="2025-12-01", compare_end="2025-12-31"))
        self.assertEqual([r["amount"] for r in result["rows"]], ["800.00", "600.00"])

    def test_unreconciled_and_client_filter(self):
        data = demo_data()
        self.assertEqual(len(execute_report(data, plan("unreconciled"))["rows"]), 1)
        self.assertEqual(execute_report(data, plan("unreconciled", client="demo a"))["rows"], [])
        data["invoice_links"].append({"job_key": data["jobs"][1]["job_key"], "link_status":"approved"})
        self.assertEqual(execute_report(data, plan("unreconciled"))["rows"], [])

    def test_deadlines_and_missing_dates(self):
        data = demo_data()
        data["business_date"] = "2026-12-17"
        data["jobs"][0]["deadline_date"] = "2026-12-18"
        rows = execute_report(data, plan("deadlines", start="2026-12-18", end="2026-12-18"))["rows"]
        self.assertEqual([r["job_reference"] for r in rows], ["DEMO-001"])
        self.assertEqual(execute_report(data, plan("deadlines", start="2026-12-19", end="2026-12-19"))["rows"], [])

    def test_invalid_reports_and_filters(self):
        for wrong in (plan("delete"), plan("billing", start="2026-13-01"),
                      plan("overview", client="demo"), plan("outstanding", start="2026-01-01"),
                      plan("billing", compare_start="2026-01-01"),
                      dict(plan("billing"), sql="SELECT *")):
            with self.subTest(wrong=wrong), self.assertRaises(AssistantError):
                validate_plan(wrong)

    def test_api_request_is_bounded_no_business_data_and_nonpersistent(self):
        answer = plan("outstanding")
        mock_response = {"status":"completed", "output":[{"type":"message","content":[{"type":"output_text","text":json.dumps(answer)}]}]}
        with patch("business_assistant.build_opener") as build:
            response = MagicMock()
            response.read.return_value = json.dumps(mock_response).encode()
            build.return_value.open.return_value.__enter__.return_value = response
            data = plan_question("Who has open balances?", date(2026,12,17), {"enabled":True,"api_key":"dummy-test"})
            req = build.return_value.open.call_args.args[0]
            body = json.loads(req.data)
            self.assertEqual(req.full_url, "https://api.openai.com/v1/responses")
            self.assertEqual(data, answer)
            self.assertEqual(body["input"], "Who has open balances?")
            self.assertFalse(body["store"])
            self.assertNotIn("dummy-test", json.dumps(body))
            self.assertNotIn("Klienti Demo", json.dumps(body))
            self.assertNotIn("tools", body)
            self.assertEqual(body["max_output_tokens"], 900)
            self.assertTrue(body["text"]["format"]["strict"])

    def test_disabled_no_request(self):
        with patch("business_assistant.build_opener") as build:
            with self.assertRaises(AssistantError):
                plan_question("test", date(2026,12,17), {"enabled":False,"api_key":"dummy"})
            build.assert_not_called()

    def test_incomplete_or_refused_model_response(self):
        for result in [{"status":"incomplete"}, {"status":"completed","output":[{"type":"message","content":[{"type":"refusal","refusal":"No"}]}]}]:
            with patch("business_assistant.build_opener") as build:
                response = MagicMock()
                response.read.return_value = json.dumps(result).encode()
                build.return_value.open.return_value.__enter__.return_value = response
                with self.assertRaises(AssistantError):
                    plan_question("hello", date(2026,12,17), {"enabled":True,"api_key":"dummy"})

if __name__ == "__main__":
    unittest.main()
