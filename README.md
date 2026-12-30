# ZABVENIE Telegram Mini App

Статическая Telegram Mini App витрина размещается на GitHub Pages.
Сервер и бот запускаются отдельно на вашем сервере; токен Telegram находится только в переменных окружения сервера.

## GitHub Pages

Workflow `.github/workflows/pages.yml` публикует статические файлы из ветки `main`.
HTTPS-адрес вида:

`https://wddswemark.github.io/wdsweshopp/`

Не публикуйте `.env`, токены или приватные ключи в этом репозитории.

## Python-бот и публикация каталога

1. На VPS установите Python 3 и клонируйте этот репозиторий.
2. Скопируйте `server/.env.example` в `server/.env`, задайте значения и ограничьте доступ к файлу (`chmod 600 server/.env`). Положите свой `hi.png` в корень репозитория рядом с `catalog.json`; бот отправит его в стартовом меню:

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

3. Запустите `python3 server/run.py`. Python API слушает только `127.0.0.1`; бот работает через Telegram polling.
4. Напишите боту `/admin`. Каталог можно смотреть командами `/catalog` и `/categories`, добавлять — `/add Название | Цена | Размер | ID категории | Описание`, удалять — `/delete ID`. Фото — необязательное последнее поле HTTPS URL.
5. Команды администратора записывают `catalog.json` в GitHub; push автоматически запускает Actions и обновляет Pages. Откройте **Settings → Pages**, выберите **GitHub Actions** как источник деплоя, затем разрешите workflow в **Actions**, если GitHub запросит подтверждение.
6. В BotFather укажите Web App URL `https://wddswemark.github.io/wdsweshopp/`.

Для редактирования каталога прямо в панели Mini App дополнительно нужен HTTPS-домен API. Направьте домен на VPS, настройте Caddy с `reverse_proxy 127.0.0.1:4190` и укажите в `config.js` `apiBase: "https://api.example.com"`. Без API домена изменения из панели останутся локальными, но команды бота продолжат менять публичный каталог.

Токены бота и GitHub хранятся только в `.env` на VPS. Actions и браузер их не получают. Python API не раздаёт файлы репозитория или секреты.

В Mini App администратор может создавать, редактировать и удалять товары, задавать индивидуальные скидки и включать общую скидку с процентом для всего каталога. Для размеров и замеров доступны полуобхват, длина и выход.
