# ZABVENIE Telegram Mini App

Статическая Telegram Mini App витрина размещается на GitHub Pages.
Сервер и бот запускаются отдельно на вашем сервере; токен Telegram находится только в переменных окружения сервера.

## GitHub Pages

Workflow `.github/workflows/pages.yml` публикует содержимое ветки `main`.
HTTPS-адрес вида:

`https://wddswemark.github.io/wdsweshopp/`

Не публикуйте `.env`, токены или приватные ключи в этом репозитории.

## Python-бот и публикация каталога

1. На сервере установите Python 3.
2. Скопируйте `server/.env.example` в `server/.env`, затем задайте значения:

```env
ADMIN_TG_ID=1018272961
BOT_TOKEN=<новый_токен_после_отзыва_старого>
WEB_APP_URL=https://wddswemark.github.io/wdsweshopp/
GITHUB_TOKEN=<fine-grained-token>
GITHUB_OWNER=wddswemark
GITHUB_REPO=wdsweshopp
GITHUB_BRANCH=main
ALLOWED_ORIGIN=https://wddswemark.github.io
HOST=127.0.0.1
PORT=4190
```

Создайте fine-grained token только для `wddswemark/wdsweshopp`, с `Contents: Read and write`; храните его только в `server/.env` на VPS. Не добавляйте `.env` в Git.

3. Дайте VPS домен, направьте DNS A-запись на его IP и установите Caddy. В Caddyfile:

```caddy
api.example.com {
    reverse_proxy 127.0.0.1:4190
}
```

4. В `config.js` укажите `apiBase: "https://api.example.com"` (без завершающего `/`). Это адрес только Python API; сам Web App остаётся на GitHub Pages.
5. Запустите `python3 server/run.py` из клонированного репозитория. Скопируйте `server/.env.example` в `server/.env`, заполните секреты и задайте права `chmod 600 server/.env`. Для автоматического запуска после перезагрузки используйте systemd.
6. В BotFather задайте Web App URL `https://wddswemark.github.io/wdsweshopp/`.

Админское добавление и удаление меняют каталог через защищённый Python API. Сервер проверяет Telegram `initData`, затем коммитит `catalog.json` в GitHub. Коммит автоматически запускает `.github/workflows/pages.yml`, и Actions публикует обновлённый каталог. Ни токен бота, ни GitHub token не отправляются браузеру.

Без HTTPS-домена для API панель администратора сохранит правки только локально на устройстве. GitHub Pages уже обслуживается по HTTPS, но не может запускать Python.
