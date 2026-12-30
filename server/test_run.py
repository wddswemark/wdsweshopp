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

    def test_admin_bot_commands_add_and_delete_catalog_items(self):
        bot = run.TelegramBot("unused", threading.Event())
        messages = []
        bot.send = lambda chat_id, text: messages.append((chat_id, text))
        catalog = {
            "cats": [{"id": 2, "t": "Худи"}],
            "items": [{"id": 4, "t": "Старый товар", "p": 1000}],
        }
        update = lambda text: {
            "message": {
                "chat": {"id": 123},
                "from": {"id": run.ADMIN_TG_ID},
                "text": text,
            }
        }

        with patch.object(run, "load_catalog_from_github", return_value=catalog), patch.object(
            run, "save_catalog_to_github", return_value="abcdef123456"
        ) as save:
            bot.handle(update("/add Новый товар | 2500 | M | 2 | Описание"))
            self.assertEqual([item["id"] for item in catalog["items"]], [5, 4])
            bot.handle(update("/delete 5"))

        self.assertEqual([item["id"] for item in catalog["items"]], [4])
        self.assertEqual(save.call_count, 2)
        self.assertIn("добавлено", messages[0][1].lower())
        self.assertIn("удалена", messages[1][1].lower())


if __name__ == "__main__":
    unittest.main()
