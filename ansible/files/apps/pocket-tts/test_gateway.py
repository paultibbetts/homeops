"""Offline gateway and preset-selection regression checks; no model required."""
import importlib.util
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

os.environ["TTS_API_KEY"] = "x" * 40
os.environ["TTS_INGRESS_IP"] = "127.0.0.1"
spec = importlib.util.spec_from_file_location("gateway", Path(__file__).with_name("gateway.py"))
gateway = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway)


class GatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = gateway.ThreadingHTTPServer(("127.0.0.1", 0), gateway.Gateway)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, path, token=None, data=None, method=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        request = urllib.request.Request(self.url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=2) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_auth_and_discovery(self):
        self.assertEqual(self.request("/v1/models")[0], 401)
        status, body = self.request("/v1/models", "x" * 40)
        self.assertEqual((status, json.loads(body)["data"][0]["id"]), (200, "polyglot-1"))
        self.assertEqual(self.request("/api/ui/config", "x" * 40)[0], 404)
        self.assertEqual(self.request("/v1/audio/voices", "x" * 40, b"{}", "POST")[0], 404)
        with patch.object(gateway, "INGRESS", "192.0.2.1"):
            self.assertEqual(self.request("/v1/models", "x" * 40)[0], 403)

    def test_concurrency_and_format(self):
        data = b'{"input":"hello", "response_format":"aac"}'
        self.assertEqual(self.request("/v1/audio/speech", "x" * 40, data)[0], 400)
        gateway.SYNTHESIS.acquire()
        try:
            data = b'{"input":"hello", "response_format":"wav"}'
            self.assertEqual(self.request("/v1/audio/speech", "x" * 40, data)[0], 429)
        finally:
            gateway.SYNTHESIS.release()


if __name__ == "__main__":
    unittest.main()
