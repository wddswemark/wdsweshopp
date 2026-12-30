#!/usr/bin/env python3
"""ЗАПУСК ЗАБВЕНИЯ.

Статическая витрина и небольшой Telegram-поллинг запускаются одной командой.
Секреты берутся только из переменных окружения:

    $env:BOT_TOKEN = '...'
    $env:WEB_APP_URL = 'https://your-domain.example/'
    py run.py

Для локального просмотра достаточно `py run.py --no-bot`.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import mimetypes
import os
import socket
import sys
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    """Загружает простые KEY=VALUE без внешней зависимости dotenv."""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not key or not key.replace("_", "").isalnum():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\\\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


# Токен читается только из реального .env или переменных окружения.
load_env_file(ROOT / "server" / ".env")

ADMIN_TG_ID = int(os.getenv("ADMIN_TG_ID", "1018272961"))
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEB_APP_URL = os.getenv("WEB_APP_URL", "https://wddswemark.github.io/wdsweshopp/").strip()
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/zabveni3").strip()
REVIEWS_URL = os.getenv("REVIEWS_URL", "https://t.me/fbzabvenie").strip()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_OWNER = os.getenv("GITHUB_OWNER", "wddswemark").strip()
GITHUB_REPO = os.getenv("GITHUB_REPO", "wdsweshopp").strip()
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main").strip()
CATALOG_LOCK = threading.Lock()
if WEB_APP_URL.rstrip("/") == "https://your-domain.example":
    WEB_APP_URL = ""
if not WEB_APP_URL:
    WEB_APP_URL = "https://wddswemark.github.io/wdsweshopp/"
if CHANNEL_URL.rstrip("/") == "https://t.me/your_channel":
    CHANNEL_URL = "https://t.me/zabveni3"
if REVIEWS_URL.rstrip("/") == "https://t.me/your_reviews":
    REVIEWS_URL = "https://t.me/fbzabvenie"


def send_json(handler: BaseHTTPRequestHandler, value: Any, status: int = 200) -> None:
    payload = json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(payload)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(payload)


def validate_catalog(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or isinstance(value, list):
        raise ValueError("Каталог должен быть JSON-объектом")
    if not isinstance(value.get("items"), list):
        raise ValueError("В каталоге нужен массив items")
    if len(value["items"]) > 2000:
        raise ValueError("В каталоге слишком много позиций")
    if "cats" in value and not isinstance(value["cats"], list):
        raise ValueError("cats должен быть массивом")
    return value


def github_request(url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if not GITHUB_TOKEN:
        raise RuntimeError("На VPS не задан GITHUB_TOKEN")
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = Request(
        url,
        data=data,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "zabvenie-mini-app",
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
        method="PUT" if data is not None else "GET",
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in {401, 403}:
            raise RuntimeError("GitHub отклонил токен или у него нет Contents: write") from None
        if error.code == 404:
            raise RuntimeError("Не найден репозиторий или файл catalog.json") from None
        if error.code in {409, 422}:
            raise RuntimeError("Каталог изменился одновременно; обновите страницу и повторите") from None
        raise RuntimeError(f"GitHub API вернул HTTP {error.code}") from None


def publish_catalog(payload: str) -> str:
    if not GITHUB_TOKEN:
        raise RuntimeError("На VPS не настроен GITHUB_TOKEN; каталог не опубликован")
    endpoint = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/catalog.json"
    with CATALOG_LOCK:
        current = github_request(f"{endpoint}?ref={GITHUB_BRANCH}")
        result = github_request(
            endpoint,
            {
                "message": "Update catalog from Telegram Mini App",
                "content": base64.b64encode(payload.encode("utf-8")).decode("ascii"),
                "sha": current["sha"],
                "branch": GITHUB_BRANCH,
            },
        )
        return result["commit"]["sha"]


def load_catalog_from_github() -> dict[str, Any]:
    endpoint = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/catalog.json?ref={GITHUB_BRANCH}"
    file_data = github_request(endpoint)
    if file_data.get("encoding") != "base64":
        raise RuntimeError("GitHub вернул каталог в неподдерживаемом формате")
    try:
        catalog = json.loads(base64.b64decode(file_data["content"]).decode("utf-8"))
    except (KeyError, ValueError, UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("Не удалось прочитать catalog.json из GitHub") from None
    return validate_catalog(catalog)


def save_catalog_to_github(catalog: dict[str, Any]) -> str:
    payload = json.dumps(validate_catalog(catalog), ensure_ascii=False, indent=2) + "\n"
    return publish_catalog(payload)


def telegram_user_from_init_data(init_data: str) -> tuple[int | None, str]:
    """Проверяет подпись Telegram WebApp initData и возвращает user id."""
    if not BOT_TOKEN:
        return None, "BOT_TOKEN не задан"
    try:
        values = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = values.pop("hash", "")
        if not received_hash:
            return None, "Нет hash"
        check_string = "\n".join(f"{key}={values[key]}" for key in sorted(values))
        secret_key = hmac.new(BOT_TOKEN.encode("utf-8"), b"WebAppData", hashlib.sha256).digest()
        expected_hash = hmac.new(secret_key, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(received_hash, expected_hash):
            return None, "Неверная подпись Telegram"
        auth_date = int(values.get("auth_date", "0"))
        if auth_date and abs(time.time() - auth_date) > 86400:
            return None, "Срок initData истёк"
        user = json.loads(values.get("user", "{}"))
        user_id = int(user.get("id", 0))
        return (user_id or None), "ok"
    except (ValueError, TypeError, json.JSONDecodeError):
        return None, "Некорректный initData"


def is_admin_request(handler: BaseHTTPRequestHandler) -> tuple[bool, str]:
    init_data = handler.headers.get("X-Telegram-Init-Data", "")
    user_id, reason = telegram_user_from_init_data(init_data)
    if user_id != ADMIN_TG_ID:
        return False, reason if reason != "ok" else "Только администратор может менять каталог"
    return True, "ok"


class StoreHandler(BaseHTTPRequestHandler):
    server_version = "ZabveniePython/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), format % args))

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Access-Control-Allow-Origin", os.getenv("ALLOWED_ORIGIN", "https://wddswemark.github.io"))
        self.send_header("Access-Control-Allow-Headers", "content-type, x-telegram-init-data")
        self.send_header("Access-Control-Allow-Methods", "GET, PUT, OPTIONS")
        self.send_header("Vary", "Origin")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            send_json(self, {"ok": True, "service": "zabvenie-python"})
            return
        send_json(self, {"error": "Not found"}, 404)

    def do_PUT(self) -> None:
        if urlparse(self.path).path != "/api/catalog":
            send_json(self, {"error": "Not found"}, 404)
            return
        allowed, reason = is_admin_request(self)
        if not allowed:
            send_json(self, {"error": "Unauthorized", "reason": reason}, 401)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 5 * 1024 * 1024:
                raise ValueError("Каталог больше 5 MB")
            catalog = validate_catalog(json.loads(self.rfile.read(length).decode("utf-8")))
            payload = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
            commit = publish_catalog(payload)
            send_json(self, {"ok": True, "items": len(catalog["items"]), "commit": commit})
        except RuntimeError as error:
            send_json(self, {"error": str(error)}, 502)
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
            send_json(self, {"error": str(error)}, 400)
        except OSError as error:
            send_json(self, {"error": str(error)}, 500)


class TelegramPollingConflict(RuntimeError):
    pass


class TelegramBot:
    def __init__(self, token: str, stop_event: threading.Event) -> None:
        self.token = token
        self.stop_event = stop_event
        self.offset = 0
        self.menu_messages: dict[int, int] = {}
        self.admin_states: dict[int, dict[str, Any]] = {}
        self.admin_panels: dict[int, tuple[int, int]] = {}
        self.api_root = f"https://api.telegram.org/bot{token}/"

    def call(self, method: str, payload: dict[str, Any], photo_path: Path | None = None) -> dict[str, Any]:
        if photo_path is None:
            data = json.dumps(payload).encode("utf-8")
            headers = {"Content-Type": "application/json"}
        else:
            boundary = f"----Zabvenie{os.urandom(16).hex()}"
            content_type = mimetypes.guess_type(photo_path.name)[0] or "application/octet-stream"
            parts = []
            for name, value in payload.items():
                if isinstance(value, (dict, list)):
                    value = json.dumps(value, ensure_ascii=False)
                field = (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                    f"{value}\r\n"
                )
                parts.append(field.encode("utf-8"))
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="photo"; filename="{photo_path.name}"\r\n'
                f"Content-Type: {content_type}\r\n\r\n".encode("utf-8")
                + photo_path.read_bytes()
                + f"\r\n--{boundary}--\r\n".encode("ascii")
            )
            data = b"".join(parts)
            headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        request = Request(self.api_root + method, data=data, headers=headers)
        try:
            with urlopen(request, timeout=40) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if method == "getUpdates" and error.code == 409:
                raise TelegramPollingConflict(
                    "Telegram polling остановлен: другой процесс уже получает getUpdates "
                    "или для бота включён webhook. Оставьте один экземпляр run.py и проверьте webhook."
                ) from None
            raise

    def reply_markup(self) -> dict[str, Any]:
        rows: list[list[dict[str, Any]]] = []
        if WEB_APP_URL:
            rows.append([{"text": "🛍 Открыть каталог", "web_app": {"url": WEB_APP_URL}}])
        rows.append([{"text": "Канал", "url": CHANNEL_URL}, {"text": "Отзывы", "url": REVIEWS_URL}])
        rows.append([{"text": "Часто задаваемые вопросы", "callback_data": "faq"}])
        return {"inline_keyboard": rows}

    def menu_markup(self) -> dict[str, Any]:
        return self.reply_markup()

    def send_menu(self, chat_id: int) -> None:
        previous_id = self.menu_messages.get(chat_id)
        if previous_id:
            self.call("deleteMessage", {"chat_id": chat_id, "message_id": previous_id})
        caption = "ЗАБВЕНИЕ\n\nВыберите действие:"
        payload = {"chat_id": chat_id, "caption": caption, "reply_markup": self.menu_markup()}
        banner = ROOT / "hi.png"
        if banner.is_file():
            result = self.call("sendPhoto", payload, photo_path=banner)
        else:
            result = self.call("sendMessage", {"chat_id": chat_id, "text": caption, "reply_markup": self.menu_markup()})
        if result.get("ok"):
            self.menu_messages[chat_id] = int(result["result"]["message_id"])

    def edit_menu_message(self, message: dict[str, Any], text: str, is_faq: bool) -> None:
        keyboard = [[{"text": "← Назад", "callback_data": "menu"}]] if is_faq else self.menu_markup()["inline_keyboard"]
        payload = {
            "chat_id": message["chat"]["id"],
            "message_id": message["message_id"],
            "reply_markup": {"inline_keyboard": keyboard},
        }
        if message.get("photo"):
            payload["caption"] = text
            method = "editMessageCaption"
        else:
            payload["text"] = text
            method = "editMessageText"
        self.call(method, payload)

    def send(self, chat_id: int, text: str, reply_markup: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        self.call("sendMessage", payload)

    def edit_panel(self, message: dict[str, Any], text: str, rows: list[list[dict[str, Any]]]) -> None:
        self.call("editMessageText", {
            "chat_id": message["chat"]["id"],
            "message_id": message["message_id"],
            "text": text,
            "reply_markup": {"inline_keyboard": rows},
        })
        chat_id = int(message["chat"]["id"])
        message_id = int(message["message_id"])
        for user_id, (panel_chat_id, _) in list(self.admin_panels.items()):
            if panel_chat_id == chat_id:
                self.admin_panels[user_id] = (chat_id, message_id)

    def admin_prompt(self, chat_id: int, user_id: int, text: str, rows: list[list[dict[str, Any]]] | None = None) -> None:
        panel = self.admin_panels.get(user_id)
        if panel and panel[0] == chat_id:
            self.call("editMessageText", {
                "chat_id": chat_id,
                "message_id": panel[1],
                "text": text,
                "reply_markup": {"inline_keyboard": rows or [[self.button("Отмена", "adm:cancel")]]},
            })
        else:
            result = self.call("sendMessage", {
                "chat_id": chat_id,
                "text": text,
                "reply_markup": {"inline_keyboard": rows or [[self.button("Отмена", "adm:cancel")]]},
            })
            if result.get("ok"):
                self.admin_panels[user_id] = (chat_id, int(result["result"]["message_id"]))

    def delete_admin_input(self, chat_id: int, message_id: int) -> None:
        try:
            result = self.call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})
            if not result.get("ok"):
                print("Не удалось удалить сообщение администратора из чата.")
        except (OSError, urllib.error.HTTPError):
            print("Не удалось очистить сообщение администратора; админка продолжает работу.")

    @staticmethod
    def button(text: str, data: str) -> dict[str, str]:
        return {"text": text, "callback_data": data}

    def admin_home(self, message: dict[str, Any], user_id: int | None = None) -> None:
        owner_id = user_id if user_id is not None else int(message["chat"]["id"])
        self.admin_states.pop(owner_id, None)
        self.admin_panels[owner_id] = (int(message["chat"]["id"]), int(message["message_id"]))
        first_row: list[dict[str, Any]] = [self.button("➕ Добавить вещь", "adm:add")]
        if WEB_APP_URL:
            first_row.append({"text": "🛍 Открыть каталог", "web_app": {"url": WEB_APP_URL}})
        self.edit_panel(message, "🛠 Админ-панель\n\nЧто нужно сделать?", [
            first_row,
            [self.button("✏️ Редактировать / удалить товар", "adm:list:0")],
            [self.button("🗂 Категории", "adm:cats")],
            [self.button("🏷 Общая скидка", "adm:global")],
            [self.button("🧹 Удалить все товары", "adm:deleteall")],
        ])

    def admin_items(self, message: dict[str, Any], page: int = 0) -> None:
        try:
            catalog = load_catalog_from_github()
        except (RuntimeError, OSError) as error:
            self.edit_panel(message, f"Не удалось загрузить каталог: {error}", [[self.button("← Админка", "adm:home")]])
            return
        items = catalog["items"]
        page_size = 8
        page = max(0, min(page, (len(items) - 1) // page_size if items else 0))
        start = page * page_size
        rows = [
            [self.button(f"{item.get('t', 'Без названия')[:28]} · ID {item.get('id')}", f"adm:item:{item.get('id')}")]
            for item in items[start:start + page_size]
        ]
        nav = []
        if start:
            nav.append(self.button("←", f"adm:list:{page - 1}"))
        if start + page_size < len(items):
            nav.append(self.button("→", f"adm:list:{page + 1}"))
        if nav:
            rows.append(nav)
        rows.append([self.button("← Админка", "adm:home")])
        self.edit_panel(message, f"Товары · {len(items)} шт.\nВыберите товар для редактирования или удаления:", rows)

    def admin_item(self, message: dict[str, Any], item_id: int) -> None:
        try:
            catalog = load_catalog_from_github()
            item = next((entry for entry in catalog["items"] if int(entry.get("id", -1)) == item_id), None)
            if item is None:
                self.edit_panel(message, "Товар не найден.", [[self.button("← К товарам", "adm:list:0")]])
                return
        except (RuntimeError, OSError, TypeError, ValueError) as error:
            self.edit_panel(message, f"Не удалось загрузить товар: {error}", [[self.button("← Админка", "adm:home")]])
            return
        sale = int(item.get("ik", item.get("k", 0)) or 0)
        base = item.get("bp") or item.get("o") or item.get("p")
        text = (
            f"Товар ID {item_id}\n\n{item.get('t', 'Без названия')}\n"
            f"Цена: {base if base is not None else 'не указана'} ₽\n"
            f"Размер: {item.get('s') or '—'}\n"
            f"Скидка товара: {sale}%\n"
            f"Категория: {item.get('c', 0)}"
        )
        self.edit_panel(message, text, [
            [self.button("Имя", f"adm:field:{item_id}:t"), self.button("Цена", f"adm:field:{item_id}:p")],
            [self.button("Размер", f"adm:field:{item_id}:s"), self.button("Категория", f"adm:category:{item_id}")],
            [self.button("Описание", f"adm:field:{item_id}:d"), self.button("Фото", f"adm:field:{item_id}:photo")],
            [self.button("Замеры", f"adm:field:{item_id}:measurements")],
            [self.button("Скидка товара", f"adm:sale:{item_id}")],
            [self.button("🗑 Удалить", f"adm:delete:{item_id}"), self.button("← К товарам", "adm:list:0")],
        ])

    def save_admin_catalog(self, chat_id: int, catalog: dict[str, Any], success: str, state_id: int | None = None) -> None:
        try:
            commit = save_catalog_to_github(catalog)
            owner_id = state_id if state_id is not None else chat_id
            self.admin_states.pop(owner_id, None)
            self.admin_prompt(chat_id, owner_id, f"✅ {success}\nКаталог сохранён, коммит {commit[:7]}.", [
                [self.button("← Админка", "adm:home")],
            ])
        except (RuntimeError, OSError, ValueError) as error:
            owner_id = state_id if state_id is not None else chat_id
            self.admin_prompt(chat_id, owner_id, f"Не удалось сохранить каталог: {error}")

    def sync_product_price(self, item: dict[str, Any], catalog: dict[str, Any]) -> None:
        raw_base = item.get("bp")
        if raw_base is None:
            old_price = item.get("p")
            old_original = item.get("o")
            raw_base = old_original if old_original and old_price is not None and old_original > old_price else old_price
        if raw_base in (None, ""):
            item.update({"bp": None, "p": None, "o": 0, "k": 0})
            return
        base = int(raw_base)
        global_sale = catalog.get("set", {}).get("discount", {})
        is_global = bool(global_sale.get("enabled"))
        global_percent = int(global_sale.get("percent", 0)) if is_global and global_sale.get("type") != "amount" else 0
        global_amount = int(global_sale.get("amount", 0)) if is_global and global_sale.get("type") == "amount" else 0
        individual = int(item.get("ik", 0) or 0)
        percent = global_percent or (individual if not global_amount else 0)
        item["bp"] = base
        item["p"] = base - global_amount if global_amount and base > global_amount else (round(base * (1 - percent / 100)) if not global_amount else base)
        item["o"] = base if percent or (global_amount and base > global_amount) else 0
        item["k"] = percent
        if global_amount and base > global_amount:
            item["saleAmount"] = global_amount
        else:
            item.pop("saleAmount", None)

    def set_global_discount(self, catalog: dict[str, Any], percent: int) -> None:
        previous = catalog.get("set", {}).get("discount", {})
        was_enabled = bool(previous.get("enabled"))
        if percent and (not was_enabled or previous.get("type") == "amount"):
            for item in catalog["items"]:
                if "ik" not in item:
                    old_price, old_original = item.get("p"), item.get("o")
                    item["ik"] = int(item.get("k", 0) or 0) if old_price is not None and old_original and old_original > old_price else 0
        catalog.setdefault("set", {})["discount"] = {"enabled": percent > 0, "type": "percent", "percent": percent}
        for item in catalog["items"]:
            self.sync_product_price(item, catalog)

    def set_global_amount_discount(self, catalog: dict[str, Any], amount: int) -> None:
        was_enabled = bool(catalog.get("set", {}).get("discount", {}).get("enabled"))
        if amount and not was_enabled:
            for item in catalog["items"]:
                if "ik" not in item:
                    old_price, old_original = item.get("p"), item.get("o")
                    item["ik"] = int(item.get("k", 0) or 0) if old_price is not None and old_original and old_original > old_price else 0
        catalog.setdefault("set", {})["discount"] = {
            "enabled": amount > 0,
            "type": "amount",
            "amount": amount,
        }
        for item in catalog["items"]:
            self.sync_product_price(item, catalog)

    @staticmethod
    def measurement_fields(catalog: dict[str, Any], category_id: int) -> list[tuple[str, str]]:
        category = next((entry for entry in catalog.get("cats", []) if int(entry.get("id", -1)) == category_id), {})
        name = str(category.get("t", "")).casefold()
        if any(word in name for word in ("обув", "кроссов", "ботин", "кед")):
            return [("insole", "Длина стельки")]
        if any(word in name for word in ("куртк", "худи", "кофт", "футбол", "лонгслив", "свит", "верх")):
            return [("length", "Длина"), ("width", "Ширина"), ("sleeve", "Рукав")]
        return []

    def store_telegram_photo(self, file_id: str, item_id: int) -> str:
        file_info = self.call("getFile", {"file_id": file_id}).get("result", {})
        file_path = str(file_info.get("file_path", ""))
        suffix = Path(file_path).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            suffix = ".jpg"
        request = Request(f"https://api.telegram.org/file/bot{self.token}/{file_path}")
        with urlopen(request, timeout=30) as response:
            image = response.read(10 * 1024 * 1024 + 1)
        if len(image) > 10 * 1024 * 1024:
            raise RuntimeError("Фото больше 10 MB")
        filename = f"{item_id}-{int(time.time())}-{os.urandom(4).hex()}{suffix}"
        path = f"p/{filename}"
        endpoint = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{quote(path)}"
        github_request(endpoint, {
            "message": f"Add product photo {item_id}",
            "content": base64.b64encode(image).decode("ascii"),
            "branch": GITHUB_BRANCH,
        })
        return f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/{quote(GITHUB_BRANCH)}/{quote(path)}"

    def handle_admin_photo(self, message: dict[str, Any], chat_id: int, user_id: int) -> bool:
        state = self.admin_states.get(user_id)
        if not state or state.get("stage") != "add_photo":
            return False
        photos = message.get("photo") or []
        if not photos:
            return False
        try:
            file_id = str(photos[-1]["file_id"])
            if state.get("mode") == "add":
                catalog = load_catalog_from_github()
                item_id = max((int(item.get("id", 0)) for item in catalog["items"]), default=0) + 1
            else:
                item_id = int(state["item_id"])
            photo_url = self.store_telegram_photo(file_id, item_id)
            if state.get("mode") == "add":
                state.setdefault("values", {}).setdefault("photoUrls", []).append(photo_url)
                self.admin_prompt(chat_id, user_id, "Фото загружено в GitHub. Пришлите ещё или завершите добавление:", [
                    [self.button("Готово", "adm:photosdone"), self.button("Добавить ещё", "adm:photosmore")],
                ])
            else:
                catalog = load_catalog_from_github()
                item = next((entry for entry in catalog["items"] if int(entry.get("id", -1)) == item_id), None)
                if item is None:
                    raise RuntimeError("Товар не найден")
                item.setdefault("ph", []).append({"u": photo_url})
                commit = save_catalog_to_github(catalog)
                self.admin_prompt(chat_id, user_id, f"Фото товара ID {item_id} добавлено ({commit[:7]}). Можно прислать ещё или завершить:", [
                    [self.button("Готово", "adm:photosdone"), self.button("Добавить ещё", "adm:photosmore")],
                ])
            return True
        except (RuntimeError, OSError, ValueError, TypeError, KeyError) as error:
            self.admin_prompt(chat_id, user_id, f"Не удалось сохранить фото: {error}")
            return True

    def finish_new_product(self, chat_id: int, user_id: int) -> None:
        state = self.admin_states.get(user_id, {})
        values = state.get("values", {})
        try:
            catalog = load_catalog_from_github()
            item_id = max((int(item.get("id", 0)) for item in catalog["items"]), default=0) + 1
            product = {
                "id": item_id, "t": values["t"], "d": values.get("d", ""),
                "s": values.get("s", ""), "p": values["p"], "c": values.get("c", 0),
                "at": int(time.time()), "ph": [{"u": url} for url in values.get("photoUrls", [])],
                "measurements": values.get("measurements", {}),
                "ik": values.get("ik", 0),
            }
            if values.get("photoData"):
                product["photoData"] = values["photoData"]
            catalog["items"].insert(0, product)
            self.sync_product_price(product, catalog)
            self.save_admin_catalog(chat_id, catalog, f"Добавлен товар «{product['t']}» (ID {item_id}).", user_id)
        except (RuntimeError, OSError, ValueError, TypeError, KeyError) as error:
            self.admin_states.pop(user_id, None)
            self.admin_prompt(chat_id, user_id, f"Не удалось добавить товар: {error}")

    def handle_admin_text(self, chat_id: int, user_id: int, text: str) -> bool:
        state = self.admin_states.get(user_id)
        if not state:
            return False
        if text.lower() in {"/cancel", "отмена"}:
            self.admin_states.pop(user_id, None)
            self.admin_prompt(chat_id, user_id, "Действие отменено.", [[self.button("← Админка", "adm:home")]])
            return True
        stage = state["stage"]
        if stage == "global_discount":
            try:
                percent = int(text.replace("%", "").strip())
                if not 0 <= percent <= 99:
                    raise ValueError
                catalog = load_catalog_from_github()
                self.set_global_discount(catalog, percent)
                self.save_admin_catalog(chat_id, catalog, "Общая скидка обновлена.", user_id)
            except (ValueError, RuntimeError, OSError, TypeError) as error:
                self.admin_prompt(chat_id, user_id, f"Нужен процент от 0 до 99. Ошибка: {error}")
            return True
        if stage == "category_name":
            name = text.strip()
            if not name or len(name) > 40:
                self.admin_prompt(chat_id, user_id, "Название категории должно быть от 1 до 40 символов.")
                return True
            try:
                catalog = load_catalog_from_github()
                if state["mode"] == "category_new":
                    category_id = max((int(cat.get("id", 0)) for cat in catalog.get("cats", [])), default=0) + 1
                    catalog.setdefault("cats", []).append({"id": category_id, "t": name})
                    result = f"Категория «{name}» создана."
                else:
                    category_id = int(state["category_id"])
                    category = next(cat for cat in catalog.get("cats", []) if int(cat.get("id", -1)) == category_id)
                    category["t"] = name
                    result = f"Категория переименована в «{name}»."
                self.save_admin_catalog(chat_id, catalog, result, user_id)
            except (RuntimeError, OSError, ValueError, TypeError, StopIteration) as error:
                self.admin_states.pop(user_id, None)
                self.admin_prompt(chat_id, user_id, f"Не удалось сохранить категорию: {error}")
            return True
        if stage == "add_measurement":
            fields = state.get("measurement_fields", [])
            index = int(state.get("measurement_index", 0))
            if index >= len(fields):
                return self.advance_add(chat_id, user_id)
            key, label = fields[index]
            value = text.strip()
            if value and value != "-":
                state.setdefault("values", {}).setdefault("measurements", {})[key] = value
            state["measurement_index"] = index + 1
            if state["measurement_index"] < len(fields):
                _, next_label = fields[state["measurement_index"]]
                self.admin_prompt(chat_id, user_id, f"Замер: {next_label} в см. Напишите значение или «-», чтобы пропустить.", [[self.button("Пропустить", "adm:skip"), self.button("Отмена", "adm:cancel")]])
            else:
                state["stage"] = "add_ik"
                self.admin_prompt(chat_id, user_id, "Индивидуальная скидка в процентах (0 — без скидки):", [[self.button("Без скидки", "adm:skip"), self.button("Отмена", "adm:cancel")]])
            return True
        if stage.startswith("add_"):
            key = stage[4:]
            values = state.setdefault("values", {})
            try:
                if key == "p":
                    values[key] = int(text.replace("₽", "").replace(" ", ""))
                    if values[key] < 0:
                        raise ValueError
                elif key in {"half", "length", "rise", "width", "sleeve", "insole", "d", "s"}:
                    values[key] = "" if text == "-" else text
                elif key == "ik":
                    values[key] = int(text.replace("%", ""))
                    if not 0 <= values[key] <= 99:
                        raise ValueError
                elif key == "photo":
                    if text != "-":
                        self.admin_prompt(chat_id, user_id, "Отправьте само изображение как фото в Telegram — так оно сохранится в GitHub. Чтобы оставить без фото, нажмите «Пропустить».")
                        return True
                else:
                    values[key] = text
            except ValueError:
                self.admin_prompt(chat_id, user_id, "Проверьте значение. Для цены и скидки отправьте число; для пропуска необязательного поля — «-».")
                return True
            if state["mode"] == "edit":
                self.apply_item_edit(chat_id, user_id, state, key)
                return True
            return self.advance_add(chat_id, user_id, text)
        if stage == "field":
            return True
        return False

    def advance_add(self, chat_id: int, user_id: int, text: str = "") -> bool:
        state = self.admin_states.get(user_id)
        if not state:
            return True
        stage = state["stage"]
        if stage == "add_photo":
            self.finish_new_product(chat_id, user_id)
            return True
        next_stage = {
            "add_t": ("add_p", "Отправьте цену в рублях (0 — цена по запросу)."),
            "add_p": ("add_s", "Укажите размер, например M–L. Можно «-», если не указан."),
        }
        if stage == "add_s":
            state["stage"] = "add_category"
            try:
                cats = load_catalog_from_github().get("cats", [])
            except (RuntimeError, OSError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось загрузить категории: {error}")
                return True
            rows = [[self.button(cat.get("t", "Без названия")[:30], f"adm:newcat:{cat.get('id')}")] for cat in cats]
            rows.append([self.button("Без категории", "adm:newcat:0")])
            rows.append([self.button("Отмена", "adm:cancel")])
            self.admin_prompt(chat_id, user_id, "Выберите категорию:", rows)
            return True
        if stage == "add_d":
            fields = state.get("measurement_fields", [])
            state["measurement_index"] = 0
            if fields:
                state["stage"] = "add_measurement"
                self.admin_prompt(chat_id, user_id, f"Замер: {fields[0][1]} в см. Напишите значение или «-», чтобы пропустить.", [[self.button("Пропустить", "adm:skip"), self.button("Отмена", "adm:cancel")]])
            else:
                state["stage"] = "add_ik"
                self.admin_prompt(chat_id, user_id, "Индивидуальная скидка в процентах (0 — без скидки):", [[self.button("Без скидки", "adm:skip"), self.button("Отмена", "adm:cancel")]])
            return True
        if stage == "add_ik":
            state["stage"] = "add_photo"
            self.admin_prompt(chat_id, user_id, "Пришлите само изображение как фото в чат — оно загрузится в GitHub. Без фото нажмите «Пропустить».", [[self.button("Пропустить", "adm:skip"), self.button("Отмена", "adm:cancel")]])
            return True
        result = next_stage.get(stage)
        if result:
            state["stage"] = result[0]
            self.admin_prompt(chat_id, user_id, result[1])
        return True

    def apply_item_edit(self, chat_id: int, user_id: int, state: dict[str, Any], key: str) -> None:
        try:
            catalog = load_catalog_from_github()
            item = next((entry for entry in catalog["items"] if int(entry.get("id", -1)) == int(state["item_id"])), None)
            if item is None:
                raise RuntimeError("Товар не найден")
            values = state.get("values", {})
            if key == "p":
                item["bp"] = values["p"]
            elif key == "photo":
                if values.get("photoData"):
                    photos = item.setdefault("ph", [])
                    photo = {"u": values["photoData"]}
                    if photo not in photos:
                        photos.append(photo)
                else:
                    item["ph"] = []
                    item.pop("photoData", None)
                    item.pop("photo", None)
            elif key in {"half", "length", "rise", "width", "sleeve", "insole"}:
                measurements = item.setdefault("measurements", {})
                if values.get(key):
                    measurements[key] = values[key]
                else:
                    measurements.pop(key, None)
            elif key == "ik":
                item["ik"] = values["ik"]
            else:
                item[key] = values.get(key, "")
            self.sync_product_price(item, catalog)
            self.save_admin_catalog(chat_id, catalog, f"Товар ID {state['item_id']} обновлён.", user_id)
        except (RuntimeError, OSError, ValueError, TypeError, KeyError) as error:
            self.admin_states.pop(user_id, None)
            self.admin_prompt(chat_id, user_id, f"Не удалось обновить товар: {error}")

    def handle(self, update: dict[str, Any]) -> None:
        callback = update.get("callback_query")
        if callback:
            query_id = callback.get("id")
            self.call("answerCallbackQuery", {"callback_query_id": query_id})
            data = str(callback.get("data", ""))
            user_id = int((callback.get("from") or {}).get("id", 0))
            message = callback.get("message") or {}
            chat_id = int((message.get("chat") or {}).get("id", 0))
            if data.startswith("adm:"):
                if user_id != ADMIN_TG_ID:
                    return
                self.admin_panels[user_id] = (chat_id, int(message["message_id"]))
                self.handle_admin_callback(data, message, chat_id, user_id)
            elif data in {"faq", "menu"}:
                is_faq = callback["data"] == "faq"
                text = (
                    "Часто задаваемые вопросы\n\n"
                    "• Где находятся вещи? Я физически нахожусь в Воронеже, соответственно, самовывоз и отправка происходят из Воронежа. Под заказ не вожу, все вещи, которые есть в канале, — у меня на руках.\n\n"
                    "• Как происходит покупка и доставка? Я продаю вещи исключительно по предоплате. Доставка осуществляется через объявление на Авито (или напрямую по просьбе покупателя), отправляю всеми транспортными компаниями.\n\n"
                    "• Бронь: 20% от стоимости вещи, сроки оговариваются лично. Обычно для вещей дешевле 3000 ₽ срок до 3 дней, а для вещей дороже 3000 ₽ не более недели. Залог в размере 20% входит в стоимость вещи и не возвращается при невыкупе.\n\n"
                    "• Размеры и возврат: Размер всех вещей единый. Пишется через тире, потому что подходит на оба размера. Сверяйте замеры в карточке, возврата нет."
                    if is_faq
                    else "ЗАБВЕНИЕ\n\nВыберите действие:"
                )
                self.edit_menu_message(callback["message"], text, is_faq)
            return
        message = update.get("message") or {}
        text = str(message.get("text", "")).strip()
        chat_id = int(message["chat"]["id"])
        user_id = int((message.get("from") or {}).get("id", 0))
        if user_id == ADMIN_TG_ID and self.handle_admin_photo(message, chat_id, user_id):
            self.delete_admin_input(chat_id, int(message["message_id"]))
            return
        if user_id == ADMIN_TG_ID and text.split(maxsplit=1)[0].split("@", 1)[0].lower() == "/admin":
            self.admin_states.pop(user_id, None)
        if user_id == ADMIN_TG_ID and self.admin_states.get(user_id) and (text or message.get("photo")):
            self.delete_admin_input(chat_id, int(message["message_id"]))
            if text:
                self.handle_admin_text(chat_id, user_id, text)
            return
        if not text:
            return
        command = text.split(maxsplit=1)[0].split("@", 1)[0].lower()
        if command in {"/start", "/menu"}:
            self.send_menu(chat_id)
            return
        if command in {"/admin", "/add", "/delete", "/catalog", "/categories"} and user_id != ADMIN_TG_ID:
            self.send(chat_id, "Эта команда доступна только владельцу магазина.")
            return
        if command == "/admin":
            try:
                self.delete_admin_input(chat_id, int(message["message_id"]))
                previous = self.admin_panels.get(user_id)
                if previous and previous[0] == chat_id:
                    self.delete_admin_input(chat_id, previous[1])
                catalog = load_catalog_from_github()
                first_row: list[dict[str, Any]] = [self.button("➕ Добавить вещь", "adm:add")]
                if WEB_APP_URL:
                    first_row.append({"text": "🛍 Открыть каталог", "web_app": {"url": WEB_APP_URL}})
                result = self.call("sendMessage", {"chat_id": chat_id, "text": f"🛠 Админ-панель\nВ каталоге {len(catalog['items'])} товаров.", "reply_markup": {
                    "inline_keyboard": [
                        first_row,
                        [self.button("✏️ Редактировать / удалить товар", "adm:list:0")],
                        [self.button("🗂 Категории", "adm:cats")],
                        [self.button("🏷 Общая скидка", "adm:global")],
                        [self.button("🧹 Удалить все товары", "adm:deleteall")],
                    ]
                }})
                if result.get("ok"):
                    self.admin_panels[user_id] = (chat_id, int(result["result"]["message_id"]))
            except (RuntimeError, OSError) as error:
                self.send(chat_id, f"Не удалось открыть админку: {error}")
        elif command == "/catalog":
            self.send_catalog(chat_id)
        elif command == "/categories":
            self.send_categories(chat_id)
        elif command == "/add":
            self.add_product(chat_id, text.partition(" ")[2])
        elif command == "/delete":
            self.delete_product(chat_id, text.partition(" ")[2])
        else:
            self.send(chat_id, "Чтобы открыть меню, отправьте /menu.")

    def handle_admin_callback(self, data: str, message: dict[str, Any], chat_id: int, user_id: int) -> None:
        if data == "adm:home":
            self.admin_home(message, user_id)
        elif data == "adm:cancel":
            self.admin_states.pop(user_id, None)
            self.admin_home(message, user_id)
        elif data == "adm:add":
            self.admin_states[user_id] = {"mode": "add", "stage": "add_t", "values": {}}
            self.admin_prompt(chat_id, user_id, "➕ Добавление товара\n\nШаг 1: напишите название вещи.")
        elif data == "adm:cats":
            self.admin_categories(message)
        elif data == "adm:catnew":
            self.admin_states[user_id] = {"mode": "category_new", "stage": "category_name"}
            self.edit_panel(message, "Введите название новой категории:", [[self.button("Отмена", "adm:cancel")]])
        elif data == "adm:photosdone":
            state = self.admin_states.get(user_id)
            if state and state.get("mode") == "add":
                self.finish_new_product(chat_id, user_id)
            else:
                self.admin_states.pop(user_id, None)
                self.admin_prompt(chat_id, user_id, "Фото добавлено.", [[self.button("Открыть админку", "adm:home")]])
        elif data == "adm:photosmore":
            self.admin_prompt(chat_id, user_id, "Отправьте следующее фото.")
        elif data == "adm:skip":
            state = self.admin_states.get(user_id)
            if not state:
                self.admin_home(message, user_id)
                return
            stage = state.get("stage", "")
            if state.get("mode") == "edit":
                self.admin_states.pop(user_id, None)
                self.admin_home(message, user_id)
                return
            key = stage[4:] if stage.startswith("add_") else ""
            if stage == "add_measurement":
                index = int(state.get("measurement_index", 0)) + 1
                state["measurement_index"] = index
                fields = state.get("measurement_fields", [])
                if index < len(fields):
                    self.admin_prompt(chat_id, user_id, f"Замер: {fields[index][1]} в см. Напишите значение или «-», чтобы пропустить.", [[self.button("Пропустить", "adm:skip"), self.button("Отмена", "adm:cancel")]])
                else:
                    state["stage"] = "add_ik"
                    self.admin_prompt(chat_id, user_id, "Индивидуальная скидка в процентах (0 — без скидки):", [[self.button("Без скидки", "adm:skip"), self.button("Отмена", "adm:cancel")]])
                return
            if key == "ik":
                state.setdefault("values", {})["ik"] = 0
            elif key in {"half", "length", "rise", "d", "s"}:
                state.setdefault("values", {})[key] = ""
            self.advance_add(chat_id, user_id, "-")
        elif data == "adm:global":
            try:
                catalog = load_catalog_from_github()
                sale = catalog.get("set", {}).get("discount", {})
                percent = int(sale.get("percent", 0) or 0)
                amount = int(sale.get("amount", 0) or 0)
                enabled = bool(sale.get("enabled"))
                display = f"−{amount} ₽" if sale.get("type") == "amount" else f"{percent}%"
                self.edit_panel(message, f"🏷 Общая скидка\nСейчас: {'включена' if enabled else 'выключена'} · {display if enabled else 'нет'}", [
                    [self.button("−500 ₽ на всё", "adm:global:fixed500")],
                    [self.button("−1000 ₽ на всё", "adm:global:fixed1000")],
                    [self.button("Установить процент", "adm:global:percent")],
                    [self.button("Выключить скидку", "adm:global:off")],
                    [self.button("← Админка", "adm:home")],
                ])
            except (RuntimeError, OSError) as error:
                self.edit_panel(message, f"Не удалось загрузить каталог: {error}", [[self.button("← Админка", "adm:home")]])
        elif data == "adm:global:percent":
            self.admin_states[user_id] = {"mode": "global", "stage": "global_discount"}
            self.edit_panel(message, "Введите общую скидку в процентах (1–99). Введите 0, чтобы выключить:", [[self.button("Отмена", "adm:cancel")]])
        elif data == "adm:global:fixed500":
            try:
                catalog = load_catalog_from_github()
                self.set_global_amount_discount(catalog, 500)
                self.save_admin_catalog(chat_id, catalog, "Скидка 500 ₽ применена ко всем товарам.", user_id)
            except (RuntimeError, OSError, ValueError, TypeError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось применить скидку: {error}")
        elif data == "adm:global:fixed1000":
            try:
                catalog = load_catalog_from_github()
                self.set_global_amount_discount(catalog, 1000)
                self.save_admin_catalog(chat_id, catalog, "Скидка 1000 ₽ применена ко всем товарам.", user_id)
            except (RuntimeError, OSError, ValueError, TypeError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось применить скидку: {error}")
        elif data == "adm:global:off":
            try:
                catalog = load_catalog_from_github()
                self.set_global_discount(catalog, 0)
                self.save_admin_catalog(chat_id, catalog, "Общая скидка выключена.", user_id)
            except (RuntimeError, OSError, ValueError, TypeError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось отключить скидку: {error}")
        elif data.startswith("adm:list:"):
            try:
                self.admin_items(message, int(data.rsplit(":", 1)[1]))
            except ValueError:
                self.admin_items(message)
        elif data.startswith("adm:item:"):
            try:
                self.admin_item(message, int(data.rsplit(":", 1)[1]))
            except ValueError:
                self.admin_items(message)
        elif data.startswith("adm:field:"):
            parts = data.split(":")
            if len(parts) != 4:
                return
            item_id, field = int(parts[2]), parts[3]
            if field == "measurements":
                try:
                    catalog = load_catalog_from_github()
                    item = next(entry for entry in catalog["items"] if int(entry.get("id", -1)) == item_id)
                    fields = self.measurement_fields(catalog, int(item.get("c", 0) or 0))
                    rows = [[self.button(label, f"adm:field:{item_id}:{key}")] for key, label in fields]
                    rows.append([self.button("← К товару", f"adm:item:{item_id}")])
                    self.edit_panel(message, "Какой замер изменить?", rows)
                except (RuntimeError, OSError, ValueError, TypeError, StopIteration) as error:
                    self.edit_panel(message, f"Не удалось открыть замеры: {error}", [[self.button("← К товару", f"adm:item:{item_id}")]])
            elif field in {"t", "p", "s", "d", "photo", "half", "length", "rise", "width", "sleeve", "insole"}:
                self.admin_states[user_id] = {"mode": "edit", "stage": f"add_{field}", "item_id": item_id}
                prompts = {
                    "t": "Отправьте новое название.", "p": "Отправьте новую цену в рублях (0 — цена по запросу).",
                    "s": "Отправьте размер или «-», чтобы очистить.", "d": "Отправьте описание или «-», чтобы очистить.",
                    "photo": "Пришлите изображение как фото в чат или отправьте «-», чтобы удалить все фото.",
                    "half": "Отправьте полуобхват или «-», чтобы удалить замер.",
                    "length": "Отправьте длину в см или «-», чтобы удалить замер.",
                    "width": "Отправьте ширину в см или «-», чтобы удалить замер.",
                    "sleeve": "Отправьте длину рукава в см или «-», чтобы удалить замер.",
                    "insole": "Отправьте длину стельки в см или «-», чтобы удалить замер.",
                    "rise": "Отправьте выход/посадку или «-», чтобы удалить замер.",
                }
                self.admin_prompt(chat_id, user_id, prompts[field])
        elif data.startswith("adm:category:"):
            item_id = int(data.rsplit(":", 1)[1])
            try:
                cats = load_catalog_from_github().get("cats", [])
                rows = [[self.button(cat.get("t", "Без названия")[:30], f"adm:setcat:{item_id}:{cat.get('id')}")] for cat in cats]
                rows.append([self.button("Без категории", f"adm:setcat:{item_id}:0")])
                rows.append([self.button("← К товару", f"adm:item:{item_id}")])
                self.edit_panel(message, "Выберите категорию:", rows)
            except (RuntimeError, OSError) as error:
                self.edit_panel(message, f"Не удалось загрузить категории: {error}", [[self.button("← К товару", f"adm:item:{item_id}")]])
        elif data.startswith("adm:setcat:"):
            _, _, item_id_raw, category_raw = data.split(":")
            try:
                catalog = load_catalog_from_github()
                item_id, category_id = int(item_id_raw), int(category_raw)
                item = next(item for item in catalog["items"] if int(item.get("id", -1)) == item_id)
                if category_id and not any(int(cat.get("id", -1)) == category_id for cat in catalog.get("cats", [])):
                    raise ValueError("Категория не найдена")
                item["c"] = category_id
                self.save_admin_catalog(chat_id, catalog, f"Категория товара ID {item_id} обновлена.", user_id)
            except (RuntimeError, OSError, ValueError, TypeError, StopIteration) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось изменить категорию: {error}")
        elif data.startswith("adm:newcat:"):
            state = self.admin_states.get(user_id)
            if not state or state.get("stage") != "add_category":
                return
            try:
                category_id = int(data.rsplit(":", 1)[1])
                catalog = load_catalog_from_github()
                if category_id and not any(int(cat.get("id", -1)) == category_id for cat in catalog.get("cats", [])):
                    raise ValueError("Категория не найдена")
                state.setdefault("values", {})["c"] = category_id
                fields = self.measurement_fields(catalog, category_id)
                state["measurement_fields"] = fields
                state["measurement_index"] = 0
                state["stage"] = "add_d"
                self.admin_prompt(chat_id, user_id, "Напишите описание товара или нажмите «Пропустить».", [[self.button("Пропустить", "adm:skip"), self.button("Отмена", "adm:cancel")]])
            except (RuntimeError, OSError, ValueError, TypeError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось выбрать категорию: {error}")
        elif data.startswith("adm:sale:"):
            item_id = int(data.rsplit(":", 1)[1])
            self.admin_states[user_id] = {"mode": "edit", "stage": "add_ik", "item_id": item_id}
            self.admin_prompt(chat_id, user_id, "Отправьте скидку этого товара в процентах (0–99). Ноль уберёт индивидуальную скидку.")
        elif data.startswith("adm:delete:"):
            item_id = int(data.rsplit(":", 1)[1])
            self.edit_panel(message, f"Удалить товар ID {item_id}? Это действие сразу сохранит каталог.", [
                [self.button("Да, удалить", f"adm:deleteyes:{item_id}"), self.button("Нет", f"adm:item:{item_id}")],
            ])
        elif data.startswith("adm:deleteyes:"):
            item_id = int(data.rsplit(":", 1)[1])
            try:
                catalog = load_catalog_from_github()
                original_count = len(catalog["items"])
                catalog["items"] = [item for item in catalog["items"] if int(item.get("id", -1)) != item_id]
                if len(catalog["items"]) == original_count:
                    raise ValueError("Товар уже отсутствует")
                self.save_admin_catalog(chat_id, catalog, f"Товар ID {item_id} удалён.", user_id)
            except (RuntimeError, OSError, ValueError, TypeError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось удалить товар: {error}")
        elif data == "adm:deleteall":
            try:
                catalog = load_catalog_from_github()
                count = len(catalog["items"])
                self.edit_panel(message, f"Удалить все {count} товаров? Категории останутся без изменений. Это действие нельзя отменить.", [
                    [self.button("Да, удалить все товары", "adm:deleteallyes"), self.button("Отмена", "adm:home")],
                ])
            except (RuntimeError, OSError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось загрузить каталог: {error}")
        elif data == "adm:deleteallyes":
            try:
                catalog = load_catalog_from_github()
                count = len(catalog["items"])
                catalog["items"] = []
                self.save_admin_catalog(chat_id, catalog, f"Удалено товаров: {count}. Категории сохранены.", user_id)
            except (RuntimeError, OSError, ValueError, TypeError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось удалить товары: {error}")
        elif data.startswith("adm:cat:"):
            category_id = int(data.rsplit(":", 1)[1])
            try:
                catalog = load_catalog_from_github()
                category = next((entry for entry in catalog.get("cats", []) if int(entry.get("id", -1)) == category_id), None)
                if category is None:
                    raise ValueError("Категория не найдена")
                used = sum(1 for item in catalog["items"] if int(item.get("c", 0) or 0) == category_id)
                self.edit_panel(message, f"Категория «{category.get('t', '')}»\nТоваров в категории: {used}", [
                    [self.button("Переименовать", f"adm:catname:{category_id}")],
                    [self.button("Удалить категорию", f"adm:catdel:{category_id}")],
                    [self.button("← К категориям", "adm:cats")],
                ])
            except (RuntimeError, OSError, ValueError, TypeError) as error:
                self.edit_panel(message, f"Не удалось открыть категорию: {error}", [[self.button("← К категориям", "adm:cats")]])
        elif data.startswith("adm:catname:"):
            category_id = int(data.rsplit(":", 1)[1])
            self.admin_states[user_id] = {"mode": "category_edit", "stage": "category_name", "category_id": category_id}
            self.edit_panel(message, "Отправьте новое название категории:", [[self.button("Отмена", "adm:cancel")]])
        elif data.startswith("adm:catdel:"):
            category_id = int(data.rsplit(":", 1)[1])
            self.edit_panel(message, "Удалить категорию? Товары из неё останутся в каталоге и перейдут в «без категории».", [
                [self.button("Да, удалить", f"adm:catdeleteyes:{category_id}"), self.button("Нет", f"adm:cat:{category_id}")],
            ])
        elif data.startswith("adm:catdeleteyes:"):
            category_id = int(data.rsplit(":", 1)[1])
            try:
                catalog = load_catalog_from_github()
                category = next((entry for entry in catalog.get("cats", []) if int(entry.get("id", -1)) == category_id), None)
                if category is None:
                    raise ValueError("Категория уже удалена")
                catalog["cats"] = [entry for entry in catalog.get("cats", []) if int(entry.get("id", -1)) != category_id]
                for item in catalog["items"]:
                    if int(item.get("c", 0) or 0) == category_id:
                        item["c"] = 0
                self.save_admin_catalog(chat_id, catalog, f"Категория «{category.get('t', '')}» удалена. Товары перенесены в «без категории».", user_id)
            except (RuntimeError, OSError, ValueError, TypeError) as error:
                self.admin_prompt(chat_id, user_id, f"Не удалось удалить категорию: {error}")

    def admin_categories(self, message: dict[str, Any]) -> None:
        try:
            catalog = load_catalog_from_github()
            rows = [[self.button(f"{category.get('t', 'Без названия')[:30]} · ID {category.get('id')}", f"adm:cat:{category.get('id')}")] for category in catalog.get("cats", [])]
            rows.append([self.button("➕ Новая категория", "adm:catnew")])
            rows.append([self.button("← Админка", "adm:home")])
            self.edit_panel(message, f"🗂 Категории · {len(catalog.get('cats', []))}", rows)
        except (RuntimeError, OSError) as error:
            self.edit_panel(message, f"Не удалось загрузить категории: {error}", [[self.button("← Админка", "adm:home")]])

    def send_catalog(self, chat_id: int) -> None:
        try:
            catalog = load_catalog_from_github()
            items = catalog["items"][:40]
            lines = [f"{item.get('id')}: {item.get('t', 'Без названия')}" for item in items]
            suffix = f"\n… и ещё {len(catalog['items']) - len(items)}" if len(catalog["items"]) > len(items) else ""
            self.send(chat_id, f"В каталоге {len(catalog['items'])} позиций:\n" + ("\n".join(lines) or "Каталог пуст.") + suffix)
        except (RuntimeError, OSError) as error:
            self.send(chat_id, f"Не удалось прочитать каталог: {error}")

    def send_categories(self, chat_id: int) -> None:
        try:
            catalog = load_catalog_from_github()
            lines = [f"{category.get('id')}: {category.get('t', 'Без названия')}" for category in catalog.get("cats", [])]
            self.send(chat_id, "Категории:\n" + ("\n".join(lines) or "Категорий нет.") + "\n0: без категории")
        except (RuntimeError, OSError) as error:
            self.send(chat_id, f"Не удалось прочитать категории: {error}")

    def add_product(self, chat_id: int, arguments: str) -> None:
        fields = [field.strip() for field in arguments.split("|")]
        if len(fields) not in {5, 6}:
            self.send(chat_id, "Формат: /add Название | Цена | Размер | ID категории | Описание | Фото HTTPS URL (опционально)")
            return
        try:
            title, raw_price, size, raw_category, description = fields[:5]
            price = int(raw_price)
            category_id = int(raw_category or "0")
            photo_url = fields[5] if len(fields) == 6 else ""
            if not title or price < 0 or category_id < 0:
                raise ValueError
            if photo_url and not photo_url.lower().startswith("https://"):
                raise ValueError
            catalog = load_catalog_from_github()
            categories = catalog.get("cats", [])
            if category_id and not any(int(category.get("id", -1)) == category_id for category in categories):
                self.send(chat_id, "Такой ID категории нет. Посмотрите список категорий в catalog.json.")
                return
            new_id = max((int(item.get("id", 0)) for item in catalog["items"]), default=0) + 1
            product = {
                "id": new_id,
                "t": title,
                "d": description,
                "s": size,
                "p": price,
                "c": category_id,
                "at": int(time.time()),
                "ph": [],
            }
            if photo_url:
                product["photoData"] = photo_url
            catalog["items"].insert(0, product)
            commit = save_catalog_to_github(catalog)
            self.send(chat_id, f"Добавлено: {title} (ID {new_id}). GitHub Actions обновит витрину. Коммит {commit[:7]}.")
        except (RuntimeError, OSError) as error:
            self.send(chat_id, f"Не удалось добавить товар: {error}")
        except (ValueError, TypeError):
            self.send(chat_id, "Цена и ID категории должны быть целыми неотрицательными числами.")

    def delete_product(self, chat_id: int, arguments: str) -> None:
        try:
            item_id = int(arguments.strip())
            catalog = load_catalog_from_github()
            remaining = [item for item in catalog["items"] if int(item.get("id", -1)) != item_id]
            if len(remaining) == len(catalog["items"]):
                self.send(chat_id, f"Позиция с ID {item_id} не найдена.")
                return
            catalog["items"] = remaining
            commit = save_catalog_to_github(catalog)
            self.send(chat_id, f"Позиция ID {item_id} удалена. GitHub Actions обновит витрину. Коммит {commit[:7]}.")
        except (RuntimeError, OSError) as error:
            self.send(chat_id, f"Не удалось удалить товар: {error}")
        except (ValueError, TypeError):
            self.send(chat_id, "Формат: /delete ID")

    def run(self) -> None:
        print("Telegram-поллинг включён.")
        network_failures = 0
        while not self.stop_event.is_set():
            try:
                response = self.call("getUpdates", {"timeout": 25, "offset": self.offset, "allowed_updates": ["message", "callback_query"]})
                network_failures = 0
                for update in response.get("result", []):
                    self.offset = int(update["update_id"]) + 1
                    self.handle(update)
            except TelegramPollingConflict as error:
                print(error, file=sys.stderr)
                return
            except Exception as error:
                network_failures += 1
                retry_delay = min(60, 4 * (2 ** min(network_failures - 1, 4)))
                print(f"Telegram: временная ошибка {type(error).__name__}; повтор через {retry_delay} сек.")
                self.stop_event.wait(retry_delay)


def main() -> int:
    parser = argparse.ArgumentParser(description="Забвение: Python-сервер и Telegram-бот")
    default_host = "0.0.0.0" if WEB_APP_URL else "127.0.0.1"
    parser.add_argument("--host", default=os.getenv("HOST", default_host))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "4190")))
    parser.add_argument("--no-bot", action="store_true", help="не запускать Telegram polling")
    args = parser.parse_args()
    stop_event = threading.Event()
    server = ThreadingHTTPServer((args.host, args.port), StoreHandler)
    print(f"Забвение: http://{args.host}:{args.port}")
    try:
        lan_ip = socket.gethostbyname(socket.gethostname())
    except OSError:
        lan_ip = "127.0.0.1"
    if lan_ip not in {"127.0.0.1", "0.0.0.0"}:
        print(f"В сети: http://{lan_ip}:{args.port}")
    if not WEB_APP_URL:
        print("WEB_APP_URL не задан: кнопка Web App в боте выключена.")
        print("Для Telegram нужен публичный HTTPS-адрес, одного локального IP недостаточно.")
    if not GITHUB_TOKEN:
        print("GITHUB_TOKEN не задан: изменения каталога будут отклоняться.")
    if not args.no_bot and BOT_TOKEN:
        threading.Thread(target=TelegramBot(BOT_TOKEN, stop_event).run, daemon=True).start()
    elif not args.no_bot:
        print("Telegram-поллинг выключен: задайте BOT_TOKEN в окружении.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановка.")
    finally:
        stop_event.set()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
