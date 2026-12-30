export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "*";
    const cors = {
      "Access-Control-Allow-Origin": origin,
      "Access-Control-Allow-Headers": "Content-Type, X-Telegram-Init-Data",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS"
    };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });

    if (url.pathname === "/api/products" && request.method === "GET") {
      const products = await env.CATALOG.get("products", "json") || [];
      return json(products, 200, cors);
    }

    if (url.pathname === "/api/admin/products" && request.method === "POST") {
      if (!(await isAdmin(request, env))) return json({ error: "Forbidden" }, 403, cors);
      const product = await request.json();
      if (!product.name || !Number.isFinite(Number(product.price))) return json({ error: "Invalid product" }, 400, cors);
      const products = await env.CATALOG.get("products", "json") || [];
      products.push({ id: crypto.randomUUID(), name: product.name, price: Number(product.price), description: product.description || "", image: product.image || "" });
      await env.CATALOG.put("products", JSON.stringify(products));
      return json({ ok: true }, 200, cors);
    }

    return json({ error: "Not found" }, 404, cors);
  }
};

async function isAdmin(request, env) {
  const initData = request.headers.get("X-Telegram-Init-Data") || "";
  if (!initData || !env.BOT_TOKEN) return false;
  const params = new URLSearchParams(initData);
  const hash = params.get("hash");
  params.delete("hash");
  const dataCheckString = [...params.entries()].sort(([a],[b]) => a.localeCompare(b)).map(([k,v]) => `${k}=${v}`).join("\n");
  const enc = new TextEncoder();
  const secretKey = await crypto.subtle.importKey("raw", enc.encode("WebAppData"), { name:"HMAC", hash:"SHA-256" }, false, ["sign"]);
  const secret = await crypto.subtle.sign("HMAC", secretKey, enc.encode(env.BOT_TOKEN));
  const key = await crypto.subtle.importKey("raw", secret, { name:"HMAC", hash:"SHA-256" }, false, ["sign"]);
  const signature = await crypto.subtle.sign("HMAC", key, enc.encode(dataCheckString));
  const expected = [...new Uint8Array(signature)].map(b => b.toString(16).padStart(2,"0")).join("");
  if (hash !== expected) return false;
  const user = JSON.parse(params.get("user") || "{}");
  return String(user.id) === String(env.ADMIN_ID);
}

function json(value, status, headers) {
  return new Response(JSON.stringify(value), { status, headers: { ...headers, "Content-Type":"application/json" } });
}
