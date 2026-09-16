"""SSRF guards, redirects, size cap, and job-import helpers (no live network)."""

import unittest
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import MagicMock

from job_import import extract_job_fields, html_to_text, import_job_url
from job_import_service import ImportCancelled, import_job_with_llm, ui_callback
from url_safety import UrlSafetyError, assert_public_url, safe_fetch


class UrlSafetyTests(unittest.TestCase):
    def test_blocks_localhost_credentials_and_private_ips(self):
        blocked = (
            "http://127.0.0.1/",
            "https://localhost/job",
            "http://10.0.0.5/x",
            "http://192.168.1.9/x",
            "http://169.254.169.254/latest",
            "http://metadata.google.internal/",
            "http://foo.local/job",
            "http://intranet.internal/job",
            "http://user:pass@example.com/job",
            "file:///etc/passwd",
            "ftp://example.com/job",
        )
        for url in blocked:
            with self.assertRaises(UrlSafetyError):
                assert_public_url(url, resolve_fn=lambda _h: ["8.8.8.8"])

    def test_blocks_host_that_resolves_private(self):
        with self.assertRaises(UrlSafetyError):
            assert_public_url(
                "https://jobs.example.com/x",
                resolve_fn=lambda _h: ["10.1.1.1"],
            )
        ok, ips = assert_public_url(
            "https://jobs.example.com/x",
            resolve_fn=lambda _h: ["1.1.1.1", "8.8.8.8"],
        )
        self.assertIn("jobs.example.com", ok)
        self.assertEqual(ips, ["1.1.1.1", "8.8.8.8"])

    def test_redirect_revalidates_and_caps_body(self):
        hops = {"https://jobs.example.com/a": 0}

        class FakeHeaders(dict):
            def get_content_charset(self):
                return "utf-8"

        def opener_fn():
            opener = MagicMock()

            def open_fn(request, timeout=12):
                url = request.full_url
                hops[url] = hops.get(url, 0) + 1
                if url.endswith("/a"):
                    raise HTTPError(
                        url, 302, "Found", {"Location": "https://cdn.example.com/b"}, BytesIO()
                    )
                if url.endswith("/big"):
                    resp = MagicMock()
                    resp.headers = FakeHeaders({"Content-Type": "text/html"})
                    resp.geturl.return_value = url
                    resp.read.side_effect = [b"x" * 65536, b"x" * (2 * 1024 * 1024)]
                    resp.__enter__.return_value = resp
                    resp.__exit__.return_value = False
                    return resp
                resp = MagicMock()
                resp.headers = FakeHeaders({"Content-Type": "text/html; charset=utf-8"})
                resp.geturl.return_value = url
                resp.read.side_effect = [b"<p>Acme hiring</p>", b""]
                resp.__enter__.return_value = resp
                resp.__exit__.return_value = False
                return resp

            opener.open.side_effect = open_fn
            return opener

        canonical, body, ctype = safe_fetch(
            "https://jobs.example.com/a",
            opener_fn=opener_fn,
            resolve_fn=lambda _h: ["1.1.1.1"],
        )
        self.assertEqual(canonical, "https://cdn.example.com/b")
        self.assertIn(b"Acme", body)
        self.assertIn("text/html", ctype)
        with self.assertRaises(UrlSafetyError):
            safe_fetch(
                "https://jobs.example.com/big",
                opener_fn=opener_fn,
                resolve_fn=lambda _h: ["1.1.1.1"],
            )


class JobImportFallbackTests(unittest.TestCase):
    def test_js_thin_page_uses_search_fallback(self):
        def fetch(_url, timeout=12):
            return "https://jobs.example.com/x", b"<html></html>", "text/html"

        def search(_url):
            return "Acme Corp is hiring a Machine Learning Engineer to ship models."

        fields = import_job_url(
            "https://jobs.example.com/x",
            search_fn=search,
            fetch_fn=fetch,
        )
        self.assertIn("Acme", fields["description"])
        self.assertEqual(fields["job_url"], "https://jobs.example.com/x")

    def test_malformed_model_json_keeps_page_text(self):
        data = extract_job_fields("page text here " * 20, complete_fn=lambda _m: "not json")
        self.assertTrue(data["description"])

    def test_html_to_text_strips_script(self):
        text = html_to_text("<script>steal()</script><p>Hello role</p>")
        self.assertIn("Hello role", text)
        self.assertNotIn("steal", text)

    def test_cancel_before_parse(self):
        with self.assertRaises(ImportCancelled):
            import_job_with_llm(
                "https://jobs.example.com/x",
                complete_fn=lambda _m: "{}",
                search_fn=lambda _u: "",
                should_cancel=lambda: True,
            )

    def test_ui_callback_uses_after(self):
        seen = []

        class Widget:
            def after(self, _ms, fn):
                seen.append("after")
                fn()

        wrapped = ui_callback(Widget(), lambda value: seen.append(value))
        wrapped("ok")
        self.assertEqual(seen, ["after", "ok"])
