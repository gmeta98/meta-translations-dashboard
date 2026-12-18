"""Smoke test all dashboard pages with entirely invented data."""
import unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest

class StreamlitDemoTest(unittest.TestCase):
    def test_all_pages_and_query_builder(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30)
        app.secrets["dashboard"] = {"mode": "demo"}
        app.run()
        self.assertFalse(app.exception)
        for page in app.sidebar.radio[0].options:
            with self.subTest(page=page):
                app.sidebar.radio[0].set_value(page).run()
                self.assertFalse(app.exception)
        self.assertEqual(app.sidebar.radio[0].value, "Asistenti AI")
        submit = next(b for b in app.button if b.label == "Ekzekuto kërkimin")
        submit.click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)

if __name__ == "__main__":
    unittest.main()
