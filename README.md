# ZABVENIE Telegram Mini App

Статическая Telegram Mini App витрина размещается на GitHub Pages.
Сервер и бот запускаются отдельно на вашем сервере; токен Telegram находится только в переменных окружения сервера.

## GitHub Pages

Workflow `.github/workflows/pages.yml` публикует содержимое ветки `main`.
HTTPS-адрес вида:

`https://wddswemark.github.io/wdsweshopp/`

Не публикуйте `.env`, токены или приватные ключи в этом репозитории.

## Подключение отдельного Python-сервера

1. На сервере установите Python 3.
2. В `server/.env` задайте только секреты:

```env
ADMIN_TG_ID=1018272961
BOT_TOKEN=<новый_токен_после_отзыва_старого>
WEB_APP_URL=https://wddswemark.github.io/wdsweshopp/
ALLOWED_ORIGIN=https://wddswemark.github.io
HOST=127.0.0.1
PORT=4190
```

3. Запустите `python3 server/run.py`.
4. Закройте приложение HTTPS-реверс-прокси на своём домене и пропишите этот домен в `config.js` как `apiBase`.
5. В BotFather задайте Web App URL как адрес GitHub Pages.
