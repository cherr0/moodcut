from __future__ import annotations

import base64
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

from PIL import Image

from tests import PRESETS  # noqa: F401
from mclib import providers
from mclib.providers import base, gemini_credit, openai_credit


def png_bytes(size=(8, 8)):
    b = io.BytesIO()
    Image.new("RGBA", size, (255, 0, 0, 128)).save(b, "PNG")
    return b.getvalue()


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class CreditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wd = Path(self.tmp.name)
        self.ref = self.wd / "ref.png"
        self.ref.write_bytes(png_bytes((32, 32)))
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for k in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
            os.environ.pop(k, None)
        self.cfg = {"credit": {"openai_model": "gpt-image-1", "gemini_model": "some-image-model"}}

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_redact(self):
        self.assertEqual(base.redact("key=abc123 and abc123", ["abc123"]), "key=*** and ***")
        self.assertEqual(base.redact("x", ["", None]), "x")

    def test_openai_request_shape(self):
        req = openai_credit.build_request("p", self.ref, "gpt-image-1", "1024x1024", True, "sk-test")
        self.assertEqual(req.full_url, "https://api.openai.com/v1/images/edits")
        self.assertEqual(req.get_method(), "POST")
        self.assertIn(b'name="background"', req.data)
        self.assertIn(b"transparent", req.data)
        self.assertIn(b'name="image"', req.data)
        self.assertEqual(req.get_header("Authorization"), "Bearer sk-test")

    def test_openai_size_and_transparency(self):
        self.assertEqual(openai_credit.size_for([4, 4, 4]), "1536x1024")
        self.assertEqual(openai_credit.size_for([3, 3, 3]), "1024x1024")
        self.assertEqual(openai_credit.size_for([2, 2, 2]), "1024x1536")
        self.assertEqual(openai_credit.size_for(None), "1024x1024")
        self.assertTrue(providers.get_provider("openai", self.cfg, self.wd).transparent)
        other = {"credit": {"openai_model": "gpt-image-2", "gemini_model": None}}
        self.assertFalse(providers.get_provider("openai", other, self.wd).transparent)

    def test_gemini_request_shape(self):
        req = gemini_credit.build_request("p", self.ref, "some-model", "g-test")
        self.assertTrue(req.full_url.endswith("/models/some-model:generateContent"))
        self.assertEqual(req.get_header("X-goog-api-key"), "g-test")
        body = json.loads(req.data)
        parts = body["contents"][0]["parts"]
        self.assertEqual(parts[0]["text"], "p")
        self.assertIn("data", parts[1]["inline_data"])

    def test_openai_sends_real_png_for_a_jpg_reference(self):
        jpg = self.wd / "ref.jpg"
        Image.new("RGB", (2400, 2400), (10, 20, 30)).save(jpg)
        req = openai_credit.build_request("p", jpg, "gpt-image-1", "1024x1024", True, "sk-test")
        self.assertIn(b'filename="reference.png"', req.data)
        self.assertIn(b"\x89PNG\r\n\x1a\n", req.data)      # 진짜 PNG 바이트가 들어간다
        self.assertLess(len(req.data), 2_000_000)             # 큰 참조는 줄여 보낸다

    def test_gemini_sends_capped_reference(self):
        jpg = self.wd / "big.jpg"
        Image.new("RGB", (3000, 3000), (9, 9, 9)).save(jpg)
        body = json.loads(gemini_credit.build_request("p", jpg, "m", "g").data)
        raw = base64.b64decode(body["contents"][0]["parts"][1]["inline_data"]["data"])
        self.assertEqual(max(Image.open(io.BytesIO(raw)).size), 1536)

    def test_check_reports_missing_key_with_guide(self):
        r = providers.get_provider("openai", self.cfg, self.wd).check()
        self.assertFalse(r["ok"])
        self.assertIn("OPENAI_API_KEY", r["guide"])

    def test_key_from_dotenv(self):
        (self.wd / ".env").write_text("OPENAI_API_KEY=sk-from-env-file\n", encoding="utf-8")
        p = providers.get_provider("openai", self.cfg, self.wd)
        self.assertTrue(p.check()["ok"])
        self.assertNotIn("sk-from-env-file", json.dumps(p.check()))

    def test_key_from_dotenv_export_form(self):
        (self.wd / ".env").write_text('export\tOPENAI_API_KEY="sk-exported"\n', encoding="utf-8")
        self.assertEqual(base.read_key("OPENAI_API_KEY", self.wd), "sk-exported")

    def test_openai_success_writes_png(self):
        os.environ["OPENAI_API_KEY"] = "sk-test"
        body = json.dumps({"data": [{"b64_json": base64.b64encode(png_bytes()).decode()}]}).encode()
        with mock.patch.object(openai_credit, "urlopen", return_value=FakeResp(body)):
            r = providers.get_provider("openai", self.cfg, self.wd).generate("p", [self.ref], self.wd / "o.png", [3, 3, 3])
        self.assertTrue(r["ok"], r)
        self.assertEqual(Image.open(self.wd / "o.png").size, (8, 8))

    def test_gemini_success_camel_case(self):
        os.environ["GEMINI_API_KEY"] = "g-test"
        body = json.dumps({"candidates": [{"content": {"parts": [
            {"text": "ok"}, {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png_bytes()).decode()}}]}}]}).encode()
        with mock.patch.object(gemini_credit, "urlopen", return_value=FakeResp(body)):
            r = providers.get_provider("gemini", self.cfg, self.wd).generate("p", [self.ref], self.wd / "g.png", [2])
        self.assertTrue(r["ok"], r)

    def test_key_never_in_error_or_log(self):
        os.environ["OPENAI_API_KEY"] = "sk-test-SECRET"
        err = HTTPError("https://api.openai.com/v1/images/edits", 500, "boom", {},
                        io.BytesIO(b'{"error": "bad key sk-test-SECRET"}'))
        with mock.patch.object(openai_credit, "urlopen", side_effect=err):
            r = providers.get_provider("openai", self.cfg, self.wd).generate("p", [self.ref], self.wd / "o.png", None)
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "HTTP")
        self.assertNotIn("SECRET", json.dumps(r))

    def test_redact_hides_partial_key(self):
        key = "sk-" + "A" * 40
        self.assertNotIn(key[:20], base.redact("boom " + key[:25] + " end", [key]))
        self.assertIn("ok", base.redact("ok", [key]))

    def test_truncated_body_never_leaks_key_prefix(self):
        key = "sk-proj-" + "S" * 160
        os.environ["OPENAI_API_KEY"] = key
        # 키가 300자 잘림 경계에 걸치게 둔다
        body = (b'{"error": {"pad": "' + b"x" * 218 + b'", "message": "Incorrect API key provided: '
                + key.encode() + b'"}}')
        err = HTTPError("u", 500, "m", {}, io.BytesIO(body))
        with mock.patch.object(openai_credit, "urlopen", side_effect=err):
            r = providers.get_provider("openai", self.cfg, self.wd).generate("p", [self.ref], self.wd / "o.png", None)
        text = json.dumps(r, ensure_ascii=False)
        self.assertNotIn(key[:16], text)
        self.assertNotIn("SSSSSSSS", text)

    def test_gemini_invalid_key_is_auth(self):
        os.environ["GEMINI_API_KEY"] = "g-bad"
        err = HTTPError("u", 400, "m", {}, io.BytesIO(b'{"error":{"status":"INVALID_ARGUMENT","message":"API key not valid"}}'))
        with mock.patch.object(gemini_credit, "urlopen", side_effect=err):
            r = providers.get_provider("gemini", self.cfg, self.wd).generate("p", [self.ref], self.wd / "g.png", None)
        self.assertEqual(r["code"], "AUTH")

    def test_unexpected_response_shape_is_handled(self):
        os.environ["OPENAI_API_KEY"] = "sk-x"
        with mock.patch.object(openai_credit, "urlopen", return_value=FakeResp(b'{"data": null}')):
            r = providers.get_provider("openai", self.cfg, self.wd).generate("p", [self.ref], self.wd / "o.png", None)
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "HTTP")

    def test_status_codes_map(self):
        os.environ["OPENAI_API_KEY"] = "sk-x"
        for status, code in ((401, "AUTH"), (403, "AUTH"), (429, "QUOTA")):
            err = HTTPError("u", status, "m", {}, io.BytesIO(b"{}"))
            with mock.patch.object(openai_credit, "urlopen", side_effect=err):
                r = providers.get_provider("openai", self.cfg, self.wd).generate("p", [self.ref], self.wd / "o.png", None)
            self.assertEqual(r["code"], code)


if __name__ == "__main__":
    unittest.main()
