const tg = window.Telegram?.WebApp;
tg?.ready();
tg?.expand();

const API_BASE = localStorage.getItem("shop_api") || "";
const ADMIN_ID = 1018272961;
const userId = tg?.initDataUnsafe?.user?.id;

async function loadCatalog() {
  const response = await fetch(`${API_BASE}/api/products`);
  if (!response.ok) throw new Error("Каталог недоступен");
  const products = await response.json();
  document.querySelector("#catalog").innerHTML = products.map(product => `
    <article class="card">
      ${product.image ? `<img src="${escapeHtml(product.image)}" alt="">` : ""}
      <div class="card-body">
        <h2>${escapeHtml(product.name)}</h2>
        ${product.description ? `<p>${escapeHtml(product.description)}</p>` : ""}
        <div class="price">${Number(product.price).toLocaleString("ru-RU")} ₽</div>
      </div>
    </article>`).join("") || "<p>Каталог пуст</p>";
}

function escapeHtml(value) {
  return String(value).replace(/[&<>'"]/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[char]));
}

if (Number(userId) === ADMIN_ID) document.querySelector("#adminButton").hidden = false;

document.querySelector("#adminButton").addEventListener("click", () => document.querySelector("#adminDialog").showModal());
document.querySelector("#adminForm").addEventListener("submit", async event => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.currentTarget));
  const response = await fetch(`${API_BASE}/api/admin/products`, {
    method:"POST",
    headers:{"Content-Type":"application/json","X-Telegram-Init-Data":tg?.initData || ""},
    body:JSON.stringify(data)
  });
  if (!response.ok) return alert("Не удалось сохранить товар");
  event.currentTarget.reset();
  document.querySelector("#adminDialog").close();
  await loadCatalog();
});

loadCatalog().catch(error => {
  document.querySelector("#catalog").innerHTML = `<p>${escapeHtml(error.message)}</p>`;
});
