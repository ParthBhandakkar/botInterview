"""Job import HTML and JSON helpers (no network)."""

import unittest

from job_import import extract_job_fields, html_to_text, import_job_url, parse_job_json
from url_safety import UrlSafetyError


class HtmlToTextTests(unittest.TestCase):
    def test_strips_script_and_keeps_body(self):
        html = "<html><script>ignore()</script><h1>Acme</h1><p>Build ML systems.</p></html>"
        text = html_to_text(html)
        self.assertIn("Acme", text)
        self.assertIn("Build ML", text)
        self.assertNotIn("ignore", text)


class ParseJobJsonTests(unittest.TestCase):
    def test_reads_object_inside_noise(self):
        raw = 'here you go\n{"company": "Acme", "title": "MLE", "description": "Ship models"}\n'
        data = parse_job_json(raw)
        self.assertEqual(data["company"], "Acme")
        self.assertEqual(data["title"], "MLE")

    def test_extract_without_llm_keeps_text(self):
        data = extract_job_fields("Acme Corp is hiring an MLE.")
        self.assertIn("Acme", data["description"])

    def test_extract_with_mocked_llm(self):
        def complete(_messages):
            return '{"company": "Nova", "title": "Engineer", "description": "Do stuff"}'

        data = extract_job_fields("page text here " * 20, complete_fn=complete)
        self.assertEqual(data["company"], "Nova")
        self.assertEqual(data["title"], "Engineer")

    def test_blocked_url_raises(self):
        with self.assertRaises(UrlSafetyError):
            import_job_url("http://127.0.0.1/secret")
