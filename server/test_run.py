import base64
import threading
import unittest
import urllib.error
from urllib.request import urlopen
from unittest.mock import patch

import run


class CatalogPublishingTests(unittest.TestCase):
    def test_publish_catalog_updates_github_contents(self):
        run.GITHUB_TOKEN = "test-token"
        payload = '{"cats":[],"items":[]}\n'
        responses = [
            {"sha": "old-blob"},
            {"commit": {"sha": "new-commit"}},
        ]

        with patch.object(run, "github_request", side_effect=responses) as request:
            commit = run.publish_catalog(payload)

        self.assertEqual(commit, "new-commit")
        self.assertEqual(request.call_args_list[0].args[0], "https://api.github.com/repos/wddswemark/wdsweshopp/contents/catalog.json?ref=main")
        update = request.call_args_list[1].args[1]
        self.assertEqual(update["sha"], "old-blob")
        self.assertEqual(base64.b64decode(update["content"]).decode(), payload)

    def test_publish_catalog_requires_server_side_token(self):
        run.GITHUB_TOKEN = ""
        with self.assertRaisesRegex(RuntimeError, "GITHUB_TOKEN"):
            run.publish_catalog("{}")

    def test_api_does_not_serve_repository_files(self):
        server = run.ThreadingHTTPServer(("127.0.0.1", 0), run.StoreHandler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/server/.env"
            with self.assertRaises(urllib.error.HTTPError) as error:
                urlopen(url)
            self.assertEqual(error.exception.code, 404)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
