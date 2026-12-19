import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from nocall import NoCall, NoCallError

OK = (200, {}, {"data": {"tool": "who-calls", "result": {"found": True}}, "meta": {"unitsCharged": 1}})


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.seen, self.answers = [], []
        test = self

        class Handler(BaseHTTPRequestHandler):
            def handle_any(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                test.seen.append((self.command, self.path, dict(self.headers), body))
                status, headers, answer = test.answers.pop(0)
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(json.dumps(answer).encode())

            do_GET = do_POST = handle_any

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.client = NoCall("test-key", base_url=f"http://127.0.0.1:{self.server.server_port}")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_lookup(self):
        self.answers = [OK]
        answer = self.client.who_calls("+12025550123", "US")
        self.assertEqual((answer.result, answer.meta["unitsCharged"]), ({"found": True}, 1))
        method, path, headers, body = self.seen[0]
        self.assertEqual((method, path, headers["Authorization"]), ("POST", "/v2/who-calls", "Bearer test-key"))
        self.assertEqual(json.loads(body), {"phone": "+12025550123", "country": "US"})

    def test_retry_keeps_idempotency_key(self):
        self.answers = [(503, {"Retry-After": "0"}, {"error": {"code": "tool_warming"}}), OK]
        self.client.who_calls("+12025550123")
        keys = [{k.lower(): v for k, v in headers.items()}["idempotency-key"] for _, _, headers, _ in self.seen]
        self.assertEqual(len(keys), 2)
        self.assertEqual(keys[0], keys[1])

    def test_no_retry(self):
        self.answers = [(422, {}, {"error": {"code": "invalid_phone", "message": "Bad phone", "requestId": "r2"}})]
        with self.assertRaises(NoCallError) as caught:
            self.client.who_calls("x")
        self.assertEqual((caught.exception.status, caught.exception.code, caught.exception.request_id), (422, "invalid_phone", "r2"))
        self.answers = [(429, {"Retry-After": "90000"}, {"error": {"code": "quota_exceeded"}})]
        with self.assertRaises(NoCallError) as caught:
            self.client.who_calls("x")
        self.assertEqual(caught.exception.retry_after, 90000)
        self.assertEqual(len(self.seen), 2)

    def test_redirect_is_not_followed(self):
        self.answers = [(302, {"Location": "/elsewhere"}, {})]
        with self.assertRaises(NoCallError):
            self.client.account()
        self.assertEqual(len(self.seen), 1)

    def test_bulk_account_and_tool_names(self):
        self.answers = [(200, {}, {"data": {"items": []}, "meta": {}}), (200, {}, {"data": {"key": {}}, "meta": {}})]
        self.assertEqual(self.client.bulk("phone-risk", [{"phone": "+12025550123"}]).result, {"items": []})
        self.assertEqual(self.client.account().result, {"key": {}})
        self.assertEqual([f"{m} {p}" for m, p, _, _ in self.seen], ["POST /v1/data/bulk-lookups", "GET /v1/data/account"])
        with self.assertRaises(ValueError):
            self.client.call("../v1/data/account")


if __name__ == "__main__":
    unittest.main()
