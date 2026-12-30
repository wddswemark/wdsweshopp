(() => {
  'use strict';
  const API_BASE = (window.ZABVENIE_CONFIG?.apiBase || '').replace(/\/+$/, '');
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const grid = $('#grid'), filters = $('#filters'), empty = $('#empty'), counter = $('#counter') || { textContent: '' };
  const statusText = $('#syncStatus') || { textContent: '' }, updatedAt = { textContent: '' }, statusline = { classList: { toggle() {} } };
  const fallback = { cats: [{ id: 0, t: 'Все' }], items: [
    { id: 1, t: 'Steel Memory Coat', s: 'M', p: 12500, c: 1, ph: [] },
    { id: 2, t: 'Ashline Longsleeve', s: 'L', p: 3900, c: 2, ph: [] },
    { id: 3, t: 'Afterlight Denim', s: 'S–M', p: 6800, c: 3, ph: [] },
    { id: 4, t: 'Blackout Runner', s: '42', p: 7400, c: 4, ph: [] }
  ]};
  let catalog = null, activeCat = 0, favOnly = false, sizeFilter = '', sortMode = 'new';
  const ADMIN_ID = '1018272961';
  const prefsKey = 'zabvenie:filters';
  const favKey = 'zabvenie:favs';
  const readFavs = () => { try { return new Set(JSON.parse(localStorage.getItem(favKey) || '[]')); } catch { return new Set(); } };
  const writeFavs = (set) => localStorage.setItem(favKey, JSON.stringify([...set]));

  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const money = (n) => n ? `${Number(n).toLocaleString('ru-RU')} ₽` : 'цена по запросу';
  const asset = (id, suffix = '.webp') => `./p/${id}${suffix}`;
  const itemPhotos = (item) => {
    const photos = Array.isArray(item?.ph) ? item.ph.map((p) => p?.b ? asset(p.b) : p?.l ? `data:image/webp;base64,${p.l}` : '').filter(Boolean) : [];
    if (!photos.length && (item?.photoData || item?.photo)) photos.push(item.photoData || asset(item.photo));
    return [...new Set(photos)];
  };
  const setStatus = (text, stale = false) => { statusText.textContent = text; statusline.classList.toggle('stale', stale); };
  const nowLabel = (timestamp) => timestamp ? new Date(timestamp * 1000).toLocaleString('ru-RU', { day:'2-digit', month:'2-digit', hour:'2-digit', minute:'2-digit' }) : 'локальный архив';

  function drawFilters() {
    const cats = [{ id: 0, t: 'Все' }, ...(catalog?.cats || [])];
    filters.innerHTML = cats.map((c) => `<button class="filter ${c.id === activeCat ? 'active' : ''}" data-cat="${c.id}">${esc(c.t)}</button>`).join('');
    $$('.filter', filters).forEach((b) => b.addEventListener('click', () => { activeCat = Number(b.dataset.cat); drawFilters(); drawCards(); }));
  }

  function drawCards() {
    const favs = readFavs();
    let items = (catalog?.items || []).filter((i) => {
      const size = String(i.s || '').toUpperCase().replaceAll('–', '-');
      const matchesSize = !sizeFilter || size.split(/[,/\s-]+/).includes(sizeFilter) || size.includes(sizeFilter);
      return (!activeCat || Number(i.c) === activeCat) && (!favOnly || favs.has(Number(i.id))) && matchesSize;
    });
    items = [...items].sort((a, b) => sortMode === 'cheap' ? (Number(a.p ?? 1e12) - Number(b.p ?? 1e12)) : sortMode === 'expensive' ? (Number(b.p ?? 0) - Number(a.p ?? 0)) : (Number(b.at ?? b.id) - Number(a.at ?? a.id)));
    counter.textContent = `${items.length} ${items.length === 1 ? 'позиция' : 'позиций'}`;
    empty.hidden = items.length > 0;
    if (items.length) empty.replaceChildren();
    else if (favOnly) empty.innerHTML = `<strong>Пока тихо</strong><span>Загляни в каталог, там есть на что залипнуть.</span><button type="button" data-back-catalog>Открыть каталог</button>`;
    else empty.textContent = 'Каталог пуст.';
    grid.innerHTML = items.map((item, index) => {
      const photos = itemPhotos(item), photo = photos[0] || '';
      const img = photo ? `<img src="${esc(photo)}" alt="${esc(item.t || '')}" loading="lazy" onerror="this.remove()">` : `<span class="placeholder">${esc((item.t || 'З').slice(0, 1))}</span>`;
      const sold = item.x || item.status === 'sold' ? '<span class="sold">продано</span>' : '';
      const discount = item.k ? `<span class="discount">−${esc(item.k)}%</span>` : '';
      const old = item.o ? `<s>${money(item.o)}</s>` : '';
      return `<article class="card" style="animation-delay:${Math.min(index * 35, 500)}ms" data-id="${esc(item.id)}"><div class="media">${img}${sold}${discount}<button class="heart" aria-label="В избранное" data-fav="${esc(item.id)}"><svg viewBox="0 0 24 24"><path d="M20.8 8.6c0 5.2-8.8 10.1-8.8 10.1S3.2 13.8 3.2 8.6A4.6 4.6 0 0 1 12 6.4a4.6 4.6 0 0 1 8.8 2.2Z"/></svg></button></div><div class="meta"><div class="name">${esc(item.t || 'без названия')}</div><div class="details"><span>${esc(item.s || '—')}</span><span class="price">${old} ${money(item.p)}</span></div></div></article>`;
    }).join('');
    $$('.card', grid).forEach((card) => {
      card.addEventListener('pointermove', (e) => {
        if (reduced || e.pointerType === 'touch') return;
        const r = card.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
        card.style.transform = `perspective(700px) rotateX(${(-y * 2.4).toFixed(2)}deg) rotateY(${(x * 2.8).toFixed(2)}deg) translateY(-4px)`;
      });
      card.addEventListener('pointerleave', () => { card.style.transform = ''; });
      card.addEventListener('click', (e) => {
        if (e.target.closest('.heart')) return;
        const item = items.find((x) => String(x.id) === String(card.dataset.id));
        if (item) openDetail(item, card);
      });
    });
    $$('.heart', grid).forEach((heart) => heart.addEventListener('click', (e) => {
      e.stopPropagation(); const id = Number(heart.dataset.fav), next = readFavs();
      next.has(id) ? next.delete(id) : next.add(id); writeFavs(next); heart.classList.toggle('on', next.has(id));
      if (favOnly) drawCards();
    }));
    $$('.heart', grid).forEach((heart) => heart.classList.toggle('on', favs.has(Number(heart.dataset.fav))));
    $('[data-back-catalog]', empty)?.addEventListener('click', () => { favOnly = false; $$('.tab').forEach((x) => x.classList.toggle('active', x.id !== 'favTab')); drawCards(); });
  }

  const detail = $('#detail'), detailMedia = $('#detailMedia'), detailTitle = $('#detailTitle'), detailMeta = $('#detailMeta'), detailDescription = $('#detailDescription'), detailRelated = $('#detailRelated'), detailFav = $('#detailFav'), detailShare = $('#detailShare');
  let detailItem = null, detailCloseTimer = 0;
  function relatedMarkup(item) {
    const same = (catalog?.items || []).filter((x) => String(x.id) !== String(item.id) && Number(x.c) === Number(item.c));
    const picks = [...same, ...(catalog?.items || []).filter((x) => String(x.id) !== String(item.id) && !same.includes(x))].slice(0, 3);
    if (!picks.length) return '';
    return `<h3>Ещё можно примерить</h3><div class="related-track">${picks.map((x) => { const p = itemPhotos(x)[0]; return `<button class="related-item" type="button" data-related="${esc(x.id)}">${p ? `<img src="${esc(p)}" alt="">` : '<span class="placeholder">З</span>'}<b>${esc(x.t || 'Без названия')}</b><small>${money(x.p)}</small></button>`; }).join('')}</div>`;
  }
  function galleryMarkup(item) {
    const photos = itemPhotos(item);
    if (!photos.length) return `<span class="placeholder">${esc((item.t || 'З').slice(0, 1))}</span>`;
    return `<div class="gallery-track">${photos.map((p, i) => `<div class="gallery-slide"><img src="${esc(p)}" alt="${esc(item.t || '')} · фото ${i + 1}" draggable="false"></div>`).join('')}</div>${photos.length > 1 ? `<div class="gallery-dots" role="tablist" aria-label="Фотографии">${photos.map((_, i) => `<button type="button" class="gallery-dot ${i === 0 ? 'active' : ''}" data-gallery-dot="${i}" aria-label="Фото ${i + 1}"></button>`).join('')}</div>` : ''}`;
  }
  function openDetail(item, card) {
    clearTimeout(detailCloseTimer);
    detailItem = item;
    $$('.card.selected').forEach((x) => x.classList.remove('selected')); if (card?.classList) card.classList.add('selected');
    detailMedia.innerHTML = galleryMarkup(item);
    detailTitle.textContent = item.t || 'Без названия';
    detailMeta.innerHTML = item.o ? `<strong>${money(item.p)}</strong> <s>${money(item.o)}</s> <em>−${esc(item.k || Math.round((1 - item.p / item.o) * 100))}%</em> · размер ${esc(item.s || 'не указан')}` : `${money(item.p)}  ·  размер ${esc(item.s || 'не указан')}`;
    detailDescription.textContent = item.d || 'Описание появится в архиве позже.';
    detailRelated.innerHTML = relatedMarkup(item); detailRelated.hidden = !detailRelated.innerHTML;
    const liked = readFavs().has(Number(item.id)); detailFav.classList.toggle('on', liked); detailFav.setAttribute('aria-label', liked ? 'Убрать из избранного' : 'Добавить в избранное');
    detail.classList.remove('closing');
    detail.style.removeProperty('--detail-shift');
    detail.style.removeProperty('--detail-opacity');
    detail.classList.add('open');
    document.body.classList.add('modal-open');
    bindGallery();
    $$('.related-item', detailRelated).forEach((b) => b.addEventListener('click', () => { const next = catalog.items.find((x) => String(x.id) === String(b.dataset.related)); if (next) openDetail(next, card || { classList: { add() {} } }); }));
  }
  function closeDetail({ swipe = false } = {}) {
    if (!detail.classList.contains('open')) return;
    clearTimeout(detailCloseTimer);
    detail.classList.add('closing');
    detail.style.setProperty('--detail-shift', swipe ? '100%' : '0%');
    detail.style.setProperty('--detail-opacity', swipe ? '0' : '0');
    detailCloseTimer = setTimeout(() => {
      detail.classList.remove('open', 'closing');
      detail.style.removeProperty('--detail-shift');
      detail.style.removeProperty('--detail-opacity');
      document.body.classList.remove('modal-open');
      detailItem = null;
    }, swipe ? 360 : 300);
  }
  function bindGallery() {
    const track = $('.gallery-track', detailMedia); if (!track) return;
    const dots = $$('.gallery-dot', detailMedia);
    const sync = () => { const index = Math.round(track.scrollLeft / Math.max(track.clientWidth, 1)); dots.forEach((d, i) => d.classList.toggle('active', i === index)); };
    track.addEventListener('scroll', sync, { passive: true });
    dots.forEach((d) => d.addEventListener('click', () => track.children[Number(d.dataset.galleryDot)]?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' })));
  }
  $('#detailClose').addEventListener('click', closeDetail);
  detail.addEventListener('click', (e) => { if (e.target === detail) closeDetail(); });
  const faqOverlay = $('#faqOverlay'), faqOpen = $('#faqOpen'), faqCard = $('.faq-card', faqOverlay);
  let faqCloseTimer = 0;
  function closeFaq() {
    if (faqOverlay.hidden) return;
    clearTimeout(faqCloseTimer);
    faqOverlay.classList.remove('open');
    faqOverlay.setAttribute('aria-hidden', 'true');
    faqOpen.setAttribute('aria-expanded', 'false');
    faqCloseTimer = setTimeout(() => { faqOverlay.hidden = true; faqOpen.focus(); }, 300);
  }
  faqOpen.addEventListener('click', () => {
    clearTimeout(faqCloseTimer);
    faqOverlay.hidden = false;
    faqOverlay.setAttribute('aria-hidden', 'false');
    faqOpen.setAttribute('aria-expanded', 'true');
    requestAnimationFrame(() => { faqOverlay.classList.add('open'); faqCard.focus(); });
  });
  $('#faqClose').addEventListener('click', closeFaq);
  $('.faq-backdrop', faqOverlay).addEventListener('click', closeFaq);
  faqOverlay.addEventListener('click', (event) => { if (event.target === faqOverlay) closeFaq(); });
  faqCard.addEventListener('keydown', (event) => {
    if (event.key !== 'Tab') return;
    const focusable = $$('button:not([disabled])', faqCard);
    const first = focusable[0], last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  });
  const detailCard = $('.detail-card', detail);
  (() => {
    let active = false, startX = 0, startY = 0, lastY = 0, startedOnGallery = false;
    const reset = (cancelled = false) => {
      if (!active) return;
      const distance = Math.max(0, lastY - startY);
      active = false;
      detail.classList.remove('dragging');
      if (!cancelled && distance > 86) return closeDetail({ swipe: true });
      detail.style.removeProperty('--detail-shift');
      detail.style.removeProperty('--detail-opacity');
    };
    detailCard.addEventListener('pointerdown', (e) => {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      if (detailCard.scrollTop > 0) return;
      startedOnGallery = Boolean(e.target.closest('.gallery-track'));
      if (startedOnGallery) return;
      active = true; startX = e.clientX; startY = lastY = e.clientY;
      detail.classList.add('dragging');
    });
    detailCard.addEventListener('pointermove', (e) => {
      if (!active) return;
      const dx = e.clientX - startX, dy = e.clientY - startY;
      if (Math.abs(dx) > Math.abs(dy) || dy < 0) return;
      lastY = e.clientY; e.preventDefault();
      const progress = Math.min(1, dy / Math.max(detailCard.clientHeight, 1));
      detail.style.setProperty('--detail-shift', `${dy}px`);
      detail.style.setProperty('--detail-opacity', `${1 - progress * .7}`);
    }, { passive: false });
    detailCard.addEventListener('pointerup', () => reset());
    detailCard.addEventListener('pointercancel', () => reset(true));
    detailCard.addEventListener('pointerleave', () => { if (active && startedOnGallery) reset(true); });
  })();
  $('#sellerBtn').addEventListener('click', () => { window.location.href = 'https://t.me/wertisobot'; });
  detailFav.addEventListener('click', () => { if (!detailItem) return; const next = readFavs(); const id = Number(detailItem.id); next.has(id) ? next.delete(id) : next.add(id); writeFavs(next); detailFav.classList.toggle('on', next.has(id)); detailFav.setAttribute('aria-label', next.has(id) ? 'Убрать из избранного' : 'Добавить в избранное'); drawCards(); });
  detailShare.addEventListener('click', async () => { if (!detailItem) return; const text = `${detailItem.t} · ${money(detailItem.p)}\n${location.href.split('#')[0]}#item-${detailItem.id}`; try { if (navigator.share) await navigator.share({ title: detailItem.t, text, url: `${location.href.split('#')[0]}#item-${detailItem.id}` }); else if (navigator.clipboard) { await navigator.clipboard.writeText(text); showToast('Ссылка скопирована'); } } catch (e) { if (e?.name !== 'AbortError') showToast('Не получилось поделиться'); } });
  function showToast(message) { let toast = $('#toast'); if (!toast) { toast = document.createElement('div'); toast.id = 'toast'; document.body.appendChild(toast); } toast.textContent = message; toast.classList.add('show'); clearTimeout(showToast.timer); showToast.timer = setTimeout(() => toast.classList.remove('show'), 1800); }
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (!faqOverlay.hidden) closeFaq();
    else if (detail.classList.contains('open')) closeDetail();
  });

  function normalize(data) {
    if (!data || !Array.isArray(data.items)) throw new Error('Неверный формат catalog.json');
    return { cats: Array.isArray(data.cats) ? data.cats : [], items: data.items, set: data.set || {} };
  }

  const readPrefs = () => { try { return JSON.parse(localStorage.getItem(prefsKey) || '{}'); } catch { return {}; } };
  const savePrefs = () => localStorage.setItem(prefsKey, JSON.stringify({ size: sizeFilter, sort: sortMode }));
  function drawConfig() {
    const sizes = ['', 'XS', 'S', 'M', 'L', 'XL', 'XXL'];
    const sorts = [['new', 'Сначала новые'], ['cheap', 'Дешевле'], ['expensive', 'Дороже']];
    $('#sizeOptions').innerHTML = sizes.map((s) => `<button class="choice ${s === sizeFilter ? 'selected' : ''}" data-size="${s}">${s || 'Все'}</button>`).join('');
    $('#sortOptions').innerHTML = sorts.map(([id, label]) => `<button class="choice ${id === sortMode ? 'selected' : ''}" data-sort="${id}">${label}</button>`).join('');
    $$('.choice[data-size]').forEach((b) => b.addEventListener('click', () => { sizeFilter = b.dataset.size; savePrefs(); drawConfig(); drawCards(); }));
    $$('.choice[data-sort]').forEach((b) => b.addEventListener('click', () => { sortMode = b.dataset.sort; savePrefs(); drawConfig(); drawCards(); }));
    $('#showCount').textContent = `Показать ${((catalog?.items || []).filter((i) => (!activeCat || Number(i.c) === activeCat) && (!sizeFilter || String(i.s || '').toUpperCase().includes(sizeFilter))).length)} вещей`;
  }

  function adminState() {
    const tgId = window.Telegram?.WebApp?.initDataUnsafe?.user?.id;
    if (!tgId) return false;
    return String(tgId) === ADMIN_ID;
  }
  async function syncCatalogToServer() {
    if (!adminState() || location.protocol === 'file:') return;
    if (!API_BASE) { setAdminStatus('Сохранено только на этом устройстве: настройте HTTPS API URL.'); return; }
    const initData = window.Telegram?.WebApp?.initData || '';
    if (!initData) return;
    try {
      const res = await fetch(`${API_BASE}/api/catalog`, { method: 'PUT', headers: { 'content-type': 'application/json', 'x-telegram-init-data': initData }, body: JSON.stringify(catalog) });
      if (!res.ok) {
        const detail = await res.json().catch(() => ({}));
        throw new Error(detail.error || `HTTP ${res.status}`);
      }
      setAdminStatus('Каталог отправлен в GitHub; Actions обновит страницу.');
    } catch (error) {
      setAdminStatus(`Не удалось опубликовать каталог: ${error.message}`);
    }
  }
  function persistCatalog() {
    localStorage.setItem('zabvenie:catalog', JSON.stringify(catalog));
    localStorage.removeItem('zabvenie:catalog-deleted');
    drawFilters(); drawCards();
    void syncCatalogToServer();
  }
  function renderAdminCategories() {
    const select = $('#adminCategory'), list = $('#adminCategories');
    if (!select || !list) return;
    const cats = catalog?.cats || [];
    select.innerHTML = '<option value="0">Без категории</option>' + cats.map((c) => `<option value="${esc(c.id)}">${esc(c.t)}</option>`).join('');
    list.innerHTML = cats.map((c) => `<button type="button" data-cat-remove="${esc(c.id)}"><span>${esc(c.t)}</span><i>×</i></button>`).join('');
    $('[data-cat-remove]', list).forEach((b) => b.addEventListener('click', () => {
      const id = Number(b.dataset.catRemove);
      catalog.cats = (catalog.cats || []).filter((c) => Number(c.id) !== id);
      catalog.items = (catalog.items || []).map((item) => Number(item.c) === id ? { ...item, c: 0 } : item);
      persistCatalog(); renderAdminCategories(); renderAdminItems();
      setAdminStatus('Категория удалена. Вещи сохранены без категории.');
    }));
  }
  function renderAdminItems() {
    const box = $('#adminItems'); if (!box) return;
    renderAdminCategories();
    box.innerHTML = (catalog?.items || []).slice(0, 80).map((item) => `<div class="admin-item"><span>${esc(item.t)}<small>${money(item.p)} · ${esc(item.s || '—')}</small></span><button data-remove="${item.id}" aria-label="Удалить">×</button></div>`).join('');
    $('[data-remove]', box).forEach((b) => b.addEventListener('click', () => { catalog.items = catalog.items.filter((x) => String(x.id) !== String(b.dataset.remove)); persistCatalog(); renderAdminItems(); }));
  }
  async function addAdminItem() {
    catalog ||= { cats: [], items: [] };
    const title = $('#adminTitle').value.trim(), base = Number($('#adminPrice').value), size = $('#adminSize').value.trim(), categoryId = Number($('#adminCategory').value) || 0, discount = Math.max(0, Math.min(99, Number($('#adminDiscount').value) || 0));
    if (!title || !base) { $('#adminStatus').textContent = 'Нужно указать название и цену'; return; }
    const cat = catalog.cats.find((x) => Number(x.id) === categoryId);
    const file = $('#adminPhoto').files?.[0]; let photoData = '';
    if (file) photoData = await new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result); r.readAsDataURL(file); });
    catalog.items.unshift({ id: Math.max(0, ...catalog.items.map((x) => Number(x.id) || 0)) + 1, t: title, d: $('#adminDescription').value.trim(), s: size, p: Math.round(base * (1 - discount / 100)), o: discount ? base : 0, k: discount, c: cat?.id || 0, at: Math.floor(Date.now() / 1000), ph: [], photoData });
    persistCatalog(); renderAdminItems(); $('#adminStatus').textContent = 'Вещь добавлена в локальный каталог';
  }

  async function loadCatalog() {
    const prefs = readPrefs(); sizeFilter = prefs.size || ''; sortMode = prefs.sort || 'new';
    setStatus('загружаю архив');
    try {
      if (location.protocol === 'file:') throw new Error('file protocol uses embedded catalog');
      const res = await fetch('./catalog.json', { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      catalog = normalize(await res.json());
      localStorage.setItem('zabvenie:catalog', JSON.stringify(catalog));
      localStorage.setItem('zabvenie:catalog-time', String(Date.now()));
      setStatus('архив синхронизирован');
      updatedAt.textContent = nowLabel(catalog.items[0]?.at);
    } catch (error) {
      try {
        const saved = normalize(JSON.parse(localStorage.getItem('zabvenie:catalog') || 'null'));
        if (!saved.items.length) throw new Error('empty local copy');
        catalog = saved; setStatus('локальная копия / проверь сеть', true); updatedAt.textContent = 'stale';
      } catch {
        try { catalog = normalize(JSON.parse($('#initialCatalog').textContent)); localStorage.setItem('zabvenie:catalog', JSON.stringify(catalog)); localStorage.removeItem('zabvenie:catalog-deleted'); setStatus('локальный архив'); updatedAt.textContent = 'embedded'; }
        catch { catalog = fallback; setStatus('демо-архив / данных нет', true); updatedAt.textContent = 'demo'; }
      }
    }
    drawFilters(); drawCards();
    if (adminState()) { $('#adminGate').hidden = false; renderAdminItems(); }
  }

  const panel = $('#syncPanel'), adminStatus = $('#adminStatus'), confirmBox = $('#confirm');
  const setAdminStatus = (text) => { adminStatus.textContent = text; };
  $('#syncOpen').addEventListener('click', () => { panel.classList.add('open'); drawConfig(); if (adminState()) { $('#adminGate').hidden = false; renderAdminItems(); } setAdminStatus('Выборы сохраняются на этом устройстве.'); });
  $('#syncClose').addEventListener('click', () => panel.classList.remove('open'));
  panel.addEventListener('click', (e) => { if (e.target === panel) panel.classList.remove('open'); });
  $('#showCount').addEventListener('click', () => panel.classList.remove('open'));
  $('#adminCategoryAdd').addEventListener('click', () => {
    const input = $('#adminNewCategory'), title = input?.value.trim();
    if (!title) return;
    catalog ||= { cats: [], items: [] };
    if ((catalog.cats || []).some((c) => c.t.toLowerCase() === title.toLowerCase())) { setAdminStatus('Такая категория уже есть.'); return; }
    const id = Math.max(0, ...(catalog.cats || []).map((c) => Number(c.id) || 0)) + 1;
    catalog.cats.push({ id, t: title }); persistCatalog(); renderAdminCategories(); $('#adminCategory').value = String(id); input.value = ''; setAdminStatus('Категория добавлена.');
  });
  $('#adminCategoryDelete').addEventListener('click', () => {
    const select = $('#adminCategory'), id = Number(select?.value || 0);
    if (!id) { setAdminStatus('Выберите категорию для удаления.'); return; }
    catalog.cats = (catalog.cats || []).filter((c) => Number(c.id) !== id);
    catalog.items = (catalog.items || []).map((item) => Number(item.c) === id ? { ...item, c: 0 } : item);
    persistCatalog(); renderAdminCategories(); renderAdminItems(); setAdminStatus('Категория удалена. Вещи сохранены без категории.');
  });
  $('#adminAdd').addEventListener('click', () => { if (adminState()) void addAdminItem(); });
  window.addEventListener('online', () => { setStatus('сеть восстановлена'); loadCatalog(); });
  window.addEventListener('offline', () => setStatus('офлайн / локальная копия', true));

  function titleMotion() {
    const logo = $('#logo'); if (!logo) return;
    if (logo.querySelector('.logo3d')) return;
    let down = false;
    const reset = () => {
      if (!down) return;
      down = false;
      logo.classList.remove('is-dragging');
      logo.style.setProperty('--logo-rx', '0deg');
      logo.style.setProperty('--logo-ry', '0deg');
      logo.style.setProperty('--logo-z', '0px');
      logo.style.filter = '';
    };
    const move = (e) => {
      if (!down) return;
      const r = logo.getBoundingClientRect();
      const x = Math.max(-1, Math.min(1, (e.clientX - r.left) / r.width - .5));
      const y = Math.max(-1, Math.min(1, (e.clientY - r.top) / r.height - .5));
      logo.style.setProperty('--logo-rx', `${(-y * 12).toFixed(2)}deg`);
      logo.style.setProperty('--logo-ry', `${(x * 17).toFixed(2)}deg`);
      logo.style.setProperty('--logo-z', '12px');
      logo.style.filter = `drop-shadow(${(x * 10).toFixed(1)}px ${(y * 7 + 6).toFixed(1)}px 8px #000)`;
    };
    logo.addEventListener('pointerdown', (e) => {
      down = true;
      logo.classList.add('is-dragging');
      e.preventDefault();
    });
    logo.addEventListener('pointermove', move);
    logo.addEventListener('pointerup', reset);
    logo.addEventListener('pointercancel', reset);
    logo.addEventListener('pointerleave', reset);
    setTimeout(() => {
      logo.classList.add('logo-ready');
      logo.style.setProperty('--logo-rx', '0deg');
      logo.style.setProperty('--logo-ry', '0deg');
      logo.style.setProperty('--logo-z', '0px');
    }, 1400);
  }

  function intro() {
    const curtain = $('#intro'); if (!curtain) return;
    const close = () => curtain.classList.add('exit');
    if (reduced) close(); else setTimeout(close, 2350);
  }

  $$('.tab').forEach((tab) => tab.addEventListener('click', () => { $$('.tab').forEach((x) => x.classList.remove('active')); tab.classList.add('active'); favOnly = tab.id === 'favTab'; drawCards(); }));
  titleMotion(); intro();

  function snow() {
    const canvas = $('#snow'), ctx = canvas.getContext('2d'); let flakes = [], width = 0, height = 0, wind = 0, targetWind = 0;
    const fit = () => { const d = Math.min(devicePixelRatio || 1, 2); width = innerWidth; height = innerHeight; canvas.width = width * d; canvas.height = height * d; canvas.style.width = width + 'px'; canvas.style.height = height + 'px'; ctx.setTransform(d,0,0,d,0,0); flakes = Array.from({ length: Math.max(80, Math.round(width / 8)) }, () => ({ x: Math.random()*width, y: Math.random()*height, r: Math.random()*1.6+.25, speed: Math.random()*.5+.18, depth: Math.random(), phase: Math.random()*6.28 })); };
    const loop = (t) => { if (document.hidden) return; ctx.clearRect(0,0,width,height); if (Math.random()<.0025) targetWind = (Math.random()-.5)*.7; wind += (targetWind-wind)*.003; for (const f of flakes) { f.y += f.speed * (.75 + f.depth); f.x += Math.sin(t*.00035+f.phase)*.12 + wind*(.25+f.depth); if (f.y > height+5) { f.y=-5; f.x=Math.random()*width; } if (f.x < -5) f.x=width+5; if (f.x > width+5) f.x=-5; const alpha=.11+f.depth*.4; ctx.beginPath(); ctx.fillStyle=`rgba(221,229,232,${alpha})`; ctx.arc(f.x,f.y,f.r*(.55+f.depth),0,Math.PI*2); ctx.fill(); } requestAnimationFrame(loop); };
    addEventListener('resize', fit); fit(); if (!reduced) requestAnimationFrame(loop);
  }
  snow(); loadCatalog();
})();





