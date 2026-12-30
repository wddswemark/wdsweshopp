# Cloudflare Worker

Worker для каталога использует binding `CATALOG` типа KV.

1. Создайте namespace: `wdsweshopp_catalog`.
2. В `wrangler.toml` замените `REPLACE_WITH_KV_NAMESPACE_ID` на ID namespace.
3. Задайте секрет бота: `wrangler secret put BOT_TOKEN`.
4. Разверните: `wrangler deploy`.

The configured Telegram bot is `@sjhdbvfiweshfowiju_bot`; the admin Telegram ID is `1018272961`.
