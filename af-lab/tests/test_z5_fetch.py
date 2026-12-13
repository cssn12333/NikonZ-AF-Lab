"""Offline CLI and in-memory HTTPS tests. Never contact the archive."""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

from aflab import z5_fetch as fetch


class Response(BytesIO):
    def __init__(self, body, status=200, **headers):
        super().__init__(body)
        self.status = status
        self.headers = headers

    def getheader(self, key):
        return self.headers.get(key)


class FetchTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.out = Path(scratch.name) / "samples"
        self.cases = fetch.load_cases()
        self.bodies = [str(c["id"]).encode() for c in self.cases]
        for case, body in zip(self.cases, self.bodies):
            case["archive_nef_sha256"] = sha256(body).hexdigest()
        self.case, self.body = self.cases[0], self.bodies[0]
        self.target = self.out / f"{self.case['id']}.NEF"
        client_patch = patch.object(fetch, "HTTPSConnection")
        self.connect = client_patch.start()
        self.addCleanup(client_patch.stop)
        self.client = self.connect.return_value

    def cli(self, *args):
        self.log = StringIO()
        with patch.object(fetch, "load_cases", return_value=self.cases), \
                redirect_stdout(self.log), redirect_stderr(self.log):
            return fetch.main(["--out", str(self.out), *args])

    def test_offline_default_missing_does_not_create(self):
        self.assertEqual(self.cli(), 1)
        self.assertFalse(self.out.exists())
        self.assertIn("0/11", self.log.getvalue())
        self.connect.assert_not_called()

    def test_fetch_missing_in_order_then_verify_locally(self):
        self.out.mkdir()
        self.target.write_bytes(self.body)
        self.client.getresponse.side_effect = [
            Response(b, **{"Content-Length": str(len(b))}) for b in self.bodies[1:]
        ]
        self.assertEqual(self.cli("--fetch"), 0)
        self.assertEqual(self.connect.call_args_list, [call("raw.pixls.us", timeout=30)] * 10)
        self.assertEqual([c.args for c in self.client.request.call_args_list],
                         [("GET", c["url"].removeprefix("https://raw.pixls.us"))
                          for c in self.cases[1:]])
        self.assertEqual([p.read_bytes() for p in sorted(self.out.iterdir())], self.bodies)
        self.assertIn("11/11", self.log.getvalue())
        self.assertIn("44 字节", self.log.getvalue())
        self.connect.reset_mock()
        self.assertEqual(self.cli(), 0)
        self.assertEqual(self.cli("--fetch"), 0)
        self.connect.assert_not_called()

    def test_preserve_existing_corrupt_file(self):
        self.out.mkdir()
        self.target.write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            fetch.check_one(self.target, self.case, fetch=True)
        self.assertEqual(self.target.read_bytes(), b"keep")
        self.connect.assert_not_called()

    def test_abort_before_io_on_unexpected_last_url(self):
        url = self.cases[-1]["url"]
        for bad in (url.replace("https:", "http:"), url.replace(".us/", ".us.evil/"),
                    url.replace(".us/", ".us@evil/"), url.replace(".us/", ".us:444/"),
                    url.replace("7746", "7735"), url + "?query", url + "/../"):
            with self.subTest(url=bad):
                self.cases[-1]["url"] = bad
                with self.assertRaises(SystemExit) as e:
                    self.cli("--fetch")
                self.assertEqual(e.exception.code, 2)
        self.connect.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_no_redirect_or_partial_file(self):
        self.client.getresponse.return_value = Response(
            self.body, 302, Location="https://other.example/sample")
        with self.assertRaisesRegex(ValueError, "302"):
            fetch.check_one(self.target, self.case, fetch=True)
        self.client.request.assert_called_once()
        self.assertFalse(list(self.out.iterdir()))

    def test_reject_bad_body_or_size(self):
        for reply in (Response(b"bad"), Response(self.body + b"+"),
                      Response(self.body, **{"Content-Length": "5"}),
                      Response(self.body, **{"Content-Length": "3"})):
            with self.subTest(headers=reply.headers), patch.object(fetch, "MAX_BYTES", 4):
                self.client.getresponse.return_value = reply
                with self.assertRaises(ValueError):
                    fetch.check_one(self.target, self.case, fetch=True)
                self.assertFalse(list(self.out.iterdir()))

    def test_timeout_cleanup(self):
        self.client.getresponse.return_value = Response(self.body)
        with patch.object(fetch, "monotonic", side_effect=[0, 181]), self.assertRaises(TimeoutError):
            fetch.check_one(self.target, self.case, fetch=True)
        self.assertFalse(list(self.out.iterdir()))
        self.client.close.assert_called_once()

    def test_no_clobber_even_if_target_appears_during_request(self):
        def other_writer():
            self.target.write_bytes(b"other")
            return Response(self.body)
        self.client.getresponse.side_effect = other_writer
        with self.assertRaises(FileExistsError):
            fetch.check_one(self.target, self.case, fetch=True)
        self.assertEqual(list(self.out.iterdir()), [self.target])
        self.assertEqual(self.target.read_bytes(), b"other")


if __name__ == "__main__":
    unittest.main()
