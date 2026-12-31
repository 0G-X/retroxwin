/* RetroX Win — frontend application */
(function () {
  'use strict';

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  const { ICONS, icon } = window.RetroXUI;

  // ------------------------------------------------------------------ helpers
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function romRootsList(settings) {
    const s = settings || {};
    if (Array.isArray(s.rom_roots) && s.rom_roots.length) return s.rom_roots.slice();
    return s.rom_root ? [s.rom_root] : [];
  }
  function romRootsText(settings, sep) {
    return romRootsList(settings).join(sep || (state.lang === 'en' ? '; ' : '；'));
  }
  function resolveLang(pref) {
    if (pref === 'zh' || pref === 'en') return pref;
    const nav = String(navigator.language || navigator.userLanguage || 'zh').toLowerCase();
    return nav.indexOf('zh') === 0 ? 'zh' : 'en';
  }
  function t(zh, en) {
    return state.lang === 'en' ? (en == null ? zh : en) : zh;
  }
  function tf(zh, en, vars) {
    const s = state.lang === 'en' ? (en == null ? zh : en) : zh;
    return String(s).replace(/\{(\w+)\}/g, (m, k) => (vars && vars[k] != null ? vars[k] : m));
  }
  function fmtNum(n) { return Number(n || 0).toLocaleString(state.lang === 'en' ? 'en-US' : 'zh-CN'); }
  function fmtSize(bytes) {
    const b = Number(bytes || 0);
    if (b >= 1024 ** 4) return (b / 1024 ** 4).toFixed(2) + ' TB';
    if (b >= 1024 ** 3) return (b / 1024 ** 3).toFixed(b >= 10 * 1024 ** 3 ? 1 : 2) + ' GB';
    if (b >= 1024 ** 2) return (b / 1024 ** 2).toFixed(1) + ' MB';
    if (b >= 1024) return Math.round(b / 1024) + ' KB';
    return b + ' B';
  }
  function fmtDuration(sec) {
    sec = Number(sec || 0);
    if (sec < 60) return sec > 0 ? t('不足 1 分钟', 'less than 1 min') : t('0 分钟', '0 min');
    if (sec < 3600) return t(`${Math.floor(sec / 60)} 分钟`, `${Math.floor(sec / 60)} min`);
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
    if (state.lang === 'en') return h + ' h' + (m ? ' ' + m + ' min' : '');
    return h + ' 小时' + (m ? ' ' + m + ' 分' : '');
  }
  function fmtClock(sec) {
    sec = Math.max(0, Math.floor(Number(sec || 0)));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    const mm = String(m).padStart(2, '0'), ss = String(s).padStart(2, '0');
    return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
  }
  function fmtRelative(iso) {
    if (!iso) return '';
    const ts = new Date(iso).getTime();
    if (!ts) return '';
    const diff = Math.max(0, Date.now() - ts) / 1000;
    if (diff < 60) return t('刚刚', 'just now');
    if (diff < 3600) return t(`${Math.floor(diff / 60)} 分钟前`, `${Math.floor(diff / 60)} min ago`);
    if (diff < 86400) return t(`${Math.floor(diff / 3600)} 小时前`, `${Math.floor(diff / 3600)} h ago`);
    if (diff < 172800) return t('昨天', 'yesterday');
    if (diff < 86400 * 30) return t(`${Math.floor(diff / 86400)} 天前`, `${Math.floor(diff / 86400)} d ago`);
    const d = new Date(ts);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }
  function starsHtml(rating, cls) {
    const r = Math.max(0, Math.min(5, Number(rating || 0)));
    return `<span class="stars ${cls || ''}"><span class="bg">★★★★★</span><span class="fg" style="width:${(r / 5 * 100).toFixed(1)}%">★★★★★</span></span>`;
  }
  function platformIcon(iconName) {
    return ICONS[iconName] ? iconName : 'console';
  }
  function api(path, opts) {
    const o = Object.assign({ headers: {} }, opts || {});
    o.headers['X-Lang'] = state.lang;
    o.headers['X-RetroX'] = '1';
    if (o.body && typeof o.body !== 'string') {
      o.body = JSON.stringify(o.body);
      o.headers['Content-Type'] = 'application/json';
    }
    return fetch(path, o).then(async res => {
      let data = null;
      try { data = await res.json(); } catch (e) { data = null; }
      if (!res.ok && (!data || data.ok !== false)) {
        throw new Error((data && data.error) || tf('请求失败（{s}）', 'Request failed ({s})', { s: res.status }));
      }
      return data || {};
    });
  }
  function post(path, body) {
    return api(path, { method: 'POST', body: body || {} });
  }
  function qs(params) {
    const p = new URLSearchParams();
    Object.keys(params).forEach(k => { if (params[k] !== '' && params[k] != null) p.set(k, params[k]); });
    return p.toString();
  }
  function toast(message, type, duration) {
    const root = $('#toast-root');
    const el = document.createElement('div');
    el.className = 'toast ' + (type || 'info');
    const ic = type === 'success' ? 'check' : type === 'error' ? 'alert' : type === 'warn' ? 'alert' : 'info';
    el.innerHTML = `${icon(ic)}<div>${esc(message)}</div>`;
    root.appendChild(el);
    const ms = duration || (type === 'error' ? 6500 : 3400);
    setTimeout(() => { el.classList.add('leaving'); setTimeout(() => el.remove(), 240); }, ms);
  }

  // ------------------------------------------------------------------ static i18n
  const STATIC_I18N = window.RetroXUI.STATIC_I18N;
  function applyStaticI18n() {
    const en = state.lang === 'en';
    const pick = key => { const p = STATIC_I18N[key]; return p ? (en ? p[1] : p[0]) : null; };
    $$('[data-i18n]').forEach(el => { const v = pick(el.dataset.i18n); if (v != null) el.textContent = v; });
    $$('[data-i18n-html]').forEach(el => { const v = pick(el.dataset.i18nHtml); if (v != null) el.innerHTML = v; });
    $$('[data-i18n-title]').forEach(el => { const v = pick(el.dataset.i18nTitle); if (v != null) el.title = v; });
    $$('[data-i18n-aria]').forEach(el => { const v = pick(el.dataset.i18nAria); if (v != null) el.setAttribute('aria-label', v); });
    $$('[data-i18n-placeholder]').forEach(el => { const v = pick(el.dataset.i18nPlaceholder); if (v != null) el.placeholder = v; });
    document.documentElement.lang = en ? 'en' : 'zh-CN';
  }
  function currentLang() { return resolveLang((state.settings || {}).language || 'auto'); }
  function applyLanguage() {
    const next = currentLang();
    if (next === state.lang && state._langInit) return false;
    state.lang = next;
    state._langInit = true;
    applyStaticI18n();
    return true;
  }

  // ------------------------------------------------------------------ state
  const state = {
    view: 'home',
    lang: resolveLang('auto'),
    home: null,
    settings: {},
    covers: { status: null, timer: null, lastOk: 0, lastDone: 0, wasRunning: false, refreshing: false },
    renameEditing: false,
    platforms: [],
    platformMap: {},
    app: { name: 'RetroX Win', version: '1.0.8', platform: 'windows' },
    wizard: null,
    gpStack: [],
    confirmReturn: null,
    confirmReturnFocusKey: '',
    modalSaves: null,
    modalSavesLoading: false,
    backups: null,
    backupBusy: false,
    update: null,
    updateChecking: false,
    updatePrompted: false,
    diag: null,
    diagBusy: false,
    dialogConfirm: null,
    stats: {},
    heroIndex: 0,
    heroPaused: false,
    heroTimer: null,
    showAllPlatforms: false,
    library: {
      mode: 'library', platform: '', collection: '', q: '', sort: 'default',
      year: '', genre: '', played: '', hasSave: '', hasCover: '', hidden: false,
      selectMode: false, selected: new Set(), filters: null,
      page: 1, pageSize: 48, items: [], total: 0, hasMore: false, loading: false,
      collections: [], platformInfo: null, viewMode: 'grid', token: 0
    },
    metaEditing: false,
    modalGameId: null,
    modalDetail: null,
    modalCore: null,
    modalVideo: false,
    session: null,
    overlayVisible: false,
    overlayRenderedId: null,
    launching: false,
    lastHandledSession: null,
    pollingSession: false,
    scan: { running: false, phase: 'idle', done: 0, total: 0, message: '', summary: null, error: null },
    scanOverlayVisible: false,
    scanPollTimer: null,
    scanWasRunning: false,
    cores: null,
    corePollTimer: null,
    coresWereDownloading: false,
    searchTimer: null,
    searchToken: 0,
    libSearchTimer: null,
    sentinelObserver: null,
    gp: {
      connected: false, padId: '', active: false, focusEl: null, opener: null,
      scopeKey: '', prevButtons: [], repeatDir: '', nextRepeatAt: 0,
      pendingDefault: false, helpVisible: false, focusKey: ''
    }
  };

  // ------------------------------------------------------------------ icons/html builders
  function coverHtml(item) {
    const pc = item.platform_color || '#8b5cf6';
    const pc2 = item.platform_color2 || '#1e1b4b';
    const url = item.cover_url || '';
    const blur = url ? `<div class="cover-blur" style="background-image:url('${esc(url)}')"></div>` : '';
    const img = url ? `<img loading="lazy" decoding="async" src="${esc(url)}" alt="" onerror="this.closest('.cover').classList.add('no-img')">` : '';
    const fallback = `<div class="cover-fallback" style="--pc1:${pc};--pc2:${pc2}"><b>${esc(item.platform_short || 'GAME')}</b><span>${esc(item.title)}</span></div>`;
    const tags = (item.tags || []).slice(0, 2).map(t => `<span class="tag">${esc(t)}</span>`).join('');
    return `<div class="cover ${url ? '' : 'no-img'}">
      ${blur}${fallback}${img}
      <span class="badge platform" style="--pc:${pc}"><span class="bdot"></span>${esc(item.platform_short)}</span>
      <button class="fav-btn ${item.favorite ? 'active' : ''}" data-action="favorite" data-id="${item.id}" title="${item.favorite ? t('取消收藏', 'Remove from favorites') : t('加入收藏', 'Add to favorites')}" aria-label="${t('收藏', 'Favorite')}">${icon('heart')}</button>
      <div class="cover-hover"><button class="play-orb" data-action="play" data-id="${item.id}" title="${t('立即开始', 'Play now')}" aria-label="${t('开始游戏', 'Start game')}">${icon('play')}</button></div>
      <div class="cover-tags">${tags}</div>
    </div>`;
  }

  function gameCardHtml(item) {
    const meta = [];
    if (item.year) meta.push(`<span class="year">${item.year}</span>`);
    meta.push(`<span class="m-plat" style="--pc:${item.platform_color}">${esc(item.platform_short)}</span>`);
    if (item.rating) meta.push(`<span class="rating">${icon('starFill')}${Number(item.rating).toFixed(1)}</span>`);
    const L = state.library;
    const selecting = L.selectMode;
    const selected = selecting && L.selected.has(Number(item.id));
    return `<article class="game-card ${selecting ? 'selectable' : ''} ${selected ? 'selected' : ''}" data-id="${item.id}" tabindex="0" role="button" aria-label="${esc(item.title)}">
      ${coverHtml(item)}
      ${selecting ? `<span class="card-check ${selected ? 'checked' : ''}">${selected ? icon('check') : ''}</span>` : ''}
      ${item.disc_count > 1 ? `<span class="card-disc-badge" title="${tf('多碟游戏：{n} 张碟片', 'Multi-disc: {n} discs', { n: item.disc_count })}">${icon('disc')}${item.disc_count}</span>` : ''}
      <div class="card-info">
        <h3 class="card-title">${esc(item.title)}</h3>
        <div class="card-meta">${meta.join('<span class="dot"></span>')}</div>
        ${item.hidden ? `<button class="btn ghost sm unhide-btn" data-action="unhide" data-id="${item.id}">${icon('check')}${t('恢复显示', 'Unhide')}</button>` : ''}
      </div>
    </article>`;
  }

  function rowCoverHtml(item) {
    const pc = item.platform_color || '#8b5cf6', pc2 = item.platform_color2 || '#1e1b4b';
    const url = item.cover_url || '';
    return `<div class="row-cover ${url ? '' : 'no-img'}" style="--pc1:${pc};--pc2:${pc2}">
      ${url ? `<div class="cover-blur" style="background-image:url('${esc(url)}')"></div><img loading="lazy" src="${esc(url)}" alt="" onerror="this.closest('.row-cover').classList.add('no-img')">` : `<div class="row-fb">${esc(item.platform_short || 'G')}</div>`}
    </div>`;
  }

  function gameRowHtml(item) {
    const tags = [];
    if (item.collection) tags.push(`<span class="tag solid">${esc(item.collection)}</span>`);
    if (item.subcategory) tags.push(`<span class="tag solid">${esc(item.subcategory)}</span>`);
    (item.tags || []).slice(0, 2).forEach(t => tags.push(`<span class="tag">${esc(t)}</span>`));
    const L = state.library;
    const selecting = L.selectMode;
    const selected = selecting && L.selected.has(Number(item.id));
    return `<div class="game-row ${selecting ? 'selectable' : ''} ${selected ? 'selected' : ''}" data-id="${item.id}" tabindex="0" role="button" aria-label="${esc(item.title)}">
      ${selecting ? `<span class="card-check row-check ${selected ? 'checked' : ''}">${selected ? icon('check') : ''}</span>` : ''}
      ${rowCoverHtml(item)}
      <div class="row-main">
        <div class="row-title">${esc(item.title)}</div>
        <div class="row-sub">${esc(item.subtitle || item.filename)}</div>
      </div>
      <div class="row-tags">${tags.join('')}</div>
      <div class="row-meta">
        <span style="color:${item.platform_color};font-weight:600">${esc(item.platform_short)}</span>
        ${item.year ? `<span>${item.year}</span>` : ''}
        ${item.rating ? `<span class="rating">${icon('starFill')}${Number(item.rating).toFixed(1)}</span>` : ''}
        <span>${fmtSize(item.size)}</span>
      </div>
      <div class="row-actions">
        ${item.hidden ? `<button class="btn ghost sm unhide-btn" data-action="unhide" data-id="${item.id}">${icon('check')}${t('恢复显示', 'Unhide')}</button>` : ''}
        <button class="icon-btn ${item.favorite ? 'active' : ''} fav-btn-row" data-action="favorite" data-id="${item.id}" title="${item.favorite ? t('取消收藏', 'Remove from favorites') : t('加入收藏', 'Add to favorites')}">${icon('heart')}</button>
        <button class="row-play" data-action="play" data-id="${item.id}" title="${t('开始游戏', 'Start game')}">${icon('play')}</button>
      </div>
    </div>`;
  }

  function sectionHead(title, count, sub, actionsHtml) {
    return `<div class="section-head">
      <div>
        <h2 class="section-title"><span class="bar"></span>${esc(title)}${count != null ? `<span class="count">${esc(count)}</span>` : ''}</h2>
        ${sub ? `<div class="section-sub">${esc(sub)}</div>` : ''}
      </div>
      ${actionsHtml ? `<div class="section-actions">${actionsHtml}</div>` : ''}
    </div>`;
  }

  function emptyState(opts) {
    return `<div class="empty-state">
      <div class="empty-ic">${icon(opts.icon || 'gamepad')}</div>
      <div class="empty-title">${esc(opts.title || t('这里空空如也', 'Nothing here yet'))}</div>
      <div class="empty-desc">${esc(opts.desc || '')}</div>
      ${opts.actions ? `<div class="empty-actions">${opts.actions}</div>` : ''}
    </div>`;
  }

  // ------------------------------------------------------------------ theme & shell
  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme || 'violet';
  }
  function isWinPlatform() {
    return ((state.app && state.app.platform) || 'windows') === 'windows';
  }
  function resolveAppearance() {
    const a = (state.settings && state.settings.appearance) || 'dark';
    if (a === 'auto') {
      try { return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'; } catch (e) { return 'dark'; }
    }
    return a === 'light' ? 'light' : 'dark';
  }
  function applyAppearance() {
    const eff = resolveAppearance();
    document.documentElement.dataset.appearance = eff;
    document.documentElement.style.colorScheme = eff === 'light' ? 'light' : 'dark';
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.setAttribute('content', eff === 'light' ? 'light' : 'dark');
  }
  function updateSidebar() {
    const st = state.stats || {};
    $('#nav-count-all').textContent = st.total != null ? fmtNum(st.total) : '—';
    $('#nav-count-recent').textContent = st.played ? fmtNum(st.played) : '';
    $('#nav-count-fav').textContent = st.favorites ? fmtNum(st.favorites) : '';
    $('#nav-count-cores').textContent = st.cores_total ? `${st.cores_installed || 0}/${st.cores_total}` : '';
    $('#side-total').textContent = st.total != null ? fmtNum(st.total) : '—';
    $('#side-cores').textContent = st.cores_total ? `${st.cores_installed || 0} / ${st.cores_total}` : '—';
    const romList = romRootsList(state.settings);
    const rom = romList.length
      ? (romList.length > 1 ? `${romList[0]} +${romList.length - 1}` : romList[0])
      : t('未设置 ROM 目录', 'No ROM folder set');
    const el = $('#side-rom');
    el.textContent = rom;
    el.title = romList.length ? romList.join('\n') : rom;
    $('#side-version').textContent = 'v' + (state.app.version || '1.0.8');
    const scanning = state.scan && state.scan.running;
    $('#btn-scan-top').classList.toggle('spinning', !!scanning);
    $('#btn-scan-top').disabled = !!scanning;
  }
  function setNavActive(view) {
    $$('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.nav === view));
  }
  const VIEW_META = {
    home: ['RETRO GAME STATION', ['首页', 'Home']],
    library: ['GAME LIBRARY', ['游戏库', 'Library']],
    recent: ['CONTINUE PLAYING', ['最近游玩', 'Recently Played']],
    favorites: ['YOUR COLLECTION', ['我的收藏', 'Favorites']],
    cores: ['EMULATOR CORES', ['模拟器核心', 'Emulator Cores']],
    settings: ['PREFERENCES', ['设置', 'Settings']]
  };
  function setTopbar(view, titleOverride) {
    const meta = VIEW_META[view] || VIEW_META.home;
    $('#page-eyebrow').textContent = meta[0];
    $('#page-title').textContent = titleOverride || t(meta[1][0], meta[1][1]);
  }

  // ------------------------------------------------------------------ home
  async function loadHome(initial, retried) {
    try {
      const reqLang = state.lang;
      const h = await api('/api/home');
      state.home = h;
      state.settings = h.settings || {};
      state.stats = h.stats || {};
      state.app = h.app || state.app;
      state.platforms = h.platforms || [];
      state.platformMap = {};
      state.platforms.forEach(p => { state.platformMap[p.id] = p; });
      state.scan = h.scan || state.scan;
      if (h.covers) { state.covers.status = h.covers; if (h.covers.running) startCoversPolling(); }
      applyTheme(state.settings.theme);
      applyAppearance();
      applyLanguage();
      if (state.lang !== reqLang && !retried) {
        // 已保存的语言设置与系统语言不同：按正确语言重新拉取一次数据
        return loadHome(initial, true);
      }
      updateSidebar();
      if (state.view === 'home') renderHome();
      if (initial) {
        if (h.scan && h.scan.running && !shouldDeferScanOverlay()) showScanOverlay();
        else if (h.scan && h.scan.error) { /* leave error for settings */ }
      }
    } catch (e) {
      if (state.view === 'home') {
        $('#view-home').innerHTML = emptyState({
          icon: 'alert', title: t('无法连接到本地服务', 'Cannot connect to local service'),
          desc: t('请确认 RetroX Win 后端正在运行，然后重试。错误：', 'Make sure the RetroX Win backend is running, then try again. Error: ') + e.message,
          actions: `<button class="btn primary" onclick="location.reload()">${icon('refresh')}${t('重新加载', 'Reload')}</button>`
        });
      }
    }
  }

  function heroHtml(item, idx) {
    const total = state.home.hero.length;
    const dots = state.home.hero.map((_, i) => `<button class="hero-dot ${i === idx ? 'active' : ''}" data-hero-index="${i}" aria-label="${tf('第 {n} 个推荐', 'Featured item {n}', { n: i + 1 })}"></button>`).join('');
    const url = item.cover_url || '';
    const coreOk = !!item.core_installed;
    return `<div class="hero" id="hero">
      <div class="hero-backdrop" style="${url ? `background-image:url('${esc(url)}')` : ''}"></div>
      <div class="hero-shade"></div>
      <div class="hero-inner">
        <div class="hero-copy">
          <div class="hero-badges">
            <span class="badge platform" style="--pc:${item.platform_color}"><span class="bdot"></span>${esc(item.platform_name)}</span>
            ${item.year ? `<span class="badge soft">${item.year}</span>` : ''}
            ${item.genre ? `<span class="badge soft">${esc(item.genre)}</span>` : ''}
            ${item.collection ? `<span class="badge accent">${esc(item.collection)}</span>` : ''}
          </div>
          <h2 class="hero-title">${esc(item.title)}</h2>
          <div class="hero-meta">
            <span class="score">★ ${Number(item.rating || 0).toFixed(1)}</span>
            ${item.developer ? `<span class="sep"></span><span>${esc(item.developer)}</span>` : ''}
            ${item.players ? `<span class="sep"></span><span>${esc(item.players)} ${t('人', 'players')}</span>` : ''}
            <span class="sep"></span><span>${esc(item.core_name || '')}</span>
          </div>
          <p class="hero-desc">${esc(item.description || t('本地收藏库收录的经典作品，点击即可开始游玩。', 'A classic from your local library. Click to start playing.'))}</p>
          <div class="hero-actions">
            <button class="btn primary lg" data-action="play" data-id="${item.id}">${icon('play')}${t('开始游戏', 'Start Game')}</button>
            <button class="btn ghost lg" data-action="detail" data-id="${item.id}">${t('查看详情', 'View Details')}</button>
            <button class="icon-btn ${item.favorite ? 'active' : ''}" data-action="favorite" data-id="${item.id}" title="${item.favorite ? t('取消收藏', 'Remove from favorites') : t('收藏', 'Favorite')}">${icon('heart')}</button>
          </div>
          <div class="hero-dots">${dots}</div>
        </div>
        <div class="hero-art">
          <div class="hero-cover ${url ? '' : 'no-img'}" style="--pc1:${item.platform_color};--pc2:${item.platform_color2};${url ? `background-image:url('${esc(url)}')` : ''}">
            ${url ? `<div class="cover-blur" style="background-image:url('${esc(url)}')"></div><img src="${esc(url)}" alt="" onerror="this.closest('.hero-cover').classList.add('no-img')">` : `<div class="hero-fallback"><b>${esc(item.platform_short)}</b><span>${esc(item.title)}</span></div>`}
          </div>
          <div class="hero-float fl-core"><span class="${coreOk ? 'dot-ok' : 'dot-warn'}"></span>${coreOk ? t('核心已就绪', 'Core ready') : t('核心待安装', 'Core missing')} · <b>${esc(item.core_name || '')}</b></div>
          <div class="hero-float fl-rate"><span class="score-num">★ ${Number(item.rating || 0).toFixed(1)}</span><span>${t('编辑推荐', "Editor's Pick")}</span></div>
        </div>
      </div>
    </div>`;
  }

  function renderHero() {
    const heroEl = $('#hero');
    if (!heroEl || !state.home || !state.home.hero.length) return;
    const idx = state.heroIndex % state.home.hero.length;
    heroEl.outerHTML = heroHtml(state.home.hero[idx], idx);
    gpAfterRender();
  }

  function startHeroRotation() {
    clearInterval(state.heroTimer);
    state.heroTimer = null;
    const list = (state.home && state.home.hero) || [];
    if (list.length <= 1) return;
    state.heroTimer = setInterval(() => {
      if (state.view !== 'home' || state.heroPaused || state.modalGameId || state.overlayVisible) return;
      state.heroIndex = (state.heroIndex + 1) % list.length;
      renderHero();
    }, 8000);
  }

  function renderHome() {
    const view = $('#view-home');
    const h = state.home;
    if (!h) return;
    const stats = h.stats || {};
    if (!h.hero || !h.hero.length) {
      if (h.scan && h.scan.running) {
        view.innerHTML = `<div class="hero skeleton-hero"><div class="modal-loading"><span class="spinner"></span><span>${t('正在扫描本地游戏库…', 'Scanning your local game library…')}</span></div></div>`;
      } else {
        view.innerHTML = emptyState({
          icon: 'folder', title: t('游戏库还是空的', 'Your library is empty'),
          desc: t('请确认 ROM 根目录设置正确，然后点击重新扫描。RetroX Win 会自动识别平台、封面与中文名称。', 'Make sure the ROM root folder is set correctly, then rescan. RetroX Win automatically detects platforms, covers and titles.'),
          actions: `<button class="btn primary" data-action="go-settings">${icon('settings')}${t('前往设置', 'Open Settings')}</button><button class="btn ghost" data-action="rescan">${icon('refresh')}${t('重新扫描', 'Rescan')}</button>`
        });
      }
      return;
    }
    if (state.heroIndex >= h.hero.length) state.heroIndex = 0;
    const hero = heroHtml(h.hero[state.heroIndex], state.heroIndex);

    const statCards = [
      { ic: 'library', val: fmtNum(stats.total), label: t('可玩游戏总数', 'Playable games') },
      { ic: 'console', val: fmtNum(stats.platforms), label: t('收录游戏平台', 'Platforms') },
      { ic: 'cpu', val: `${stats.cores_installed || 0} / ${stats.cores_total || 0}`, label: t('模拟核心已就绪', 'Cores ready') },
      { ic: 'clock', val: fmtDuration(stats.total_play_sec), label: t('累计游玩时长', 'Total play time') }
    ].map(s => `<div class="stat-card"><div class="stat-ic">${icon(s.ic)}</div><div><div class="stat-val">${esc(s.val)}</div><div class="stat-label">${esc(s.label)}</div></div></div>`).join('');

    let continueHtml = '';
    if (h.recent && h.recent.length) {
      const recentShown = h.recent.slice(0, 6);
      const cards = recentShown.map(item => {
        const url = item.cover_url || '';
        return `<div class="continue-card ${url ? '' : 'no-img'}" data-id="${item.id}" data-action="detail" style="--pc1:${item.platform_color};--pc2:${item.platform_color2}">
          ${url ? `<div class="cc-bg" style="background-image:url('${esc(url)}')"></div><img loading="lazy" src="${esc(url)}" alt="" onerror="this.closest('.continue-card').classList.add('no-img')">` : `<div class="cc-fallback">${esc(item.platform_short)}</div>`}
          <span class="badge platform cc-badge" style="--pc:${item.platform_color}"><span class="bdot"></span>${esc(item.platform_short)}</span>
          <div class="cc-info">
            <div class="cc-title">${esc(item.title)}</div>
            <div class="cc-sub"><span>${esc(fmtRelative(item.last_played))}</span><span>·</span><span>${tf('已玩 {n} 次', 'Played {n}×', { n: item.play_count || 1 })}</span></div>
          </div>
          <button class="cc-play" data-action="play" data-id="${item.id}" title="${t('继续游玩', 'Continue')}">${icon('play')}</button>
        </div>`;
      }).join('');
      continueHtml = `<section class="section section-top">
        ${sectionHead(t('最近玩过', 'Recently Played'), tf('{n} 款', '{n} games', { n: recentShown.length }), t('从上次离开的地方继续', 'Pick up where you left off'), `<button class="link-btn" data-action="go-recent">${t('全部记录', 'All history')} ${icon('arrowRight')}</button>`)}
        <div class="continue-row">${cards}</div>
      </section>`;
    }

    const allPlatforms = h.platforms || [];
    const shownPlatforms = state.showAllPlatforms ? allPlatforms : allPlatforms.slice(0, 12);
    const platformCards = shownPlatforms.map(p => `<button class="platform-card" data-platform="${p.id}" style="--pc:${p.color}">
      <div class="pc-top">
        <span class="pc-icon">${icon(platformIcon(p.icon))}</span>
        <span class="pc-short">${esc(p.short)}</span>
      </div>
      <div class="pc-bottom">
        <div class="pc-name">${esc(p.name)}</div>
        <div class="pc-meta">
          <span>${tf('{n} 款游戏', '{n} games', { n: fmtNum(p.count) })}</span><span class="dot"></span>
          <span class="pc-status ${p.core_installed ? '' : 'off'}"><i></i>${p.core_installed ? t('已就绪', 'Ready') : t('待安装', 'Not installed')}</span>
        </div>
      </div>
    </button>`).join('');
    const platformToggle = allPlatforms.length > 12 ? `<div class="more-platforms"><button class="btn ghost sm" data-action="toggle-platforms">${state.showAllPlatforms ? t('收起平台', 'Show fewer platforms') : tf('展开全部 {n} 个平台', 'Show all {n} platforms', { n: allPlatforms.length })}${icon(state.showAllPlatforms ? 'chevronDown' : 'chevronRight')}</button></div>` : '';
    const platformHtml = `<section class="section">
      ${sectionHead(t('按游戏机分类', 'Browse by Platform'), tf('{n} 个平台', '{n} platforms', { n: allPlatforms.length }), t('选择一台主机，回到属于它的黄金年代', 'Pick a console and return to its golden age'), `<button class="link-btn" data-action="go-library">${t('浏览全部游戏', 'Browse all games')} ${icon('arrowRight')}</button>`)}
      <div class="platforms-grid">${platformCards}${platformToggle}</div>
    </section>`;

    let favHtml = '';
    if (h.favorites && h.favorites.length) {
      favHtml = `<section class="section">
        ${sectionHead(t('我的收藏', 'My Favorites'), tf('{n} 款', '{n} games', { n: h.favorites.length }), t('你标记为珍藏的游戏', 'Games you marked as favorites'), `<button class="link-btn" data-action="go-favorites">${t('查看全部', 'View all')} ${icon('arrowRight')}</button>`)}
        <div class="games-grid">${h.favorites.slice(0, 6).map(gameCardHtml).join('')}</div>
      </section>`;
    }

    const featuredHtml = `<section class="section">
      ${sectionHead(t('高分精选', 'Top Rated'), t('编辑推荐', "Editor's Picks"), t('来自本地资料库的高评分经典', 'Highly rated classics from your local library'), `<button class="link-btn" data-action="go-library">${t('更多游戏', 'More games')} ${icon('arrowRight')}</button>`)}
      <div class="games-grid">${(h.featured || []).map(gameCardHtml).join('')}</div>
    </section>`;

    view.innerHTML = `${continueHtml}
      ${hero}
      <div class="stats-strip">${statCards}</div>
      ${platformHtml}
      ${favHtml}
      ${featuredHtml}
      <div class="home-foot">
        <span>${tf('本地游戏库 · {n} 款可玩游戏 · {sz}', 'Local library · {n} playable games · {sz}', { n: fmtNum(stats.total), sz: fmtSize(stats.total_size) })}</span>
        <span>${t('ROM 目录：', 'ROM folders: ')}${esc(romRootsText(state.settings) || t('未设置', 'Not set'))}</span>
        <span>RetroX Win v${esc(state.app.version || '1.0.1')} · ${t('libretro 内核驱动', 'libretro core powered')}</span>
      </div>`;
    startHeroRotation();
    gpAfterRender();
  }

  // ------------------------------------------------------------------ favorites
  function locateItem(id) {
    id = Number(id);
    const pools = [];
    if (state.home) {
      ['hero', 'recent', 'favorites', 'featured'].forEach(k => { if (Array.isArray(state.home[k])) pools.push(state.home[k]); });
    }
    pools.push(state.library.items);
    if (state.modalDetail) pools.push([state.modalDetail]);
    for (const pool of pools) {
      const found = pool.find(x => Number(x.id) === id);
      if (found) return found;
    }
    return null;
  }

  async function toggleFavorite(id) {
    id = Number(id);
    const item = locateItem(id);
    const current = item ? !!item.favorite : false;
    const next = !current;
    try {
      const res = await post('/api/favorite', { id, favorite: next });
      if (!res.ok) { toast(res.error || t('操作失败', 'Operation failed'), 'error'); return; }
      const update = (it) => { if (it && Number(it.id) === id) it.favorite = next; };
      if (state.home) ['hero', 'recent', 'favorites', 'featured'].forEach(k => { if (Array.isArray(state.home[k])) state.home[k].forEach(update); });
      state.library.items.forEach(update);
      if (state.modalDetail && Number(state.modalDetail.id) === id) state.modalDetail.favorite = next;
      state.stats.favorites = Math.max(0, (state.stats.favorites || 0) + (next ? 1 : -1));
      updateFavoriteDom(id, next);
      updateSidebar();
      toast(next ? t('已加入收藏', 'Added to favorites') : t('已取消收藏', 'Removed from favorites'), next ? 'success' : 'info', 1800);
      if (state.view === 'favorites' && !next) setTimeout(() => loadGames(true), 260);
      if (state.view === 'home' && state.home && next) {
        // keep the home favorites section in sync on next visit
      }
    } catch (e) {
      toast(t('操作失败：', 'Operation failed: ') + e.message, 'error');
    }
  }

  function updateFavoriteDom(id, fav) {
    $$(`.fav-btn[data-id="${id}"], .fav-btn-row[data-id="${id}"]`).forEach(b => {
      b.classList.toggle('active', fav);
      b.title = fav ? t('取消收藏', 'Remove from favorites') : t('加入收藏', 'Add to favorites');
    });
    $$(`.hero-actions [data-action="favorite"][data-id="${id}"]`).forEach(b => b.classList.toggle('active', fav));
    const mf = $('#detail-fav');
    if (mf && state.modalDetail && Number(state.modalDetail.id) === Number(id)) {
      mf.classList.toggle('active', fav);
      mf.innerHTML = `${icon(fav ? 'heartFill' : 'heart')}${fav ? t('已收藏', 'Favorited') : t('收藏', 'Favorite')}`;
    }
  }

  // ------------------------------------------------------------------ library
  const LIB_VIEWS = ['library', 'recent', 'favorites'];
  function isLibraryView() { return LIB_VIEWS.includes(state.view); }
  function effectiveSort() {
    const L = state.library;
    if (L.mode === 'recent' && L.sort === 'default') return 'recent';
    return L.sort;
  }
  function libraryHash() {
    const L = state.library;
    if (L.mode !== 'library') return '#/library';
    const q = qs({
      platform: L.platform, collection: L.collection, q: L.q,
      sort: L.sort === 'default' ? '' : L.sort,
      year: L.year, genre: L.genre, played: L.played, has_save: L.hasSave,
      has_cover: L.hasCover, hidden: L.hidden ? '1' : ''
    });
    return '#/library' + (q ? '?' + q : '');
  }
  function updateLibraryHash() {
    const L = state.library;
    if (L.mode !== 'library') return;
    const h = libraryHash();
    if (location.hash !== h) history.replaceState(null, '', h);
  }

  function initLibraryFromRoute(params) {
    const L = state.library;
    const view = state.view;
    L.mode = view === 'recent' ? 'recent' : view === 'favorites' ? 'favorites' : 'library';
    if (L.mode === 'library') {
      L.platform = params.get('platform') || '';
      if (!state.platformMap[L.platform]) L.platform = '';
      L.collection = params.get('collection') || '';
      L.q = params.get('q') || '';
      L.sort = params.get('sort') || 'default';
      L.year = params.get('year') || '';
      L.genre = params.get('genre') || '';
      L.played = params.get('played') || '';
      L.hasSave = params.get('has_save') || '';
      L.hasCover = params.get('has_cover') || '';
      L.hidden = params.get('hidden') === '1';
      $('#global-search').value = L.q;
    } else {
      L.platform = '';
      L.collection = '';
      L.q = '';
      L.sort = 'default';
      L.year = ''; L.genre = ''; L.played = ''; L.hasSave = ''; L.hasCover = ''; L.hidden = false;
      $('#global-search').value = '';
    }
    L.page = 1; L.items = []; L.total = 0; L.hasMore = false; L.collections = []; L.platformInfo = null;
    L.selectMode = false; L.selected = new Set();
    hideSearchDrop();
  }

  function renderLibraryShell() {
    $('#view-library').innerHTML = `
      <div class="lib-head" id="lib-head"></div>
      <div id="games-grid" class="games-grid"></div>
      <div id="lib-sentinel" class="lib-sentinel"></div>`;
    if (state.sentinelObserver) state.sentinelObserver.disconnect();
    state.sentinelObserver = new IntersectionObserver(entries => {
      entries.forEach(en => {
        if (en.isIntersecting && isLibraryView() && state.library.hasMore && !state.library.loading) {
          loadGames(false);
        }
      });
    }, { rootMargin: '600px 0px' });
    state.sentinelObserver.observe($('#lib-sentinel'));
  }

  function renderLibraryHead() {
    const L = state.library;
    const head = $('#lib-head');
    if (!head) return;
    const mode = L.mode;
    let title = t('全部游戏', 'All Games');
    let sub = tf('共 <b>{n}</b> 款游戏', '<b>{n}</b> games', { n: fmtNum(L.total) });
    let platMark = '';
    if (mode === 'recent') { title = t('最近游玩', 'Recently Played'); sub = tf('共 <b>{n}</b> 条最近游玩记录', '<b>{n}</b> recently played entries', { n: fmtNum(L.total) }); }
    else if (mode === 'favorites') { title = t('我的收藏', 'My Favorites'); sub = tf('共 <b>{n}</b> 款珍藏游戏', '<b>{n}</b> favorite games', { n: fmtNum(L.total) }); }
    else if (L.platform && state.platformMap[L.platform]) {
      const p = state.platformMap[L.platform];
      title = p.name;
      platMark = `<span class="plat-mark" style="--pc:${p.color}">${icon(platformIcon(p.icon))}</span>`;
      sub = tf('共 <b>{n}</b> 款游戏 · {brand} · {desc}', '<b>{n}</b> games · {brand} · {desc}', { n: fmtNum(L.total), brand: esc(p.brand), desc: esc(p.desc) });
    } else if (L.q) {
      sub = tf('搜索 “{q}” · 找到 <b>{n}</b> 款游戏', 'Search “{q}” · <b>{n}</b> games found', { q: esc(L.q), n: fmtNum(L.total) });
    } else {
      sub = tf('共 <b>{n}</b> 款可玩游戏，覆盖 {m} 个平台', '<b>{n}</b> playable games across {m} platforms', { n: fmtNum(L.total), m: state.platforms.length });
    }
    if (mode === 'library' && L.hidden) {
      title = t('已隐藏的游戏', 'Hidden Games');
      sub = tf('共 <b>{n}</b> 款隐藏游戏，可在这里恢复显示', '<b>{n}</b> hidden games. Restore them here.', { n: fmtNum(L.total) });
    }

    // platform chips
    const platformChips = [`<button class="chip ${!L.platform ? 'active' : ''}" data-filter-platform="">${t('全部平台', 'All Platforms')}</button>`]
      .concat(state.platforms.map(p => `<button class="chip ${L.platform === p.id ? 'active' : ''}" data-filter-platform="${p.id}" style="--pc:${p.color}"><span class="cdot"></span>${esc(p.short)}<span class="cnt">${fmtNum(p.count)}</span></button>`)).join('');

    // collection chips
    let collectionsHtml = '';
    if (L.platform && L.collections && L.collections.length > 1) {
      collectionsHtml = `<div class="chips-row collections-row"><span class="collections-label">${t('合集', 'Collections')}</span>
        <button class="chip ${!L.collection ? 'active' : ''}" data-filter-collection="">${t('全部', 'All')}</button>
        ${L.collections.map(c => `<button class="chip ${L.collection === c.name ? 'active' : ''}" data-filter-collection="${esc(c.name)}">${esc(c.name)}<span class="cnt">${fmtNum(c.count)}</span></button>`).join('')}
      </div>`;
    }

    // active search chip
    let activeHtml = '';
    if (L.q) {
      activeHtml = `<div class="chips-row"><span class="collections-label">${t('搜索', 'Search')}</span><button class="chip active" data-clear-q>“${esc(L.q)}”<span class="chip-x">×</span></button></div>`;
    }

    const sortOptions = mode === 'recent'
      ? [['default', t('最近游玩', 'Recently played')], ['title', t('名称排序', 'Name')], ['rating', t('评分最高', 'Top rated')], ['year', t('发行年份', 'Release year')], ['size', t('文件大小', 'File size')]]
      : [['default', t('默认排序', 'Default')], ['title', t('名称排序', 'Name')], ['rating', t('评分最高', 'Top rated')], ['year', t('发行年份', 'Release year')], ['size', t('文件大小', 'File size')], ['plays', t('游玩次数', 'Play count')]];
    const sortSel = `<div class="select-wrap"><select id="lib-sort" aria-label="${t('排序方式', 'Sort by')}">${sortOptions.map(o => `<option value="${o[0]}" ${L.sort === o[0] ? 'selected' : ''}>${o[1]}</option>`).join('')}</select></div>`;
    const toggle = `<div class="view-toggle" role="group" aria-label="${t('视图切换', 'Switch view')}">
      <button class="${L.viewMode === 'grid' ? 'active' : ''}" data-view-mode="grid" title="${t('封面网格', 'Cover grid')}">${icon('grid')}</button>
      <button class="${L.viewMode === 'list' ? 'active' : ''}" data-view-mode="list" title="${t('列表视图', 'List view')}">${icon('list')}</button>
    </div>`;

    const F = L.filters || {};
    const years = F.years || [];
    const genres = F.genres || [];
    const activeFilterCount = [L.year, L.genre, L.played, L.hasSave, L.hasCover].filter(Boolean).length + (L.hidden ? 1 : 0);
    const yearOpts = `<option value="">${t('全部年份', 'Any year')}</option>` +
      years.map(y => `<option value="${y}" ${String(L.year) === String(y) ? 'selected' : ''}>${y}</option>`).join('') +
      `<option value="none" ${L.year === 'none' ? 'selected' : ''}>${t('未知年份', 'Unknown year')}</option>`;
    const genreOpts = `<option value="">${t('全部类型', 'Any genre')}</option>` +
      genres.map(g => `<option value="${esc(g)}" ${L.genre === g ? 'selected' : ''}>${esc(g)}</option>`).join('');
    const filterRow = `<div class="lib-filters" id="lib-filters">
      <div class="select-wrap sm"><select id="lib-filter-year" class="mini-select" aria-label="${t('按年份筛选', 'Filter by year')}">${yearOpts}</select></div>
      <div class="select-wrap sm"><select id="lib-filter-genre" class="mini-select" aria-label="${t('按类型筛选', 'Filter by genre')}">${genreOpts}</select></div>
      <div class="select-wrap sm"><select id="lib-filter-status" class="mini-select" aria-label="${t('按状态筛选', 'Filter by status')}">
        <option value="">${t('全部状态', 'Any status')}</option>
        <option value="played" ${L.played === '1' ? 'selected' : ''}>${t('已玩过', 'Played')}</option>
        <option value="unplayed" ${L.played === '0' ? 'selected' : ''}>${t('未玩过', 'Unplayed')}</option>
        <option value="saved" ${L.hasSave === '1' ? 'selected' : ''}>${t('有存档', 'Has saves')}</option>
        <option value="nosave" ${L.hasSave === '0' ? 'selected' : ''}>${t('无存档', 'No saves')}</option>
        <option value="covered" ${L.hasCover === '1' ? 'selected' : ''}>${t('有封面', 'Has cover')}</option>
        <option value="nocover" ${L.hasCover === '0' ? 'selected' : ''}>${t('缺封面', 'No cover')}</option>
      </select></div>
      ${(F.hidden_count || 0) > 0 || L.hidden ? `<button class="chip hidden-chip ${L.hidden ? 'active' : ''}" id="btn-lib-hidden">${icon('check')}${tf('已隐藏 ({n})', 'Hidden ({n})', { n: fmtNum(F.hidden_count || 0) })}</button>` : ''}
      ${activeFilterCount ? `<button class="chip clear-chip" id="btn-lib-clear-filters">${icon('close')}${t('清除筛选', 'Clear filters')}</button>` : ''}
    </div>`;
    const noSel = L.selected.size === 0;
    const bulkBar = L.selectMode ? `<div class="lib-bulk-bar" id="lib-bulk-bar">
      <span class="bulk-count">${tf('已选 {n} 款', '{n} selected', { n: fmtNum(L.selected.size) })}</span>
      <button class="btn ghost sm" data-bulk="select-all">${t('全选本页', 'Select Loaded')}</button>
      <button class="btn ghost sm" data-bulk="clear-select" ${noSel ? 'disabled' : ''}>${t('取消选择', 'Clear')}</button>
      <button class="btn ghost sm" data-bulk="favorite" ${noSel ? 'disabled' : ''}>${icon('heart')}${t('收藏', 'Favorite')}</button>
      <button class="btn ghost sm" data-bulk="unfavorite" ${noSel ? 'disabled' : ''}>${t('取消收藏', 'Unfavorite')}</button>
      ${L.hidden
        ? `<button class="btn primary sm" data-bulk="unhide" ${noSel ? 'disabled' : ''}>${icon('check')}${t('恢复显示', 'Unhide')}</button>`
        : `<button class="btn ghost sm" data-bulk="hide" ${noSel ? 'disabled' : ''}>${t('隐藏', 'Hide')}</button>`}
      <button class="btn ghost sm" data-bulk="refetch_cover" ${noSel ? 'disabled' : ''}>${icon('image')}${t('重抓封面', 'Refetch Covers')}</button>
      <button class="btn ghost sm danger" data-bulk="remove" ${noSel ? 'disabled' : ''}>${icon('trash')}${t('移出游戏库', 'Remove')}</button>
      <button class="btn ghost sm" data-bulk="exit">${t('完成', 'Done')}</button>
    </div>` : '';

    head.innerHTML = `
      <div class="lib-title-row">
        <div>
          <h2 class="lib-heading">${platMark}${esc(title)}</h2>
          <p class="lib-sub">${sub}</p>
        </div>
        <div class="lib-tools"><button class="btn ghost sm ${L.selectMode ? 'active' : ''}" id="btn-lib-select">${icon('check')}${L.selectMode ? t('退出批量', 'Exit Select') : t('批量管理', 'Select')}</button><button class="btn ghost sm" id="btn-add-game" title="${t('添加本地 Windows 游戏或串流游戏', 'Add a local Windows or streaming game')}">${icon('plus')}${t('添加游戏', 'Add Game')}</button>${sortSel}${toggle}</div>
      </div>
      <div class="chips-row" id="platform-chips">${platformChips}</div>
      ${collectionsHtml}
      ${activeHtml}
      ${filterRow}
      ${bulkBar}`;
  }

  function skeletonCards(n) {
    const arr = [];
    for (let i = 0; i < n; i++) {
      if (state.library.viewMode === 'list') arr.push(`<div class="sk-row"><div class="skeleton sk-cover"></div><div><div class="skeleton sk-line"></div><div class="skeleton sk-line"></div></div><div class="skeleton sk-line"></div></div>`);
      else arr.push(`<div class="sk-card"><div class="skeleton sk-cover"></div><div class="skeleton sk-line"></div><div class="skeleton sk-line short"></div></div>`);
    }
    return arr.join('');
  }

  function renderLibrarySkeleton() {
    const L = state.library;
    const grid = $('#games-grid');
    const sentinel = $('#lib-sentinel');
    if (!grid) return;
    grid.className = L.viewMode === 'grid' ? 'games-grid' : 'games-list';
    grid.innerHTML = skeletonCards(L.viewMode === 'grid' ? 12 : 8);
    if (sentinel) sentinel.innerHTML = '';
  }

  function updateSentinel() {
    const L = state.library;
    const sentinel = $('#lib-sentinel');
    if (!sentinel) return;
    if (L.loading) {
      sentinel.innerHTML = `<span class="spinner"></span><span>${t('正在加载更多游戏…', 'Loading more games…')}</span>`;
      return;
    }
    if (!L.items.length) { sentinel.innerHTML = ''; return; }
    if (L.hasMore) {
      sentinel.innerHTML = `<button class="btn ghost sm" id="btn-load-more">${icon('chevronDown')}${t('加载更多', 'Load more')}</button>`;
    } else {
      sentinel.innerHTML = `<span class="sentinel-end">${tf('已加载全部 {n} 款游戏', 'All {n} games loaded', { n: fmtNum(L.total) })}</span>`;
    }
  }

  function libraryEmptyHtml() {
    const L = state.library;
    if (L.mode === 'recent') {
      return emptyState({
        icon: 'clock', title: t('还没有游玩记录', 'No play history yet'),
        desc: t('选择一款喜欢的游戏开始游玩，结束后会自动记录在这里。', 'Pick a game you like and start playing. Your sessions will be recorded here automatically.'),
        actions: `<button class="btn primary" data-action="go-library">${icon('library')}${t('去游戏库看看', 'Browse the library')}</button>`
      });
    }
    if (L.mode === 'favorites') {
      return emptyState({
        icon: 'heart', title: t('还没有收藏游戏', 'No favorites yet'),
        desc: t('在游戏封面右上角点击爱心，或在详情页收藏喜欢的作品。', 'Tap the heart on a cover, or favorite a game from its detail page.'),
        actions: `<button class="btn primary" data-action="go-library">${icon('library')}${t('浏览游戏库', 'Browse library')}</button>`
      });
    }
    if (L.q) {
      return emptyState({
        icon: 'search', title: tf('没有找到 “{q}”', 'No results for “{q}”', { q: L.q }),
        desc: t('换个关键词试试，支持中文名、英文名、拼音首字母与常见别名（如 mario / 马里奥）。', 'Try another keyword. Chinese names, English names, pinyin initials and common aliases (e.g. mario) are supported.'),
        actions: `<button class="btn primary" data-action="clear-filters">${icon('close')}${t('清除搜索', 'Clear search')}</button>`
      });
    }
    return emptyState({
      icon: 'gamepad', title: t('这个筛选条件下没有游戏', 'No games match these filters'),
      desc: t('可以尝试切换平台或合集分类。', 'Try switching to another platform or collection.'),
      actions: `<button class="btn primary" data-action="clear-filters">${icon('refresh')}${t('重置筛选', 'Reset filters')}</button>`
    });
  }

  function renderLibraryItems() {
    const L = state.library;
    const grid = $('#games-grid');
    if (!grid) return;
    if (!L.items.length) {
      grid.className = '';
      grid.innerHTML = libraryEmptyHtml();
    } else if (L.viewMode === 'grid') {
      grid.className = 'games-grid';
      grid.innerHTML = L.items.map(gameCardHtml).join('');
    } else {
      grid.className = 'games-list';
      grid.innerHTML = L.items.map(gameRowHtml).join('');
    }
    updateSentinel();
    gpAfterRender();
  }

  async function loadGames(reset) {
    const L = state.library;
    if (!isLibraryView()) return;
    if (!reset && (L.loading || !L.hasMore)) return;
    const token = ++L.token;
    if (reset) {
      L.page = 1; L.items = []; L.hasMore = false;
      renderLibraryHead();
      renderLibrarySkeleton();
    } else {
      L.page += 1;
    }
    L.loading = true;
    if (!reset) updateSentinel();
    const params = {
      page: L.page, page_size: L.pageSize, sort: effectiveSort(),
      platform: L.platform, collection: L.collection, q: L.q,
      favorites: L.mode === 'favorites' ? 1 : '', recent: L.mode === 'recent' ? 1 : '',
      year: L.year, genre: L.genre, played: L.played, has_save: L.hasSave, has_cover: L.hasCover,
      hidden: L.hidden ? 1 : ''
    };
    try {
      const data = await api('/api/games?' + qs(params));
      if (token !== L.token || !isLibraryView()) return;
      L.loading = false;
      L.total = data.total || 0;
      L.hasMore = !!data.has_more;
      L.collections = data.collections || [];
      L.platformInfo = data.platform || null;
      L.filters = data.filters || null;
      L.items = reset ? (data.items || []) : L.items.concat(data.items || []);
      if (L.platform && !L.platformInfo && state.platformMap[L.platform]) {
        // keep map info if platform has zero matches
      }
      renderLibraryHead();
      if (reset) renderLibraryItems();
      else {
        const grid = $('#games-grid');
        if (grid && data.items && data.items.length) {
          const html = L.viewMode === 'grid' ? data.items.map(gameCardHtml).join('') : data.items.map(gameRowHtml).join('');
          grid.insertAdjacentHTML('beforeend', html);
        }
        updateSentinel();
      }
    } catch (e) {
      if (token !== L.token) return;
      L.loading = false;
      const grid = $('#games-grid');
      if (grid) { grid.className = ''; grid.innerHTML = emptyState({ icon: 'alert', title: t('加载游戏列表失败', 'Failed to load games'), desc: e.message, actions: `<button class="btn primary" data-action="retry-load">${icon('refresh')}${t('重试', 'Retry')}</button>` }); }
      updateSentinel();
    }
  }

  // ------------------------------------------------------------------ detail modal
  async function openDetail(id) {
    id = Number(id);
    if (state.gp.active && state.gp.focusEl && !(state.gp.focusEl.closest && state.gp.focusEl.closest('#modal-root'))) {
      state.gp.opener = state.gp.focusEl;
    }
    state.modalGameId = id;
    state.modalDetail = null;
    state.modalCore = null;
    state.modalVideo = false;
    state.renameEditing = false;
    state.metaEditing = false;
    state.modalSaves = null;
    document.body.classList.add('modal-open');
    const root = $('#modal-root');
    root.innerHTML = `<div class="modal-backdrop" data-close>
      <div class="detail-panel" role="dialog" aria-modal="true">
        <button class="modal-close" data-close aria-label="${t('关闭', 'Close')}">${icon('close')}</button>
        <div class="modal-loading"><span class="spinner"></span><span>${t('正在读取游戏资料…', 'Loading game details…')}</span></div>
      </div>
    </div>`;
    try {
      const d = await api('/api/game/' + id);
      if (state.modalGameId !== id) return;
      state.modalDetail = d;
      const installed = (d.cores || []).filter(c => c.installed);
      state.modalCore = (installed.find(c => c.id === d.core) || installed[0] || { id: d.core }).id;
      renderDetail(d);
      if (!d.external) loadDetailSaves(id);
    } catch (e) {
      if (state.modalGameId !== id) return;
      root.innerHTML = `<div class="modal-backdrop" data-close><div class="detail-panel"><button class="modal-close" data-close>${icon('close')}</button><div class="modal-loading"><div class="empty-title">${t('无法读取游戏资料', 'Failed to load game details')}</div><div class="empty-desc">${esc(e.message)}</div></div></div></div>`;
    }
  }

  function closeModal() {
    state.modalGameId = null;
    state.modalDetail = null;
    state.modalVideo = false;
    state.metaEditing = false;
    state.wizard = null;
    state.dialogConfirm = null;
    state.confirmReturn = null;
    state.confirmReturnFocusKey = '';
    $('#modal-root').innerHTML = '';
    document.body.classList.remove('modal-open');
    const opener = state.gp.opener;
    state.gp.opener = null;
    if (state.gp.focusEl && state.gp.focusEl.closest && state.gp.focusEl.closest('#modal-root')) {
      const ov = gpVisual(state.gp.focusEl);
      if (ov) ov.classList.remove('gp-focus');
      state.gp.focusEl = null;
    }
    if (state.gp.active && opener && document.contains(opener)) gpSetFocus(opener);
    else gpAfterRender();
  }

  function cancelConfirmDialog() {
    const keepDetail = state.confirmReturn || null;
    const fk = state.confirmReturnFocusKey || '';
    state.dialogConfirm = null;
    state.confirmReturn = null;
    state.confirmReturnFocusKey = '';
    state.modalGameId = null;
    state.modalDetail = null;
    state.modalVideo = false;
    $('#modal-root').innerHTML = '';
    document.body.classList.remove('modal-open');
    if (keepDetail) {
      state.modalGameId = keepDetail.id;
      state.modalDetail = keepDetail;
      state.modalSaves = null;
      document.body.classList.add('modal-open');
      renderDetail(keepDetail);
      if (!keepDetail.external) loadDetailSaves(keepDetail.id);
      if (state.gp.active && fk) {
        let target = null;
        try { target = $('#modal-root').querySelector(fk); } catch (e) { target = null; }
        if (target) gpSetFocus(target); else gpAfterRender();
      } else {
        gpAfterRender();
      }
      return;
    }
    gpAfterRender();
  }

  function detailCoverHtml(d) {
    const pc = d.platform_color, pc2 = d.platform_color2;
    const url = d.cover_url || '';
    const fetching = state.coverFetchingId === d.id || d.cover_status === 'fetching';
    const fetchLabel = fetching
      ? `<span class="spinner sm"></span>${t('抓取中…', 'Fetching…')}`
      : (url ? `${icon('refresh')}${t('重新抓取封面', 'Refetch cover')}` : `${icon('image')}${t('自动抓取封面', 'Fetch cover')}`);
    return `<div class="detail-cover ${url ? '' : 'no-img'}" id="detail-cover" style="--pc1:${pc};--pc2:${pc2}">
      ${url ? `<div class="cover-blur" style="background-image:url('${esc(url)}')"></div><img src="${esc(url)}" alt="" onerror="this.closest('.detail-cover').classList.add('no-img')">` : ''}
      <div class="cover-fallback"><b>${esc(d.platform_short)}</b><span>${esc(d.title)}</span></div>
      <div class="detail-cover-actions">
        <div class="detail-cover-left">
          ${d.video_url ? `<button class="pill-btn" id="detail-video-btn">${icon('film')}${t('动态预览', 'Video preview')}</button>` : ''}
          <button class="pill-btn" id="detail-refetch-cover" ${fetching ? 'disabled' : ''} title="${t('使用当前游戏名称重新搜索并下载封面', 'Search and download a cover using the current game name')}">${fetchLabel}</button>
          <button class="pill-btn" id="detail-local-cover" title="${t('选择本机图片作为封面', 'Choose a local image as the cover')}">${icon('image')}${t('自定义封面', 'Custom cover')}</button>
        </div>
        <button class="pill-btn ${d.favorite ? 'active' : ''}" id="detail-fav">${icon(d.favorite ? 'heartFill' : 'heart')}${d.favorite ? t('已收藏', 'Favorited') : t('收藏', 'Favorite')}</button>
      </div>
    </div>`;
  }

  function renderDetail(d) {
    const root = $('#modal-root');
    const isExt = !!(d.external || ['windows', 'steam', 'stream'].includes(d.platform));
    const extLabel = d.platform === 'windows' ? t('Windows 原生程序', 'Native Windows app')
      : d.platform === 'steam' ? t('Steam 客户端', 'Steam client')
      : d.platform === 'stream' ? t('串流启动', 'Streaming launcher')
      : t('外部程序', 'External app');
    const installed = (d.cores || []).filter(c => c.installed);
    const hasCore = installed.length > 0;
    const desc = d.description || '';
    const metaBoxes = [
      [t('发行年份', 'Release year'), d.year || t('未知', 'Unknown')],
      [t('游戏类型', 'Genre'), d.genre || t('未分类', 'Uncategorized')],
      [t('支持人数', 'Players'), d.players ? tf('{p} 人', '{p} players', { p: d.players }) : '—'],
      [t('开发商', 'Developer'), d.developer || '—'],
      [t('发行商', 'Publisher'), d.publisher || '—'],
      [t('文件大小', 'File size'), fmtSize(d.size)],
      [t('游戏平台', 'Platform'), d.platform_name],
      [t('所属合集', 'Collection'), [d.collection, d.subcategory].filter(Boolean).join(' · ') || '—'],
      [t('文件格式', 'File format'), (d.ext || '').replace('.', '').toUpperCase() || '—']
    ].map(m => `<div class="meta-box"><div class="meta-k">${esc(m[0])}</div><div class="meta-v" title="${esc(m[1])}">${esc(m[1])}</div></div>`).join('');

    const coreOptions = (d.cores || []).map(c => `<option value="${c.id}" ${c.id === state.modalCore ? 'selected' : ''} ${c.installed ? '' : 'disabled'}>${esc(c.name)}${c.installed ? '' : t('（未安装）', ' (not installed)')}</option>`).join('');
    const biosBox = d.bios && d.bios.required && d.bios.required.length
      ? (d.bios.ok
        ? `<div class="bios-box ok">${icon('shield')}<div><b>${t('BIOS 已就绪', 'BIOS ready')}</b> · ${tf('所需文件 {n} 项均已在系统目录中', 'All {n} required files are present in the system folder', { n: d.bios.required.length })}</div></div>`
        : `<div class="bios-box warn">${icon('alert')}<div><b>${t('缺少 BIOS 文件', 'Missing BIOS files')}</b> · ${esc(d.bios.missing.join(t('、', ', ')))}${t('。部分游戏可能无法启动，请检查 ROM 目录的 bios 文件夹。', '. Some games may not start. Check the bios folder in your ROM directory.')}</div></div>`)
      : `<div class="bios-box info">${icon('info')}<div>${t('该平台无需额外 BIOS，核心可直接运行游戏。', 'This platform needs no extra BIOS; the core can run games directly.')}</div></div>`;
    const warnings = (d.warnings || []).map(w => `<div class="bios-box warn">${icon('alert')}<div>${esc(w)}</div></div>`).join('');

    const related = (d.related || []).length ? `<div class="detail-related">
      <div class="related-title">${t('同平台推荐', 'More on this platform')}</div>
      <div class="related-row">${d.related.map(r => {
        const url = r.cover_url || '';
        return `<div class="related-card" data-related-id="${r.id}">
          <div class="related-cover ${url ? '' : 'no-img'}" style="--pc1:${r.platform_color};--pc2:${r.platform_color2}">
            ${url ? `<div class="cover-blur" style="background-image:url('${esc(url)}')"></div><img loading="lazy" src="${esc(url)}" alt="" onerror="this.closest('.related-cover').classList.add('no-img')">` : `<div class="row-fb">${esc(r.platform_short)}</div>`}
          </div>
          <div class="related-name">${esc(r.title)}</div>
        </div>`;
      }).join('')}</div>
    </div>` : '';

    const playBtn = isExt
      ? `<button class="btn primary xl" id="detail-play">${icon('play')}${t('启动游戏', 'Launch Game')}</button>`
      : (hasCore
        ? `<button class="btn primary xl" id="detail-play">${icon('play')}${t('开始游戏', 'Start Game')}</button>`
        : `<button class="btn primary xl" id="detail-go-cores">${icon('download')}${t('安装核心后游玩', 'Install Core to Play')}</button>`);

    const launchDesc = d.platform === 'steam'
      ? tf('将通过本机 Steam 客户端启动（AppID {id}）', 'Launched through the local Steam client (AppID {id})', { id: d.steam_appid || '—' })
      : d.platform === 'stream'
        ? `${t('串流命令：', 'Streaming command: ')}${d.launch_exe || ''}${d.launch_args ? ' ' + d.launch_args : ''}`
        : `${t('程序路径：', 'Program path: ')}${d.launch_exe || d.path || ''}`;
    const launchBox = isExt
      ? `<div class="bios-box info">${icon('zap')}<div><b>${esc(extLabel)}</b> · ${esc(launchDesc)}</div></div>`
      : '';
    const coreRow = isExt ? '' : `<div class="core-row">
              <span class="cr-label">${icon('cpu')}${t('模拟核心', 'Emulator Core')}</span>
              <div class="select-wrap"><select id="detail-core" aria-label="${t('选择模拟核心', 'Choose emulator core')}" ${hasCore ? '' : 'disabled'}>${coreOptions}</select></div>
            </div>`;
    const descFallback = isExt
      ? t('点击下方「启动游戏」即可直接运行。', 'Click “Launch Game” below to run it directly.')
      : t('本地收藏库暂未收录这款游戏的简介。点击下方「开始游戏」即可直接体验。', 'No description is available in your local library yet. Click “Start Game” below to play.');
    const canRemove = d.source === 'win' || d.source === 'stream';
    const canOpenFolder = !(d.platform === 'stream' && String(d.launch_exe || '').includes('://'));
    const metaEditing = !!state.metaEditing;
    const metaForm = `<div class="meta-edit-form">
      <label class="me-full">${t('游戏简介', 'Description')}<textarea id="meta-description" class="text-input" rows="4" maxlength="4000">${esc(d.description || '')}</textarea></label>
      <div class="meta-edit-grid">
        <label>${t('发行年份', 'Release year')}<input class="text-input" id="meta-year" type="number" min="1950" max="2100" value="${d.year || ''}" placeholder="1995"></label>
        <label>${t('游戏类型', 'Genre')}<input class="text-input" id="meta-genre" type="text" maxlength="100" value="${esc(d.genre || '')}" placeholder="${t('例如：动作冒险', 'e.g. Action')}"></label>
        <label>${t('支持人数', 'Players')}<input class="text-input" id="meta-players" type="text" maxlength="100" value="${esc(d.players || '')}" placeholder="1-2"></label>
        <label>${t('开发商', 'Developer')}<input class="text-input" id="meta-developer" type="text" maxlength="100" value="${esc(d.developer || '')}"></label>
        <label>${t('发行商', 'Publisher')}<input class="text-input" id="meta-publisher" type="text" maxlength="100" value="${esc(d.publisher || '')}"></label>
        <label>${t('评分（0-5）', 'Rating (0-5)')}<input class="text-input" id="meta-rating" type="number" min="0" max="5" step="0.1" value="${d.rating ? Number(d.rating).toFixed(1) : ''}"></label>
      </div>
      <div class="btn-row"><button class="btn primary sm" id="detail-meta-save">${icon('check')}${t('保存资料', 'Save Info')}</button><button class="btn ghost sm" id="detail-meta-cancel">${t('取消', 'Cancel')}</button><span class="scan-note">${t('保存后重扫游戏库不会覆盖手动编辑的资料', 'Manual info is kept when rescanning the library')}</span></div>
    </div>`;
    const discBox = d.disc_count > 1 ? `<div class="disc-box">
      <div class="disc-title">${icon('disc')}<b>${tf('多碟游戏（{n} 张碟片）', 'Multi-disc game ({n} discs)', { n: d.disc_count })}</b></div>
      <div class="disc-list">${(d.discs || []).map((name, i) => `<span class="disc-item"><b>${i + 1}</b><span title="${esc(name)}">${esc(name)}</span></span>`).join('')}</div>
    </div>` : '';
    let lastSessionHtml = '';
    if (d.last_session && d.last_session.ended_at) {
      const ls = d.last_session;
      const slots = (ls.save_slots && Array.isArray(ls.save_slots.slots)) ? ls.save_slots.slots : [];
      const savesN = (ls.save_slots && Array.isArray(ls.save_slots.saves)) ? ls.save_slots.saves.length : 0;
      const shotsN = (ls.save_slots && ls.save_slots.shots) || 0;
      lastSessionHtml = `<div class="last-session-box">${icon('clock')}<div><b>${t('上次游玩', 'Last session')}</b> · ${esc(fmtRelative(ls.ended_at))} · ${esc(fmtDuration(ls.duration_sec || 0))}${slots.length ? ` · ${t('即时存档槽位：', 'State slots: ')}${esc(slots.join(', '))}` : ''}${savesN ? ` · ${tf('存档 {n} 个', '{n} save files', { n: savesN })}` : ''}${shotsN ? ` · ${tf('截图 {n} 张', '{n} screenshots', { n: shotsN })}` : ''}</div></div>`;
    }

    const custom = (d.custom_title || '').trim();
    const titleHtml = state.renameEditing
      ? `<div class="rename-row">
          <input class="text-input rename-input" id="detail-rename-input" type="text" maxlength="100" value="${esc(custom || d.title || '')}" placeholder="${esc(d.original_title || d.title || '')}" spellcheck="false">
          <button class="btn primary sm" id="detail-rename-save">${t('保存', 'Save')}</button>
          <button class="btn ghost sm" id="detail-rename-cancel">${t('取消', 'Cancel')}</button>
        </div>
        <div class="rename-hint">${t('抓取封面时将使用你设置的名称；留空保存可恢复原始名称：', 'Cover search will use this name. Leave it empty to restore the original name: ')}<b>${esc(d.original_title || d.title || '')}</b></div>`
      : `<h2 class="detail-title">${esc(d.title)}<button class="title-edit-btn" id="detail-rename-btn" title="${t('自定义游戏名称', 'Custom game name')}" aria-label="${t('自定义游戏名称', 'Custom game name')}">${icon('edit')}</button></h2>`;
    const subText = [d.subtitle || d.filename, custom && d.original_title && d.original_title !== d.title ? tf('原名：{name}', 'Original: {name}', { name: d.original_title }) : ''].filter(Boolean).join(' · ');

    root.innerHTML = `<div class="modal-backdrop" data-close>
      <div class="detail-panel" role="dialog" aria-modal="true" aria-label="${esc(d.title)}">
        <button class="modal-close" data-close aria-label="${t('关闭', 'Close')}">${icon('close')}</button>
        <div class="detail-body">
          <div class="detail-left">
            ${detailCoverHtml(d)}
            <div class="detail-quick">
              <div class="quick-item"><div class="quick-k">${isExt ? t('启动方式', 'Launch method') : t('模拟核心', 'Emulator core')}</div><div class="quick-v">${esc(isExt ? extLabel : (d.core_name || '—'))}</div></div>
              <div class="quick-item"><div class="quick-k">${t('游玩记录', 'Play history')}</div><div class="quick-v">${d.play_count ? tf('已玩 {n} 次 · {dur}', 'Played {n}× · {dur}', { n: d.play_count, dur: fmtDuration(d.total_play_sec) }) : t('尚未游玩', 'Not played yet')}</div></div>
            </div>
          </div>
          <div class="detail-right">
            <div class="detail-badges">
              <span class="badge platform" style="--pc:${d.platform_color};background:color-mix(in srgb, ${d.platform_color} 22%, rgba(8,11,22,.75));border-color:color-mix(in srgb, ${d.platform_color} 48%, transparent)"><span class="bdot"></span>${esc(d.platform_name)}</span>
              ${d.collection ? `<span class="badge accent">${esc(d.collection)}</span>` : ''}
              ${d.subcategory ? `<span class="badge soft">${esc(d.subcategory)}</span>` : ''}
              ${d.disc_count > 1 ? `<span class="badge accent">${icon('disc')}${tf('多碟 {n} 碟', '{n} discs', { n: d.disc_count })}</span>` : ''}
              ${(d.tags || []).slice(0, 4).map(tag => `<span class="badge soft">${esc(tag)}</span>`).join('')}
            </div>
            ${titleHtml}
            <div class="detail-sub">${esc(subText)}</div>
            <div class="detail-rating">
              ${starsHtml(d.rating, 'lg')}
              <span class="score">${Number(d.rating || 0).toFixed(1)}</span>
              <span class="rmeta">${d.year ? `<span>${d.year}</span><span class="dot"></span>` : ''}<span>${esc(d.genre || (isExt ? t('原生游戏', 'Native game') : t('经典游戏', 'Classic game')))}</span>${d.players ? `<span class="dot"></span><span>${esc(d.players)} ${t('人', 'players')}</span>` : ''}</span>
            </div>
            ${metaEditing ? metaForm : `<div class="detail-desc ${desc ? '' : 'muted'}">${desc ? esc(desc) : descFallback}</div>
            <div class="detail-meta-bar">
              <button class="btn ghost sm" id="detail-meta-edit">${icon('edit')}${t('编辑资料', 'Edit Info')}</button>
              ${d.meta_source === 'manual' ? `<span class="badge soft">${t('手动编辑', 'Manual')}</span>` : ''}
            </div>
            <div class="detail-grid">${metaBoxes}</div>`}
            ${discBox}
            ${lastSessionHtml}
            ${coreRow}
            ${isExt ? launchBox : (biosBox + warnings)}
            ${isExt ? '' : `<div class="detail-saves" id="detail-saves">${detailSavesInner(state.modalSaves && Number(state.modalSaves.id) === Number(d.id) ? state.modalSaves : null)}</div>`}
            ${related}
          </div>
        </div>
        <div class="detail-footer">
          <div class="footer-info">
            ${isExt ? `<span class="fi">${icon('external')}${esc(extLabel)}</span>` : `<span class="fi">${icon('save')}${t('存档自动保存', 'Saves are automatic')}</span>`}
            <span class="fi">${icon('folder')}${esc(d.rel_path || d.filename)}</span>
          </div>
          <div class="footer-actions">
            ${canOpenFolder ? `<button class="btn ghost" id="detail-open-folder">${icon('folder')}${t('打开所在文件夹', 'Open Folder')}</button>` : ''}
            ${canRemove ? `<button class="btn ghost" id="detail-remove">${icon('trash')}${t('移出游戏库', 'Remove from Library')}</button>` : ''}
            ${playBtn}
          </div>
        </div>
      </div>
    </div>`;
    gpAfterRender();
  }

  function syncCoverToLists(id, detail) {
    const upd = it => { if (it && Number(it.id) === Number(id)) { it.cover_url = detail.cover_url; it.cover_status = detail.cover_status; } };
    if (state.home) ['hero', 'recent', 'favorites', 'featured'].forEach(k => { if (Array.isArray(state.home[k])) state.home[k].forEach(upd); });
    state.library.items.forEach(upd);
    if (state.view === 'home') renderHome();
    else if (isLibraryView()) renderLibraryItems();
  }

  function syncTitleToLists(id, detail) {
    const upd = it => { if (it && Number(it.id) === Number(id)) { it.title = detail.title; it.custom_title = detail.custom_title; it.original_title = detail.original_title; } };
    if (state.home) ['hero', 'recent', 'favorites', 'featured'].forEach(k => { if (Array.isArray(state.home[k])) state.home[k].forEach(upd); });
    state.library.items.forEach(upd);
    if (state.view === 'home') renderHome();
    else if (isLibraryView()) renderLibraryItems();
  }

  function syncMetaToLists(id, detail) {
    const upd = it => {
      if (it && Number(it.id) === Number(id)) {
        ['description', 'year', 'genre', 'players', 'developer', 'publisher', 'rating', 'release_date', 'meta_source'].forEach(k => { it[k] = detail[k]; });
      }
    };
    if (state.home) ['hero', 'recent', 'favorites', 'featured'].forEach(k => { if (Array.isArray(state.home[k])) state.home[k].forEach(upd); });
    state.library.items.forEach(upd);
    if (state.view === 'home') renderHome();
    else if (isLibraryView()) renderLibraryItems();
  }

  async function saveMeta() {
    const d = state.modalDetail;
    if (!d) return;
    const val = id => { const el = $('#' + id); return el ? el.value : ''; };
    const body = {
      id: d.id,
      description: val('meta-description'),
      year: val('meta-year'),
      genre: val('meta-genre'),
      players: val('meta-players'),
      developer: val('meta-developer'),
      publisher: val('meta-publisher'),
      rating: val('meta-rating')
    };
    try {
      const res = await post('/api/game/meta', body);
      if (!res.ok) { toast(res.error || t('保存失败', 'Save failed'), 'error'); return; }
      if (!res.detail) return;
      state.metaEditing = false;
      state.modalDetail = res.detail;
      if (state.modalGameId === Number(d.id)) renderDetail(res.detail);
      syncMetaToLists(d.id, res.detail);
      toast(t('游戏资料已保存', 'Game info saved'), 'success', 2200);
    } catch (e) { toast(t('保存失败：', 'Save failed: ') + e.message, 'error'); }
  }

  function startRename() {
    if (!state.modalDetail) return;
    state.renameEditing = true;
    renderDetail(state.modalDetail);
    const inp = $('#detail-rename-input');
    if (inp) { inp.focus(); inp.select(); }
  }

  function cancelRename() {
    state.renameEditing = false;
    if (state.modalDetail) renderDetail(state.modalDetail);
  }

  async function watchCoverFetch(id, t0) {
    for (let i = 0; i < 32; i++) {
      await new Promise(r => setTimeout(r, 1200));
      let st;
      try { st = await api('/api/covers/status'); } catch (e) { break; }
      const r = st.status && st.status.results && st.status.results[String(id)];
      if (r && r.ts >= t0 - 1) {
        if (state.modalGameId !== Number(id)) return r;
        let nd = null;
        try { nd = await api('/api/game/' + id); } catch (e) { /* ignore */ }
        state.coverFetchingId = null;
        if (nd && state.modalDetail && Number(state.modalDetail.id) === Number(id)) {
          state.modalDetail = nd;
          renderDetail(nd);
          syncCoverToLists(id, nd);
          if (r.ok && nd.cover_url) toast(t('封面已更新', 'Cover updated'), 'success', 2000);
          else {
            const failMsg = {
              network: t('网络或搜索接口异常，请稍后重试', 'Network or search service error, please try again later'),
              not_found: t('未找到相关图片，可尝试修改游戏名称后重试', 'No relevant image found. Try renaming the game and retrying.'),
              no_image: t('找到的图片无法下载或不合格，可稍后重试', 'Images found but unusable. Please try again later.'),
              empty_title: t('标题为空，无法搜索封面', 'Empty title; cannot search for a cover')
            };
            toast(failMsg[r.code] || t('未找到匹配的封面，可尝试修改游戏名称后重试', 'No matching cover found. Try renaming the game and retrying.'), 'warn', 3200);
          }
        }
        return r;
      }
    }
    state.coverFetchingId = null;
    if (state.modalDetail && Number(state.modalDetail.id) === Number(id)) renderDetail(state.modalDetail);
    return null;
  }

  async function refetchCover() {
    const d = state.modalDetail;
    if (!d || state.coverFetchingId === d.id) return;
    state.coverFetchingId = d.id;
    const t0 = Date.now() / 1000;
    d.cover_status = 'fetching';
    renderDetail(d);
    try {
      const res = await post('/api/covers/fetch', { id: d.id, force: true });
      if (!res.ok) {
        state.coverFetchingId = null;
        d.cover_status = '';
        renderDetail(d);
        toast(res.error || t('抓取失败', 'Fetch failed'), 'error');
        return;
      }
      watchCoverFetch(d.id, t0);
    } catch (e) {
      state.coverFetchingId = null;
      d.cover_status = '';
      renderDetail(d);
      toast(t('抓取失败：', 'Fetch failed: ') + e.message, 'error');
    }
  }

  async function setLocalCover(gameId) {
    const d = state.modalDetail;
    const gid = Number(gameId || (d && d.id));
    if (!gid) return;
    if (pickBusy) {
      toast(t('选择窗口已经打开，请先完成或取消当前窗口（按 Esc 可取消）', 'A picker dialog is already open. Finish or cancel it first (press Esc to cancel)'), 'info', 2600);
      return;
    }
    pickBusy = true;
    const btn = (d && Number(d.id) === gid) ? $('#detail-local-cover') : null;
    const savedHtml = btn ? btn.innerHTML : '';
    if (btn) { btn.disabled = true; btn.innerHTML = `<span class="spinner sm"></span>${t('等待选择…', 'Waiting…')}`; }
    toast(t('请在弹出的系统窗口中选择封面图片…（按 Esc 可取消）', 'Choose a cover image in the system dialog… (press Esc to cancel)'), 'info', 1800);
    try {
      const res = await post('/api/pick', { mode: 'image', title: t('选择封面图片', 'Select cover image') });
      if (res && res.ok && res.busy) {
        toast(t('选择窗口已经打开，请先完成或取消当前窗口（按 Esc 可取消）', 'A picker dialog is already open. Finish or cancel it first (press Esc to cancel)'), 'info', 2800);
        return;
      }
      if (!res || !res.ok) { toast((res && res.error) || t('选择失败', 'Selection failed'), 'error'); return; }
      if (!res.path) return;
      if (btn) btn.innerHTML = `<span class="spinner sm"></span>${t('正在设置封面…', 'Setting cover…')}`;
      const up = await post('/api/cover/local', { id: gid, path: res.path });
      if (!up.ok) { toast(up.error || t('设置封面失败', 'Failed to set cover'), 'error'); return; }
      if (state.modalDetail && Number(state.modalDetail.id) === gid) {
        state.modalDetail = up.detail;
        renderDetail(up.detail);
        syncCoverToLists(gid, up.detail);
      } else {
        syncCoverToLists(gid, { cover_url: up.detail.cover_url, cover_status: up.detail.cover_status });
      }
      toast(t('封面已更新', 'Cover updated'), 'success', 2000);
    } catch (e) {
      toast(t('设置封面失败：', 'Failed to set cover: ') + e.message, 'error');
    } finally {
      pickBusy = false;
      if (btn && document.contains(btn)) { btn.disabled = false; btn.innerHTML = savedHtml; }
    }
  }

  async function saveRename() {
    const d = state.modalDetail;
    if (!d || state.renaming) return;
    const inp = $('#detail-rename-input');
    if (!inp) return;
    const val = inp.value.trim();
    if (val.length > 100) { toast(t('游戏名称过长', 'Game name is too long'), 'warn'); return; }
    state.renaming = true;
    try {
      const res = await post('/api/game/rename', { id: d.id, title: val });
      if (!res.ok) { toast(res.error || t('重命名失败', 'Rename failed'), 'error'); return; }
      state.renameEditing = false;
      const nd = res.detail;
      state.modalDetail = nd;
      const installed = (nd.cores || []).filter(c => c.installed);
      if (!(nd.cores || []).some(c => c.id === state.modalCore && c.installed)) {
        state.modalCore = (installed.find(c => c.id === nd.core) || installed[0] || { id: nd.core }).id;
      }
      const needFetch = !nd.cover_url && state.settings.auto_cover_fetch !== false && (val && val !== nd.original_title);
      if (needFetch) { state.coverFetchingId = nd.id; nd.cover_status = 'fetching'; }
      renderDetail(nd);
      syncTitleToLists(d.id, nd);
      if (needFetch) {
        const t0 = Date.now() / 1000 - 3;
        toast(t('名称已更新，正在按新名称抓取封面…', 'Name updated. Fetching a cover with the new name…'), 'info', 2200);
        watchCoverFetch(nd.id, t0);
      } else {
        toast(val && val !== nd.original_title ? t('名称已更新', 'Name updated') : t('已恢复原始名称', 'Restored original name'), 'success', 2000);
      }
    } catch (e) {
      toast(t('重命名失败：', 'Rename failed: ') + e.message, 'error');
    } finally {
      state.renaming = false;
    }
  }

  function toggleDetailVideo() {
    const d = state.modalDetail;
    const cover = $('#detail-cover');
    const btn = $('#detail-video-btn');
    if (!d || !cover || !btn) return;
    if (state.modalVideo) {
      const v = cover.querySelector('video');
      if (v) { v.pause(); v.remove(); }
      state.modalVideo = false;
      btn.innerHTML = `${icon('film')}${t('动态预览', 'Video preview')}`;
      return;
    }
    if (!d.video_url) return;
    const v = document.createElement('video');
    v.src = d.video_url;
    v.autoplay = true; v.loop = true; v.muted = true; v.playsInline = true; v.controls = true;
    v.addEventListener('error', () => {
      toast(t('无法播放该游戏的预览视频', 'Cannot play the preview video'), 'warn');
      v.remove(); state.modalVideo = false;
      if (btn) btn.innerHTML = `${icon('film')}${t('动态预览', 'Video preview')}`;
    });
    cover.appendChild(v);
    state.modalVideo = true;
    btn.innerHTML = `${icon('image')}${t('返回封面', 'Back to cover')}`;
  }

  function showDialog(opts) {
    document.body.classList.add('modal-open');
    const actions = (opts.actions || [{ label: t('知道了', 'Got it'), action: 'close', style: 'primary' }]).map(a => `<button class="btn ${a.style || 'ghost'}" data-dialog-action="${a.action}">${esc(a.label)}</button>`).join('');
    $('#modal-root').innerHTML = `<div class="modal-backdrop" data-dialog-backdrop>
      <div class="dialog-card" role="alertdialog" aria-modal="true">
        <div class="dialog-ic ${opts.type || 'error'}">${icon(opts.icon || 'alert')}</div>
        <div class="dialog-title">${esc(opts.title || t('提示', 'Notice'))}</div>
        <div class="dialog-msg">${esc(opts.message || '')}</div>
        <div class="dialog-actions">${actions}</div>
      </div>
    </div>`;
    gpAfterRender();
  }

  // ------------------------------------------------------------------ add external games dialog
  const PICK_BTNS = {
    '#add-win-path': ['#add-win-browse', '#add-win-browse-dir'],
    '#add-stream-exe': ['#add-stream-browse'],
    '#set-win-dir-input': ['#set-pick-windir'],
    '#set-steam-dir': ['#set-pick-steam'],
    '#set-retroarch-path': ['#set-pick-retroarch']
  };
  let pickBusy = false;

  async function pickNativePath(mode, title, inputSel, btnSel) {
    if (pickBusy) {
      toast(t('选择窗口已经打开，请先完成或取消当前窗口（按 Esc 可取消）', 'A picker dialog is already open. Finish or cancel it first (press Esc to cancel).'), 'info', 2600);
      return '';
    }
    pickBusy = true;
    const related = (PICK_BTNS[inputSel] || []).map(s => $(s)).filter(Boolean);
    const saved = related.map(b => ({ b, html: b.innerHTML }));
    related.forEach(b => { b.disabled = true; });
    const activeBtn = btnSel ? $(btnSel) : null;
    const activeHtml = activeBtn ? activeBtn.innerHTML : '';
    if (activeBtn) activeBtn.innerHTML = `<span class="spinner"></span>${t('等待选择…', 'Waiting…')}`;
    toast(t('请在弹出的系统窗口中选择…（按 Esc 可取消）', 'Choose in the system dialog… (press Esc to cancel)'), 'info', 1800);
    try {
      const res = await post('/api/pick', { mode, title });
      if (res && res.ok && res.busy) {
        toast(t('选择窗口已经打开，请先完成或取消当前窗口（按 Esc 可取消）', 'A picker dialog is already open. Finish or cancel it first (press Esc to cancel).'), 'info', 2800);
        return '';
      }
      if (res && res.ok && res.path) {
        const el = $(inputSel);
        if (el) {
          el.value = res.path;
          el.dispatchEvent(new Event('input', { bubbles: true }));
        }
        return res.path;
      }
      if (res && !res.ok) toast(res.error || t('选择失败', 'Selection failed'), 'error');
      return '';
    } catch (e) {
      toast(t('选择失败：', 'Selection failed: ') + e.message, 'error');
      return '';
    } finally {
      pickBusy = false;
      saved.forEach(({ b, html }) => {
        if (b && document.contains(b)) { b.disabled = false; b.innerHTML = html; }
      });
      if (activeBtn && document.contains(activeBtn)) activeBtn.innerHTML = activeHtml;
    }
  }

  function openAddDialog(tab) {
    state.addTab = tab || (isWinPlatform() ? 'win' : 'stream');
    state.modalGameId = -1;
    state.modalDetail = null;
    document.body.classList.add('modal-open');
    renderAddDialog();
  }

  async function renderAddDialog() {
    const isWin = isWinPlatform();
    const tab = isWin ? (state.addTab || 'win') : 'stream';
    state.addTab = tab;
    let winItems = [], streamItems = [], steamCount = 0;
    try {
      if (isWin) {
        const [w, s2, st] = await Promise.all([
          api('/api/games?' + qs({ platform: 'windows', page_size: 120, sort: 'title' })),
          api('/api/games?' + qs({ platform: 'stream', page_size: 120, sort: 'title' })),
          api('/api/games?' + qs({ platform: 'steam', page_size: 12, sort: 'title' }))
        ]);
        winItems = w.items || [];
        streamItems = s2.items || [];
        steamCount = st.total || 0;
      } else {
        const s2 = await api('/api/games?' + qs({ platform: 'stream', page_size: 120, sort: 'title' }));
        streamItems = s2.items || [];
      }
    } catch (e) { /* ignore */ }
    if (state.modalGameId !== -1) return;
    const root = $('#modal-root');
    const winList = winItems.length
      ? winItems.map(it => `<div class="ext-item"><span class="ext-item-main">${icon('windows')}<span class="ext-item-title">${esc(it.title)}</span><span class="ext-item-sub" title="${esc(it.filename)}">${esc(it.filename)}</span></span><button class="btn ghost sm" data-remove-game="${it.id}">${icon('trash')}${t('移出', 'Remove')}</button></div>`).join('')
      : `<div class="ext-empty">${t('还没有收录 Windows 游戏', 'No Windows games added yet')}</div>`;
    const streamList = streamItems.length
      ? streamItems.map(it => `<div class="ext-item"><span class="ext-item-main">${icon('cast')}<span class="ext-item-title">${esc(it.title)}</span></span><button class="btn ghost sm" data-remove-game="${it.id}">${icon('trash')}${t('删除', 'Delete')}</button></div>`).join('')
      : `<div class="ext-empty">${t('还没有添加串流游戏', 'No streaming games added yet')}</div>`;
    let bodyHtml = '';
    if (tab === 'win') {
      bodyHtml = `
        <div class="add-form">
          <label class="field-label" for="add-win-path">${t('游戏程序或文件夹', 'Game program or folder')}</label>
          <div class="input-row">
            <input class="text-input" id="add-win-path" type="text" placeholder="${t('例如 D:\\Games\\MyGame\\game.exe 或包含多个游戏的文件夹', 'e.g. D:\\Games\\MyGame\\game.exe or a folder containing multiple games')}" spellcheck="false">
            <button class="btn ghost" id="add-win-browse">${icon('external')}${t('选择程序…', 'Choose Program…')}</button>
            <button class="btn ghost" id="add-win-browse-dir">${icon('folder')}${t('选择文件夹…', 'Choose Folder…')}</button>
          </div>
          <div class="add-row-2">
            <div><label class="field-label" for="add-win-title">${t('显示名称（可选，留空自动识别）', 'Display name (optional, auto-detected if empty)')}</label>
              <input class="text-input" id="add-win-title" type="text" placeholder="${t('例如 我的世界', 'e.g. Minecraft')}" spellcheck="false"></div>
            <div><label class="field-label" for="add-win-args">${t('启动参数（可选）', 'Launch arguments (optional)')}</label>
              <input class="text-input" id="add-win-args" type="text" placeholder="${t('例如 -windowed', 'e.g. -windowed')}" spellcheck="false"></div>
          </div>
          <div class="btn-row"><button class="btn primary" id="add-win-submit">${icon('plus')}${t('添加到游戏库', 'Add to Library')}</button></div>
        </div>
        <div class="add-list-title">${tf('已收录的 Windows 游戏（{n}）', 'Windows games in library ({n})', { n: winItems.length })}</div>
        <div class="ext-list">${winList}</div>`;
    } else if (tab === 'stream') {
      bodyHtml = `
        <div class="add-form">
          <label class="field-label" for="add-stream-title">${t('串流游戏名称', 'Streaming game name')}</label>
          <input class="text-input" id="add-stream-title" type="text" placeholder="${t('例如 客厅电脑 · 桌面串流', 'e.g. Living Room PC · Desktop Stream')}" spellcheck="false">
          <label class="field-label" for="add-stream-exe">${t('启动程序或串流 URL', 'Program or streaming URL')}</label>
          <div class="input-row">
            <input class="text-input" id="add-stream-exe" type="text" placeholder="${t('例如 C:\\Tools\\Moonlight\\moonlight.exe 或 steam://stream/', 'e.g. C:\\Tools\\Moonlight\\moonlight.exe or steam://stream/')}" spellcheck="false">
            <button class="btn ghost" id="add-stream-browse">${icon('external')}${t('选择程序…', 'Choose Program…')}</button>
          </div>
          <div class="add-row-2">
            <div><label class="field-label" for="add-stream-args">${t('启动参数（可选）', 'Launch arguments (optional)')}</label>
              <input class="text-input" id="add-stream-args" type="text" placeholder="${t('例如 stream 192.168.1.10 Desktop', 'e.g. stream 192.168.1.10 Desktop')}" spellcheck="false"></div>
            <div><label class="field-label" for="add-stream-desc">${t('简介（可选）', 'Description (optional)')}</label>
              <input class="text-input" id="add-stream-desc" type="text" placeholder="${t('例如 在客厅电视上串流 PC 游戏', 'e.g. Stream PC games to the living room TV')}" spellcheck="false"></div>
          </div>
          <div class="btn-row"><button class="btn primary" id="add-stream-submit">${icon('plus')}${t('添加到游戏库', 'Add to Library')}</button></div>
          <div class="add-hint">${t('常见用法：<b>Moonlight</b> 选择 moonlight.exe，参数填 <code>stream &lt;主机名或IP&gt; Desktop</code>；<b>Steam Link / 远程畅玩</b> 可直接填 <code>steam://stream/</code>；<b>Parsec</b> 选择 parsecd.exe。以 URL 启动的串流条目无法自动检测退出，请在串流结束后点击覆盖层上的「结束游戏」。', 'Common usage: for <b>Moonlight</b> choose moonlight.exe and set arguments to <code>stream &lt;host or IP&gt; Desktop</code>; for <b>Steam Link / Remote Play</b> enter <code>steam://stream/</code>; for <b>Parsec</b> choose parsecd.exe. URL-based entries cannot detect exit automatically — click “End Game” on the overlay when you are done streaming.')}</div>
        </div>
        <div class="add-list-title">${tf('已添加的串流游戏（{n}）', 'Streaming games added ({n})', { n: streamItems.length })}</div>
        <div class="ext-list">${streamList}</div>`;
    } else {
      bodyHtml = `
        <div class="add-form">
          <div class="add-steam-box">${icon('steam')}<div>
            <b>${t('Steam 游戏由本机 Steam 客户端自动识别', 'Steam games are detected automatically from your local Steam client')}</b><br>
            ${tf('当前已收录 <b>{n}</b> 款 Steam 游戏。若未识别到游戏，请确认 Steam 已安装并登录过，或在「设置 → Steam 游戏」中手动指定 Steam 安装目录。', '<b>{n}</b> Steam games in library. If none are detected, make sure Steam is installed and signed in, or set the Steam folder manually in Settings → Steam Games.', { n: fmtNum(steamCount) })}
          </div></div>
          <div class="btn-row">
            <button class="btn primary" id="add-steam-refresh">${icon('refresh')}${t('刷新 Steam 库', 'Refresh Steam Library')}</button>
            <button class="btn ghost" data-add-go-settings>${icon('settings')}${t('打开 Steam 设置', 'Open Steam Settings')}</button>
          </div>
        </div>`;
    }
    root.innerHTML = `<div class="modal-backdrop" data-add-backdrop>
      <div class="add-card" role="dialog" aria-modal="true" aria-label="${t('添加游戏', 'Add Game')}">
        <button class="modal-close" data-add-close aria-label="${t('关闭', 'Close')}">${icon('close')}</button>
        <div class="add-title">${t('添加游戏到 RetroX Win', 'Add Games to RetroX Win')}</div>
        <div class="add-tabs">
          ${isWin ? `<button class="add-tab ${tab === 'win' ? 'active' : ''}" data-add-tab="win">${icon('windows')}${t('Windows 游戏', 'Windows Games')}</button>
          <button class="add-tab ${tab === 'stream' ? 'active' : ''}" data-add-tab="stream">${icon('cast')}${t('串流游戏', 'Streaming')}</button>
          <button class="add-tab ${tab === 'steam' ? 'active' : ''}" data-add-tab="steam">${icon('steam')}${t('Steam 游戏', 'Steam Games')}</button>` : `<button class="add-tab active" data-add-tab="stream">${icon('cast')}${t('启动器 / 串流游戏', 'Launcher / Streaming')}</button>`}
        </div>
        <div class="add-body">${bodyHtml}</div>
      </div>
    </div>`;
    gpAfterRender();
  }

  async function refreshExternalUI() {
    await loadHome(false);
    if (state.view === 'settings') renderSettings();
    if (isLibraryView()) loadGames(true);
  }

  async function submitAddWin() {
    const path = (($('#add-win-path') && $('#add-win-path').value) || '').trim();
    const title = (($('#add-win-title') && $('#add-win-title').value) || '').trim();
    const args = (($('#add-win-args') && $('#add-win-args').value) || '').trim();
    if (!path) { toast(t('请先填写或选择游戏程序 / 文件夹', 'Enter or choose a game program / folder first'), 'warn'); return; }
    try {
      const res = await post('/api/external/add', { kind: 'win', path, title, args });
      if (!res.ok) { toast(res.error || t('添加失败', 'Failed to add'), 'error'); return; }
      toast(res.message || t('已添加', 'Added'), 'success');
      await refreshExternalUI();
      if (state.modalGameId === -1) renderAddDialog();
    } catch (e) { toast(t('添加失败：', 'Failed to add: ') + e.message, 'error'); }
  }

  async function submitAddStream() {
    const title = (($('#add-stream-title') && $('#add-stream-title').value) || '').trim();
    const exe = (($('#add-stream-exe') && $('#add-stream-exe').value) || '').trim();
    const args = (($('#add-stream-args') && $('#add-stream-args').value) || '').trim();
    const desc = (($('#add-stream-desc') && $('#add-stream-desc').value) || '').trim();
    if (!title) { toast(t('请填写串流游戏名称', 'Please enter a streaming game name'), 'warn'); return; }
    if (!exe) { toast(t('请填写启动程序或串流 URL', 'Please enter a launch program or streaming URL'), 'warn'); return; }
    try {
      const res = await post('/api/external/add', { kind: 'stream', title, exe, args, desc });
      if (!res.ok) { toast(res.error || t('添加失败', 'Failed to add'), 'error'); return; }
      toast(res.message || t('已添加', 'Added'), 'success');
      await refreshExternalUI();
      if (state.modalGameId === -1) renderAddDialog();
    } catch (e) { toast(t('添加失败：', 'Failed to add: ') + e.message, 'error'); }
  }

  async function removeExternalGame(id) {
    try {
      const res = await post('/api/external/remove', { id });
      if (!res.ok) { toast(res.error || t('移除失败', 'Failed to remove'), 'error'); return; }
      toast(res.message || t('已移出游戏库', 'Removed from library'), 'success');
      if (state.modalDetail && Number(state.modalDetail.id) === Number(id)) closeModal();
      await refreshExternalUI();
      if (state.modalGameId === -1) renderAddDialog();
    } catch (e) { toast(t('移除失败：', 'Failed to remove: ') + e.message, 'error'); }
  }

  async function refreshExternalGames() {
    try {
      toast(t('正在重新扫描外部游戏…', 'Rescanning external games…'), 'info', 1500);
      const res = await post('/api/external/refresh', {});
      if (!res.ok) { toast(res.error || t('刷新失败', 'Refresh failed'), 'error'); return; }
      const x = res.external || {};
      toast(tf('已刷新：Windows 游戏 {w} 款 · Steam 游戏 {s} 款 · 串流游戏 {c} 款', 'Refreshed: {w} Windows games · {s} Steam games · {c} streaming games', { w: x.win || 0, s: x.steam || 0, c: x.stream || 0 }), 'success', 3200);
      await refreshExternalUI();
      if (state.modalGameId === -1) renderAddDialog();
    } catch (e) { toast(t('刷新失败：', 'Refresh failed: ') + e.message, 'error'); }
  }

  // ------------------------------------------------------------------ launch & session
  function launchOverlayHtml(s, starting) {
    const url = s.cover_url || '';
    const pc = s.platform_color || (state.platformMap[s.platform] && state.platformMap[s.platform].color) || '#8b5cf6';
    const pc2 = s.platform_color2 || (state.platformMap[s.platform] && state.platformMap[s.platform].color2) || '#1e1b4b';
    const pname = s.platform_name || (state.platformMap[s.platform] && state.platformMap[s.platform].name) || s.platform || '';
    return `<div class="launch-bg" style="${url ? `background-image:url('${esc(url)}')` : ''}"></div>
      <div class="launch-shade"></div>
      <div class="launch-card ${starting ? 'starting' : ''}">
        <div class="launch-art ${url ? '' : 'no-img'}" style="--pc1:${pc};--pc2:${pc2}">
          ${url ? `<div class="cover-blur" style="background-image:url('${esc(url)}')"></div><img src="${esc(url)}" alt="" onerror="this.closest('.launch-art').classList.add('no-img')">` : ''}
          <div class="cover-fallback"><b>${esc((state.platformMap[s.platform] && state.platformMap[s.platform].short) || 'GAME')}</b><span>${esc(s.title || '')}</span></div>
        </div>
        <div class="launch-info">
          <div class="launch-kicker"><span class="pulse-dot"></span><span id="launch-kicker-text">${starting ? 'LAUNCHING SESSION' : 'RETROARCH SESSION LIVE'}</span></div>
          <h2 class="launch-title">${esc(s.title || t('正在启动游戏', 'Starting game'))}</h2>
          <p class="launch-sub"><span class="badge soft">${esc(pname)}</span><span class="badge soft">${esc(s.core_name || s.core || '')}</span><span class="badge soft">${esc(s.filename || '')}</span></p>
          <div class="launch-status">
            <div class="launch-state"><span class="eq"><i></i><i></i><i></i><i></i></span><span id="launch-state-text">${starting ? t('正在启动模拟器…', 'Starting emulator…') : t('游戏运行中', 'Game running')}</span></div>
            <span class="launch-timer" id="launch-timer">${fmtClock(s.elapsed || 0)}</span>
          </div>
          <div class="launch-tips">
            ${t('游戏已在 <b>RetroArch</b> 中全屏运行。按 <kbd>F1</kbd> 打开菜单 · <kbd>F2</kbd> 即时存档 · <kbd>F4</kbd> 读档 · <kbd>F8</kbd> 截图 · <kbd>F</kbd> 切换全屏。<br>退出游戏后会自动回到 RetroX Win，并保存本次游玩时长与存档。', 'The game is running fullscreen in <b>RetroArch</b>. Press <kbd>F1</kbd> for the menu · <kbd>F2</kbd> save state · <kbd>F4</kbd> load state · <kbd>F8</kbd> screenshot · <kbd>F</kbd> toggle fullscreen.<br>When you exit the game you will return to RetroX Win and your play time and saves will be stored.')}
          </div>
          <div class="launch-actions">
            <button class="btn ghost" id="launch-focus">${icon('monitor')}${t('切回游戏', 'Back to Game')}</button>
            <button class="btn ghost" id="launch-minimize" title="${t('最小化面板（后台继续游戏）', 'Minimize panel (keep game running)')}">${icon('chevronDown')}${t('最小化', 'Minimize')}</button>
            <button class="btn danger" id="launch-stop">${icon('close')}${t('结束游戏', 'End Game')}</button>
          </div>
        </div>
      </div>`;
  }

  function renderSessionMini() {
    const bar = $('#session-mini');
    if (!bar) return;
    const s = state.session;
    if (!s || state.overlayVisible) {
      bar.classList.add('hidden');
      bar.innerHTML = '';
      return;
    }
    const timerSec = Math.max(0, Math.floor(Date.now() / 1000 - (s.started_ts || Math.floor(Date.now() / 1000))));
    bar.innerHTML = `<span class="sm-dot"></span><div class="sm-info"><b>${esc(s.title || t('游戏运行中', 'Game running'))}</b><span class="sm-timer">${fmtClock(timerSec)} · ${t('后台运行中', 'Running in background')}</span></div><div class="sm-btns"><button class="btn ghost sm" id="mini-focus">${icon('monitor')}${t('切回游戏', 'Back to Game')}</button><button class="btn ghost sm danger" id="mini-stop">${icon('close')}${t('结束', 'End')}</button></div>`;
    bar.classList.remove('hidden');
  }

  function minimizeLaunchOverlay() {
    if (!state.session && !state.overlayVisible) return;
    const el = $('#launch-overlay');
    el.classList.add('hidden');
    el.innerHTML = '';
    state.overlayVisible = false;
    state.overlayRenderedId = null;
    renderSessionMini();
    gpAfterRender();
  }

  function confirmStopGame() {
    if (!state.session && !state.overlayVisible) return;
    gpPushConfirm({
      title: t('结束当前游戏？', 'End current game?'),
      message: t('确定结束正在运行的游戏吗？请确认已在游戏内或 RetroArch 中保存进度（未保存的即时进度可能丢失）。', 'End the currently running game? Make sure your progress is saved in-game or via a RetroArch save state first.'),
      okLabel: t('结束游戏', 'End Game'),
      danger: true,
      onOk: () => stopGame()
    });
  }

  function showLaunchOverlay(s) {
    const el = $('#launch-overlay');
    state.overlayVisible = true;
    state.overlayRenderedId = s.id || ('preview-' + s.game_id);
    const starting = s.status === 'starting' || !s.id;
    el.classList.remove('hidden');
    el.innerHTML = launchOverlayHtml(s, starting);
    renderSessionMini();
    gpAfterRender();
  }

  function updateLaunchOverlay(s) {
    renderSessionMini();
    if (!state.overlayVisible) return;
    const el = $('#launch-overlay');
    if (state.overlayRenderedId !== s.id) { showLaunchOverlay(s); return; }
    const starting = s.status === 'starting';
    const card = $('.launch-card', el);
    if (card) card.classList.toggle('starting', starting);
    const st = $('#launch-state-text', el);
    if (st) st.textContent = starting ? t('正在启动模拟器…', 'Starting emulator…') : t('游戏运行中', 'Game running');
    const kk = $('#launch-kicker-text', el);
    if (kk) kk.textContent = starting ? 'LAUNCHING SESSION' : 'RETROARCH SESSION LIVE';
    const timer = $('#launch-timer', el);
    if (timer) timer.textContent = fmtClock(s.elapsed || 0);
  }

  function hideLaunchOverlay() {
    const el = $('#launch-overlay');
    el.classList.add('hidden');
    el.innerHTML = '';
    state.overlayVisible = false;
    state.overlayRenderedId = null;
    renderSessionMini();
    gpAfterRender();
  }

  function updateLaunchTimer() {
    const s = state.session;
    if (!s) return;
    const elapsed = Math.max(0, Math.floor(Date.now() / 1000 - (s.started_ts || Math.floor(Date.now() / 1000))));
    if (state.overlayVisible) {
      const timer = $('#launch-timer');
      if (timer) timer.textContent = fmtClock(elapsed);
    }
    const mt = $('#session-mini .sm-timer');
    if (mt && !$('#session-mini').classList.contains('hidden')) mt.textContent = fmtClock(elapsed) + ' · ' + t('后台运行中', 'Running in background');
  }

  async function launchGame(id, core, preItem) {
    id = Number(id);
    if (state.launching) return;
    state.launching = true;
    const item = preItem || locateItem(id) || {};
    const preview = {
      game_id: id, title: item.title || t('正在启动游戏', 'Starting game'), platform: item.platform || '', platform_name: item.platform_name || '',
      cover_url: item.cover_url || null, core: core || item.core || '', core_name: (state.home && state.home.cores) ? '' : (item.core_name || ''),
      filename: item.filename || '', status: 'starting', elapsed: 0, started_ts: Math.floor(Date.now() / 1000)
    };
    // Resolve core name from cached detail / cores data if possible.
    if (state.modalDetail && Number(state.modalDetail.id) === id) {
      const c = (state.modalDetail.cores || []).find(x => x.id === (core || state.modalCore));
      if (c) preview.core_name = c.name;
    }
    if (!preview.core_name) preview.core_name = item.core_name || '';
    if (state.modalGameId) closeModal();
    showLaunchOverlay(preview);
    try {
      const res = await post('/api/launch', { id, core: core || undefined });
      if (!res.ok) {
        hideLaunchOverlay();
        handleLaunchError(res);
        return;
      }
      state.session = res.session;
      state.lastHandledSession = null;
      state.overlayRenderedId = null;
      showLaunchOverlay(res.session);
    } catch (e) {
      hideLaunchOverlay();
      toast(t('启动失败：', 'Launch failed: ') + e.message, 'error');
    } finally {
      state.launching = false;
    }
  }

  function handleLaunchError(res) {
    if (res.code === 'busy' && res.active) {
      state.session = res.active;
      showLaunchOverlay(res.active);
      toast(t('已有游戏正在运行，已为你切回当前会话', 'A game is already running — switched back to that session'), 'info');
      return;
    }
    if (res.code === 'missing_core') {
      showDialog({
        type: 'warn', icon: 'cpu', title: t('模拟核心尚未安装', 'Emulator core not installed'),
        message: t(`${res.error || '缺少模拟核心'}。你可以前往「模拟器核心」页面一键安装，安装完成后即可启动游戏。`, `${res.error || 'Missing emulator core'}. You can install it with one click on the Emulator Cores page, then start the game.`),
        actions: [
          { label: t('稍后再说', 'Later'), action: 'close', style: 'ghost' },
          { label: t('去安装核心', 'Install Core'), action: 'go-cores', style: 'primary' }
        ]
      });
      return;
    }
    showDialog({
      type: 'error', icon: 'alert', title: t('无法启动游戏', 'Cannot start game'),
      message: res.error || t('未知错误，请稍后重试。', 'Unknown error. Please try again later.'),
      actions: [{ label: t('知道了', 'Got it'), action: 'close', style: 'primary' }]
    });
  }

  function handleSessionEnd(last) {
    hideLaunchOverlay();
    if (last.status === 'error') {
      const extPlat = ['windows', 'steam', 'stream'].includes(last.platform);
      showDialog({
        type: 'error', icon: 'alert', title: t('游戏未能正常运行', 'The game did not run properly'),
        message: `${last.error || t('程序意外退出', 'The program exited unexpectedly')}。\n\n${t('游戏：', 'Game: ')}${last.title || ''}\n${extPlat ? t('启动方式：', 'Launch method: ') + (last.core_name || last.core || '') : t('核心：', 'Core: ') + (last.core_name || last.core || '')}`,
        actions: extPlat
          ? [{ label: t('知道了', 'Got it'), action: 'close', style: 'primary' }]
          : [
            { label: t('关闭', 'Close'), action: 'close', style: 'ghost' },
            { label: t('打开核心管理', 'Open Core Manager'), action: 'go-cores', style: 'primary' }
          ]
      });
    } else {
      toast(tf('已结束《{title}》 · 本次游玩 {time}', 'Finished “{title}” · played {time}', { title: last.title, time: fmtClock(last.duration_sec) }), 'success', 4200);
    }
    // Refresh library stats and current view.
    loadHome(false).then(() => {
      if (isLibraryView()) loadGames(true);
    });
  }

  async function pollSession() {
    if (state.pollingSession) return;
    state.pollingSession = true;
    try {
      const st = await api('/api/session');
      if (st.active) {
        const changed = !state.session || state.session.id !== st.active.id;
        state.session = st.active;
        if (changed) { state.overlayRenderedId = null; showLaunchOverlay(st.active); }
        else updateLaunchOverlay(st.active);
      } else if (state.session) {
        state.session = null;
        if (st.last && st.last.id !== state.lastHandledSession) {
          state.lastHandledSession = st.last.id;
          handleSessionEnd(st.last);
        } else {
          hideLaunchOverlay();
        }
      }
    } catch (e) { /* backend may be restarting */ }
    finally { state.pollingSession = false; }
  }

  async function stopGame() {
    const btn = $('#launch-stop');
    const txt = $('#launch-state-text');
    if (btn) { btn.disabled = true; btn.innerHTML = `<span class="spinner"></span>${t('正在保存并退出…', 'Saving and exiting…')}`; }
    if (txt) txt.textContent = t('正在保存并退出…', 'Saving and exiting…');
    try {
      const res = await post('/api/session/stop', {});
      if (!res.ok) toast(res.error || t('结束游戏失败', 'Failed to end the game'), 'error');
    } catch (e) {
      toast(t('结束游戏失败：', 'Failed to end the game: ') + e.message, 'error');
    }
  }

  async function focusGame() {
    try {
      const res = await post('/api/session/focus', {});
      if (!res.ok) toast(t('无法切回游戏窗口，请使用 Alt+Tab', 'Cannot switch back to the game window. Use Alt+Tab.'), 'warn', 2600);
    } catch (e) { /* ignore */ }
  }

  // ------------------------------------------------------------------ scan overlay
  const PHASE_LABEL = {
    idle: ['准备扫描…', 'Preparing scan…'], starting: ['准备扫描…', 'Preparing scan…'],
    prepare: ['准备 BIOS 与路径索引', 'Preparing BIOS and path index'],
    metadata: ['解析游戏元数据', 'Parsing game metadata'],
    walk: ['扫描 ROM 文件', 'Scanning ROM files'],
    hash: ['分析 ROM 内容指纹', 'Hashing ROM content'],
    index: ['整理游戏资料与封面', 'Indexing metadata and covers'],
    save: ['写入游戏库', 'Writing library database'],
    done: ['扫描完成', 'Scan complete']
  };
  function phaseLabel(phase) {
    const p = PHASE_LABEL[phase];
    return p ? t(p[0], p[1]) : (phase || '');
  }

  function scanProgressPct(s) {
    if (!s.total || s.total <= 1) return 0;
    if (!['hash', 'index', 'save'].includes(s.phase)) return 0;
    return Math.max(0, Math.min(100, Math.round((s.done || 0) / s.total * 100)));
  }

  function renderScanOverlay(s) {
    const el = $('#scan-overlay');
    if (!el || el.classList.contains('hidden')) return;
    const err = s.error;
    const running = s.running;
    const pct = scanProgressPct(s);
    const indeterminate = running && pct === 0;
    if (err) {
      el.innerHTML = `<div class="scan-card">
        <div class="scan-rings"><i></i><i></i><i></i><b>!</b></div>
        <h3 class="scan-title">${t('扫描遇到问题', 'Scan encountered a problem')}</h3>
        <div class="scan-error">${esc(err)}</div>
        <div class="scan-actions">
          <button class="btn ghost" id="scan-close">${t('关闭', 'Close')}</button>
          <button class="btn primary" id="scan-go-settings">${icon('settings')}${t('前往设置', 'Open Settings')}</button>
        </div>
      </div>`;
      gpAfterRender();
      return;
    }
    el.innerHTML = `<div class="scan-card">
      <div class="scan-rings"><i></i><i></i><i></i><b>${running ? (pct || '···') : '✓'}</b></div>
      <h3 class="scan-title">${running ? t('正在整理游戏库', 'Building your library') : t('游戏库已就绪', 'Library ready')}</h3>
      <div class="scan-msg">${esc(s.message || phaseLabel(s.phase) || t('正在扫描…', 'Scanning…'))}</div>
      <div class="scan-bar ${indeterminate ? 'indeterminate' : ''}"><span style="width:${indeterminate ? 38 : pct}%"></span></div>
      <div class="scan-nums"><span>${esc(phaseLabel(s.phase))}</span><span>${s.total > 1 ? `${fmtNum(s.done)} / ${fmtNum(s.total)}` : ''}${pct ? ` · ${pct}%` : ''}</span></div>
      <div class="scan-note">${t('正在识别各平台 ROM、解析本地 gamelist 元数据与封面，并按内容去重。首次扫描约需几十秒，之后的增量扫描会快得多；扫描期间不会修改你的 ROM 文件。', 'Detecting ROMs on every platform, reading local gamelist metadata and covers, and deduplicating by content. The first scan may take a while; incremental scans are much faster. Your ROM files are never modified.')}</div>
    </div>`;
  }

  function shouldDeferScanOverlay() {
    if (state.wizard) return true;
    return !((state.settings || {}).wizard_done) && !(state.stats && state.stats.total);
  }

  function showScanOverlay() {
    const el = $('#scan-overlay');
    state.scanOverlayVisible = true;
    el.classList.remove('hidden');
    renderScanOverlay(state.scan || { running: true, phase: 'starting', done: 0, total: 0, message: t('准备扫描…', 'Preparing scan…') });
    startScanPolling();
    gpAfterRender();
  }

  function hideScanOverlay() {
    state.scanOverlayVisible = false;
    const el = $('#scan-overlay');
    el.classList.add('hidden');
    el.innerHTML = '';
    clearTimeout(state.scanPollTimer);
    gpAfterRender();
  }

  function startScanPolling() {
    clearTimeout(state.scanPollTimer);
    const tick = async () => {
      try {
        const s = await api('/api/scan/status');
        state.scan = s;
        updateSidebar();
        if (state.scanOverlayVisible) renderScanOverlay(s);
        if (s.running) {
          state.scanPollTimer = setTimeout(tick, 650);
          return;
        }
        // finished
        if (s.error) {
          if (shouldDeferScanOverlay()) return;
          state.scanOverlayVisible = true;
          if ($('#scan-overlay').classList.contains('hidden')) { $('#scan-overlay').classList.remove('hidden'); }
          renderScanOverlay(s);
          return;
        }
        const summary = s.summary;
        if (state.scanOverlayVisible) {
          hideScanOverlay();
          if (summary) toast(tf('扫描完成：共 {total} 个 ROM，去重后 {visible} 款可玩 · {covers} 个封面 · 耗时 {elapsed}s', 'Scan complete: {total} ROMs, {visible} playable after dedupe · {covers} covers · {elapsed}s', { total: fmtNum(summary.total), visible: fmtNum(summary.visible), covers: fmtNum(summary.covers), elapsed: summary.elapsed }), 'success', 5200);
        }
        await loadHome(false);
        if (isLibraryView()) loadGames(true);
        if (state.view === 'cores') loadCores(false);
        if (state.view === 'settings') renderSettings();
      } catch (e) {
        state.scanPollTimer = setTimeout(tick, 1200);
      }
    };
    tick();
  }

  async function startManualScan() {
    if (state.scan && state.scan.running) { showScanOverlay(); return; }
    state.scan = Object.assign({}, state.scan, { running: true, phase: 'starting', done: 0, total: 0, message: t('准备扫描…', 'Preparing scan…'), error: null });
    updateSidebar();
    showScanOverlay();
    try {
      const res = await post('/api/scan', {});
      if (res.scan) { state.scan = res.scan; renderScanOverlay(res.scan); }
      startScanPolling();
    } catch (e) {
      hideScanOverlay();
      toast(t('无法开始扫描：', 'Cannot start scan: ') + e.message, 'error');
    }
  }

  // ------------------------------------------------------------------ cores view
  async function loadCores(showLoading) {
    if (showLoading && state.view === 'cores') {
      $('#view-cores').innerHTML = `<div class="page-hero"><div class="page-hero-main"><h2>${t('模拟器核心与运行时', 'Emulator Cores & Runtime')}</h2><p>${t('正在读取核心状态…', 'Loading core status…')}</p></div></div><div class="cores-grid">${Array.from({ length: 6 }).map(() => `<div class="core-card"><div class="skeleton sk-line" style="height:20px;width:55%"></div><div class="skeleton sk-line" style="height:12px;width:100%"></div><div class="skeleton sk-line" style="height:12px;width:80%"></div></div>`).join('')}</div>`;
    }
    try {
      const data = await api('/api/cores');
      state.cores = data;
      const downloading = !!data.downloading;
      if (state.coresWereDownloading && !downloading) {
        // a batch of downloads just finished
        loadHome(false).catch(() => {});
      }
      state.coresWereDownloading = downloading;
      if (state.view === 'cores') renderCores();
      clearTimeout(state.corePollTimer);
      if (downloading) state.corePollTimer = setTimeout(() => loadCores(false), 1300);
    } catch (e) {
      if (state.view === 'cores') {
        $('#view-cores').innerHTML = emptyState({ icon: 'alert', title: t('无法读取核心信息', 'Failed to load core information'), desc: e.message, actions: `<button class="btn primary" data-action="retry-cores">${icon('refresh')}${t('重试', 'Retry')}</button>` });
      }
    }
  }

  function renderCores() {
    const data = state.cores;
    const view = $('#view-cores');
    if (!data) return;
    const cores = data.cores || [];
    const sum = data.summary || {};
    const rt = data.runtime || {};
    const bios = data.bios || [];
    const biosOk = bios.filter(b => b.ok).length;
    const missing = sum.missing || [];
    const installedCount = sum.installed || 0, total = sum.total || cores.length;

    const cards = cores.map(c => {
      const dl = c.download || {};
      const downloading = dl.status === 'downloading';
      const failed = dl.status === 'error';
      const cls = c.installed ? 'installed' : 'missing';
      const badge = c.installed ? `<span class="badge ok">${t('已安装', 'Installed')}</span>` : downloading ? `<span class="badge accent">${t('下载中', 'Downloading')}</span>` : failed ? `<span class="badge err">${t('下载失败', 'Download failed')}</span>` : `<span class="badge warn">${t('未安装', 'Not installed')}</span>`;
      const btn = downloading
        ? `<button class="btn sm ghost" disabled><span class="spinner"></span>${t('下载中…', 'Downloading…')}</button>`
        : `<button class="btn sm ${c.installed ? 'ghost' : 'primary'}" data-core-install="${c.id}">${icon(c.installed ? 'refresh' : 'download')}${c.installed ? t('重新安装', 'Reinstall') : t('安装核心', 'Install Core')}</button>`;
      return `<div class="core-card ${cls}">
        <div class="core-top">
          <div class="core-id">
            <div class="core-badge">${icon('cpu')}</div>
            <div><div class="core-name">${esc(c.name)}</div><div class="core-code">${esc(c.id)}_libretro${c.size ? ' · ' + fmtSize(c.size) : ''}</div></div>
          </div>
          ${badge}
        </div>
        <div class="core-desc">${esc(c.desc || '')}</div>
        ${failed ? `<div class="core-error">${esc(dl.error || t('下载失败，请检查网络后重试', 'Download failed. Check your network and try again.'))}</div>` : ''}
        <div class="core-foot">
          <div class="core-plats">${(c.platform_names || []).slice(0, 4).map(n => `<span class="tag solid">${esc(n)}</span>`).join('') || `<span class="tag solid">${t('备用核心', 'Alternative core')}</span>`}</div>
          ${btn}
        </div>
      </div>`;
    }).join('');

    const biosRows = bios.map(b => `<div class="bios-row">
      <div><div class="bn">${esc(b.name)}</div><div class="bf">${(b.required || []).join(' · ')}</div></div>
      ${b.ok ? `<span class="badge ok">${icon('check')}${t('已就绪', 'Ready')}</span>` : `<span class="badge warn" title="${esc((b.missing || []).join(t('、', ', ')))}">${tf('缺少 {n} 项', '{n} missing', { n: b.missing.length })}</span>`}
    </div>`).join('');

    const kvs = [
      [t('RetroArch 版本', 'RetroArch version'), rt.version || '—'], [t('视频驱动', 'Video driver'), (rt.driver || (isWinPlatform() ? 'd3d11' : 'gl')).toUpperCase()],
      [t('RetroArch 路径', 'RetroArch path'), rt.exe_path || t('未检测到', 'Not found')],
      [t('核心目录', 'Cores folder'), rt.cores_dir || '—'], [t('BIOS 系统目录', 'BIOS system folder'), rt.system_dir || '—'],
      [t('ROM 根目录', 'ROM root folders'), (rt.rom_roots && rt.rom_roots.length ? rt.rom_roots.join(state.lang === 'en' ? '; ' : '；') : (rt.rom_root || t('未设置', 'Not set')))],
      [t('中文路径兼容', 'Non-ASCII path support'), (rt.link_dir_exists && rt.junction_ok) ? t('已启用（ASCII 硬链接索引）', 'Enabled (ASCII hardlink index)') : t('尚未初始化', 'Not initialized')],
      [t('硬链接索引目录', 'Hardlink index folder'), rt.link_dir || '—']
    ].map(kv => `<div class="kv"><span class="k">${esc(kv[0])}</span><span class="v">${esc(kv[1])}</span></div>`).join('');

    const unsupported = data.unsupported || [];
    const unsupportedHtml = unsupported.length ? `<div class="panel" style="margin-top:18px">
      <h3 class="panel-title">${icon('info')}${t('待支持平台', 'Platforms Not Yet Supported')}</h3>
      <div class="unsupported-list">${unsupported.map(u => `<div class="unsupported-row"><div><div class="un">${esc(u.name)} <span class="tag solid" style="margin-left:4px">${esc(u.folder)}</span></div><div class="ur">${esc(u.reason)}</div></div><span class="badge soft">${tf('{n} 项', '{n} items', { n: fmtNum(u.count) })}</span></div>`).join('')}</div>
      <div class="scan-note" style="margin-top:12px">${t('以上目录仍保留在你的 ROM 文件夹中，RetroX Win 不会修改它们。主流家用机、掌机与街机平台已全部适配，可直接游玩。', 'These folders stay untouched in your ROM directory — RetroX Win never modifies them. All major console, handheld and arcade platforms are supported and ready to play.')}</div>
    </div>` : '';

    view.innerHTML = `<div class="page-hero">
      <div class="page-hero-main">
        <h2>${icon('cpu')} ${t('模拟器核心与运行时', 'Emulator Cores & Runtime')}</h2>
        <p>${t('RetroX Win 以 libretro 核心为后端，通过 RetroArch 运行游戏。核心与 BIOS 全部在本地离线调用，不需要联网即可游玩；下方可查看安装状态、补装核心或检查 BIOS。', 'RetroX Win runs games through RetroArch with libretro cores. Cores and BIOS are loaded locally and work offline. Check installation status, install missing cores or verify BIOS below.')}</p>
        <div class="hero-kpis">
          <div class="hero-kpi"><b>${installedCount} / ${total}</b><span>${t('核心已安装', 'Cores installed')}</span></div>
          <div class="hero-kpi"><b>${biosOk} / ${bios.length}</b><span>${t('BIOS 平台就绪', 'BIOS platforms ready')}</span></div>
          <div class="hero-kpi"><b>${esc(rt.version || '—')}</b><span>${t('RetroArch 版本', 'RetroArch version')}</span></div>
          <div class="hero-kpi"><b>${rt.exe_exists ? t('正常', 'OK') : t('缺失', 'Missing')}</b><span>${t('运行时状态', 'Runtime status')}</span></div>
        </div>
      </div>
      <div class="page-hero-actions">
        ${missing.length ? `<button class="btn primary" id="btn-install-all">${icon('download')}${tf('一键安装缺失核心（{n}）', 'Install Missing Cores ({n})', { n: missing.length })}</button>` : `<span class="badge ok" style="height:38px;padding:0 16px;font-size:13px">${icon('check')}${t('全部核心已就绪', 'All cores ready')}</span>`}
      </div>
    </div>
    <div class="section-head" style="margin-bottom:12px"><h2 class="section-title"><span class="bar"></span>${t('核心列表', 'Core List')}<span class="count">${tf('{n} 个', '{n} total', { n: total })}</span></h2></div>
    <div class="cores-grid">${cards}</div>
    <div class="two-col">
      <div class="panel">
        <h3 class="panel-title">${icon('shield')}${t('BIOS 文件检查', 'BIOS File Check')}</h3>
        <div class="bios-list">${biosRows || `<div class="scan-note">${t('没有需要检查的 BIOS。', 'No BIOS files to check.')}</div>`}</div>
        <div class="scan-note">${t('RetroX Win 会自动把 ROM 目录 <b>bios/</b> 中的 BIOS 文件复制到 ASCII 系统目录，避免中文路径导致核心读取失败。', 'RetroX Win copies BIOS files from <b>bios/</b> in your ROM folder into an ASCII system folder so non-ASCII paths never break core loading.')}</div>
      </div>
      <div class="panel">
        <h3 class="panel-title">${icon('monitor')}${t('运行时与路径', 'Runtime & Paths')}</h3>
        <div class="kv-list">${kvs}</div>
        <div class="btn-row">
          <button class="btn ghost sm" data-open-folder="runtime">${icon('folder')}${t('打开运行时目录', 'Open Runtime Folder')}</button>
          <button class="btn ghost sm" data-open-folder="logs">${icon('folder')}${t('打开日志目录', 'Open Logs Folder')}</button>
        </div>
      </div>
    </div>
    ${unsupportedHtml}`;
    gpAfterRender();
  }

  async function installCore(core) {
    try {
      const res = await post('/api/cores/install', { core });
      if (!res.ok) { toast(res.error || t('无法开始下载', 'Cannot start download'), 'error'); return; }
      const c = (state.cores && state.cores.cores || []).find(x => x.id === core);
      toast(tf('开始下载核心：{name}', 'Downloading core: {name}', { name: c ? c.name : core }), 'info', 2400);
      await loadCores(false);
    } catch (e) { toast(t('下载失败：', 'Download failed: ') + e.message, 'error'); }
  }

  async function installAllCores() {
    try {
      const res = await post('/api/cores/install', { all: true });
      if (!res.ok) { toast(res.error || t('无法开始下载', 'Cannot start download'), 'error'); return; }
      toast(tf('已开始安装 {n} 个缺失核心，请稍候…', 'Installing {n} missing cores, please wait…', { n: res.started.length }), 'info', 3200);
      await loadCores(false);
    } catch (e) { toast(t('下载失败：', 'Download failed: ') + e.message, 'error'); }
  }

  // ------------------------------------------------------------------ first-run setup wizard
  function wizardHtml() {
    const w = state.wizard || {};
    const step = w.step || 1;
    const steps = [
      [1, t('选择 ROM 目录', 'Choose ROM Folder')],
      [2, t('扫描游戏库', 'Scan Library')],
      [3, t('自动抓取封面', 'Fetch Covers')]
    ];
    const stepBar = `<div class="wiz-steps">${steps.map(s => `<div class="wiz-step ${step === s[0] ? 'active' : ''} ${step > s[0] ? 'done' : ''}"><b>${step > s[0] ? icon('check') : s[0]}</b><span>${esc(s[1])}</span></div>`).join('')}</div>`;
    let body = '';
    if (step === 1) {
      body = `<p class="wiz-desc">${t('欢迎使用 RetroX Win！首先请选择存放 ROM 的根目录（目录内按平台分文件夹，如 nes、snes、gba、psx 等）。不会修改或移动你的文件。', 'Welcome to RetroX Win! First choose the root folder that stores your ROMs (organized in platform folders such as nes, snes, gba, psx). Your files are never modified or moved.')}</p>
        <div class="input-row"><input class="text-input" id="wiz-rom-dir" type="text" placeholder="${t('例如 F:\\ROMS分类下载', 'e.g. F:\\ROMS')}" spellcheck="false" value="${esc(w.romDir || '')}"><button class="btn ghost" id="wiz-pick">${icon('folder')}${t('浏览…', 'Browse…')}</button></div>
        <div class="wiz-actions"><button class="btn ghost" id="wiz-skip">${t('跳过向导', 'Skip')}</button><button class="btn primary" id="wiz-next">${t('下一步', 'Next')} →</button></div>`;
    } else if (step === 2) {
      const box = w.scanning
        ? `<div class="wiz-progress"><span class="spinner"></span><span>${esc(w.scanMsg || t('正在扫描…', 'Scanning…'))}</span></div>`
        : (w.scanDone
          ? `<div class="bios-box ok">${icon('check')}<div>${tf('扫描完成：发现 {n} 款游戏，覆盖 {p} 个平台。', 'Scan complete: {n} games across {p} platforms.', { n: fmtNum(w.found || 0), p: fmtNum(w.platforms || 0) })}</div></div>`
          : `<div class="scan-note">${t('点击「开始扫描」建立游戏库。', 'Click “Start Scan” to build your library.')}</div>`);
      body = `<p class="wiz-desc">${tf('将扫描目录 <b>{dir}</b> 中的游戏并建立索引，扫描时间取决于 ROM 数量。', 'Scanning <b>{dir}</b> and building the library index. Time depends on the number of ROMs.', { dir: esc(w.romDir || '') })}</p>
        <div class="wiz-scan-box" id="wiz-scan-box">${box}</div>
        <div class="wiz-actions"><button class="btn ghost" id="wiz-back">${t('上一步', 'Back')}</button>${w.scanDone ? `<button class="btn ghost" id="wiz-scan">${icon('refresh')}${t('重新扫描', 'Rescan')}</button><button class="btn primary" id="wiz-next">${t('下一步', 'Next')} →</button>` : `<button class="btn primary" id="wiz-scan" ${w.scanning ? 'disabled' : ''}>${icon('refresh')}${t('开始扫描', 'Start Scan')}</button>`}</div>`;
    } else {
      body = `<p class="wiz-desc">${t('游戏库已准备好！可以为缺少封面的游戏自动搜索并下载封面（后台进行，不影响使用）。', 'Your library is ready! You can automatically search and download covers for games without artwork (runs in the background).')}</p>
        <div class="wiz-cover-opt"><label class="check-inline"><input type="checkbox" id="wiz-auto-covers" ${w.autoFetch !== false ? 'checked' : ''}> ${t('完成后在后台自动抓取缺失封面', 'Fetch missing covers in the background after finishing')}</label></div>
        <div class="wiz-actions"><button class="btn ghost" id="wiz-skip">${t('完成，暂不抓取', 'Finish without fetching')}</button><button class="btn primary" id="wiz-finish">${icon('check')}${t('完成并进入游戏库', 'Finish & Open Library')}</button></div>`;
    }
    return `<div class="wiz-head"><span class="wiz-ic">${icon('sparkles')}</span><div><h2>${t('首次设置向导', 'Setup Wizard')}</h2><p>${tf('只需三步即可开始游玩（{s}/3）', 'Three quick steps to start playing ({s}/3)', { s: step })}</p></div></div>${stepBar}${body}`;
  }

  function showWizard(step) {
    if (!state.wizard) state.wizard = { step: step || 1, romDir: '', scanning: false, scanDone: false, autoFetch: true };
    state.wizard.step = step || state.wizard.step || 1;
    document.body.classList.add('modal-open');
    renderWizard();
  }

  function renderWizard() {
    const root = $('#modal-root');
    if (!root || !state.wizard) return;
    root.innerHTML = `<div class="modal-backdrop wizard-backdrop"><div class="dialog-card wizard-card" role="dialog" aria-modal="true">${wizardHtml()}</div></div>`;
    gpAfterRender();
  }

  async function pickWizardDir() {
    try {
      const res = await post('/api/pick', { mode: 'folder', title: t('选择 ROM 根目录', 'Choose ROM root folder') });
      if (res && res.ok && res.path) { state.wizard.romDir = res.path; renderWizard(); }
    } catch (e) { toast(e.message, 'error'); }
  }

  function wizardNext() {
    const w = state.wizard;
    if (!w) return;
    if (w.step === 1) {
      const inp = $('#wiz-rom-dir');
      const val = ((inp && inp.value) || '').trim();
      if (!val) { toast(t('请先选择或填写 ROM 目录', 'Please choose or enter a ROM folder first'), 'warn'); return; }
      w.romDir = val;
      w.step = 2;
      renderWizard();
    } else if (w.step === 2) {
      if (!w.scanDone) return;
      w.step = 3;
      renderWizard();
    }
  }

  async function wizardScan() {
    const w = state.wizard;
    if (!w || w.scanning) return;
    w.scanning = true; w.scanDone = false;
    w.scanMsg = t('正在保存目录并开始扫描…', 'Saving folder and starting scan…');
    renderWizard();
    try {
      const res = await post('/api/settings', { rom_roots: [w.romDir], start_scan: false });
      if (!res || !res.ok) throw new Error((res && res.error) || t('保存 ROM 目录失败', 'Failed to save ROM folder'));
      state.settings = res.settings || state.settings;
      const sr = await post('/api/scan', {});
      if (!sr || sr.ok === false) throw new Error((sr && sr.error) || t('无法开始扫描', 'Cannot start scan'));
      if (sr.scan) state.scan = sr.scan;
    } catch (e) {
      w.scanning = false; renderWizard(); toast(t('扫描失败：', 'Scan failed: ') + e.message, 'error'); return;
    }
    const poll = async () => {
      if (state.wizard !== w) return;
      let st;
      try { st = await api('/api/scan/status'); } catch (e) { setTimeout(poll, 800); return; }
      if (st.running) {
        w.scanMsg = t('正在扫描游戏库…', 'Scanning library…') + (st.total ? ` (${fmtNum(st.done || 0)} / ${fmtNum(st.total)})` : '');
        const box = $('#wiz-scan-box');
        if (box) box.innerHTML = `<div class="wiz-progress"><span class="spinner"></span><span>${esc(w.scanMsg)}</span></div>`;
        setTimeout(poll, 600);
      } else if (st.error) {
        w.scanning = false; w.scanDone = false;
        renderWizard();
        toast(t('扫描失败：', 'Scan failed: ') + st.error, 'error');
      } else {
        w.scanning = false; w.scanDone = true;
        const sum = st.summary || {};
        w.found = sum.visible != null ? sum.visible : (sum.total || 0);
        w.platforms = sum.platforms || 0;
        renderWizard();
      }
    };
    setTimeout(poll, 500);
  }

  async function wizardSkip() {
    try { await post('/api/settings', { wizard_done: true }); } catch (e) { /* ignore */ }
    state.wizard = null;
    closeModal();
    await loadHome(true);
    handleRoute();
    toast(t('已跳过首次设置向导，可随时在设置中重新运行', 'Setup wizard skipped. You can run it again from Settings.'), 'info', 2600);
  }

  async function wizardFinish() {
    const w = state.wizard;
    const chk = $('#wiz-auto-covers');
    const auto = chk ? chk.checked : true;
    try {
      const res = await post('/api/settings', { wizard_done: true, auto_cover_fetch: auto });
      if (res && res.settings) state.settings = res.settings;
    } catch (e) { /* ignore */ }
    state.wizard = null;
    closeModal();
    await loadHome(true);
    await handleRoute();
    if (auto) {
      try {
        const r = await post('/api/covers/start', { force: false });
        if (r && r.ok) {
          state.covers.status = r.status || state.covers.status;
          if (r.queued) { state.covers.wasRunning = true; startCoversPolling(); }
        }
      } catch (e) { /* ignore */ }
    }
    navigate('#/library');
    toast(t('设置完成，欢迎使用 RetroX Win！', 'Setup complete. Welcome to RetroX Win!'), 'success', 3200);
  }

  // ------------------------------------------------------------------ backup / update / diagnostics / saves
  function confirmAction(title, message, fn, okLabel) {
    const keepDetail = (state.modalGameId && state.modalDetail) ? state.modalDetail : null;
    state.confirmReturn = keepDetail;
    state.confirmReturnFocusKey = gpFocusDescriptor(state.gp.focusEl);
    state.dialogConfirm = async () => {
      try {
        await fn();
      } finally {
        // 确认弹窗会替换详情弹窗内容：操作完成后回到详情页
        state.confirmReturn = null;
        state.confirmReturnFocusKey = '';
        if (keepDetail && !state.modalGameId) {
          state.modalGameId = keepDetail.id;
          state.modalDetail = keepDetail;
          state.modalSaves = null;
          document.body.classList.add('modal-open');
          renderDetail(keepDetail);
          if (!keepDetail.external) loadDetailSaves(keepDetail.id);
        }
      }
    };
    showDialog({
      type: 'warn', icon: 'alert', title, message,
      actions: [
        { label: t('取消', 'Cancel'), action: 'close', style: 'ghost' },
        { label: okLabel || t('确定', 'Confirm'), action: 'confirm', style: 'primary' }
      ]
    });
  }

  function backupCardHtml() {
    const b = state.backups || {};
    const items = b.backups || [];
    const snaps = b.snapshots || [];
    const last = b.last;
    const list = items.length ? items.map(it => {
      const pre = it.kind && String(it.kind).indexOf('pre-restore') >= 0;
      return `<div class="backup-row">
        <div class="backup-main"><span class="backup-ic">${icon('save')}</span>
          <div><div class="backup-name">${esc(it.name)}</div>
            <div class="backup-sub">${esc(fmtRelative(it.created_at || it.time))} · ${fmtSize(it.size)}${it.include_covers ? ' · ' + t('含封面缓存', 'with covers') : ''}${pre ? ' · ' + t('还原前自动备份', 'auto pre-restore') : ''}</div></div></div>
        <div class="backup-actions">
          <a class="btn ghost sm" href="${esc(it.url)}" download>${icon('download')}${t('下载', 'Download')}</a>
          <button class="btn ghost sm" data-restore-backup="${esc(it.name)}">${icon('refresh')}${t('还原', 'Restore')}</button>
          <button class="btn ghost sm danger" data-delete-backup="${esc(it.name)}">${icon('trash')}${t('删除', 'Delete')}</button>
        </div>
      </div>`;
    }).join('') : `<div class="ext-empty">${t('还没有备份，点击上方按钮创建第一份备份。', 'No backups yet. Use the button above to create your first backup.')}</div>`;
    const snapList = snaps.length
      ? snaps.map(s => `<span class="snap-chip" title="${esc(s.time)}">${icon('clock')}${esc(String(s.name).replace(/^retrox-/, '').replace(/\.db$/, ''))}<i>${fmtSize(s.size)}</i></span>`).join('')
      : `<span class="muted">${t('暂无数据库快照', 'No database snapshots yet')}</span>`;
    return `<p class="setting-desc">${t('一键打包备份存档（data/saves）、即时存档（data/states）、截图、游戏库数据库与设置。备份保存在 data/backups，可随时还原；每天首次启动时还会自动为数据库生成快照并保留最近 7 份。', 'Back up saves (data/saves), save states (data/states), screenshots, the library database and settings in one archive under data/backups, and restore any time. A daily database snapshot is also kept automatically (last 7).')}</p>
      <div class="btn-row"><label class="check-inline"><input type="checkbox" id="backup-include-covers"> ${t('同时备份封面缓存（文件较多、体积较大）', 'Include cover cache (larger)')}</label></div>
      <div class="btn-row">
        <button class="btn primary sm" id="btn-backup-create" ${state.backupBusy ? 'disabled' : ''}>${state.backupBusy ? `<span class="spinner sm"></span>${t('正在备份…', 'Backing up…')}` : `${icon('save')}${t('一键备份数据与存档', 'Back Up Data & Saves')}`}</button>
        <button class="btn ghost sm" data-open-folder="backups">${icon('folder')}${t('打开备份目录', 'Open Backup Folder')}</button>
        <button class="btn ghost sm" id="btn-backup-refresh">${icon('refresh')}${t('刷新', 'Refresh')}</button>
      </div>
      <div class="scan-note">${last ? tf('最近备份：<b>{name}</b>（{time} · {size}），共 {n} 份备份。', 'Latest backup: <b>{name}</b> ({time} · {size}), {n} backups in total.', { name: esc(last.name), time: esc(fmtRelative(last.created_at || last.time)), size: fmtSize(last.size), n: fmtNum(items.length) }) : t('当前还没有备份。', 'No backups yet.')}</div>
      <div class="backup-list">${list}</div>
      <label class="field-label">${t('数据库每日快照（保留最近 7 份）', 'Daily database snapshots (last 7 kept)')}</label>
      <div class="snap-list">${snapList}</div>`;
  }

  async function loadBackupInfo() {
    try {
      const res = await api('/api/backup/list');
      if (res && res.ok !== false) state.backups = res;
    } catch (e) { /* ignore */ }
    const box = $('#backup-card');
    if (box && state.view === 'settings') box.innerHTML = backupCardHtml();
    gpAfterRender();
  }

  async function createBackup() {
    if (state.backupBusy) return;
    const inc = $('#backup-include-covers');
    state.backupBusy = true;
    const box = $('#backup-card');
    if (box) box.innerHTML = backupCardHtml();
    try {
      const res = await post('/api/backup/create', { include_covers: !!(inc && inc.checked) });
      state.backupBusy = false;
      if (!res.ok) { toast(res.error || t('备份失败', 'Backup failed'), 'error'); if (box) box.innerHTML = backupCardHtml(); return; }
      state.backups = Object.assign({}, state.backups || {}, { backups: res.backups || [], last: { name: res.name, size: res.size, created_at: res.created_at, time: res.created_at } });
      try { const l = await api('/api/backup/list'); if (l && l.ok !== false) state.backups = l; } catch (e) {}
      if (box) box.innerHTML = backupCardHtml();
      toast(tf('备份完成：{name}（{size}）', 'Backup created: {name} ({size})', { name: res.name, size: fmtSize(res.size) }), 'success', 3200);
    } catch (e) {
      state.backupBusy = false;
      if (box) box.innerHTML = backupCardHtml();
      toast(t('备份失败：', 'Backup failed: ') + e.message, 'error');
    }
  }

  function restoreBackup(name) {
    confirmAction(t('还原备份', 'Restore Backup'),
      tf('将使用备份 {name} 覆盖当前的存档、即时存档、截图、数据库与设置（还原前会自动保存一份当前数据）。确定继续吗？', 'Restoring {name} will overwrite current saves, save states, screenshots, database and settings (a safety backup is created first). Continue?', { name }),
      async () => {
        try {
          const res = await post('/api/backup/restore', { name });
          if (!res.ok) { toast(res.error || t('还原失败', 'Restore failed'), 'error'); return; }
          toast(res.message || t('备份已还原', 'Backup restored'), 'success', 3600);
          await loadHome(false);
          await loadBackupInfo();
          if (state.view === 'settings') renderSettings();
          if (isLibraryView()) loadGames(true);
        } catch (e) { toast(t('还原失败：', 'Restore failed: ') + e.message, 'error'); }
      }, t('还原', 'Restore'));
  }

  function deleteBackup(name) {
    confirmAction(t('删除备份', 'Delete Backup'),
      tf('确定删除备份 {name} 吗？此操作无法撤销。', 'Delete backup {name}? This cannot be undone.', { name }),
      async () => {
        try {
          const res = await post('/api/backup/delete', { name });
          if (!res.ok) { toast(res.error || t('删除失败', 'Delete failed'), 'error'); return; }
          state.backups = Object.assign({}, state.backups || {}, { backups: res.backups || [] });
          await loadBackupInfo();
          toast(t('备份已删除', 'Backup deleted'), 'success', 2000);
        } catch (e) { toast(t('删除失败：', 'Delete failed: ') + e.message, 'error'); }
      }, t('删除', 'Delete'));
  }

  function updateCardHtml() {
    const s = state.settings || {};
    const u = state.update;
    let status = `<div class="scan-note">${t('点击「检查更新」获取最新版本信息。', 'Click “Check for updates” to get the latest version info.')}</div>`;
    if (u) {
      if (!u.configured) {
        status = `<div class="scan-note">${t('尚未配置更新清单地址。可填写发布页提供的 version.json 地址，或指向本地 / 共享目录中的 version.json 文件。', 'No update manifest configured yet. Enter the version.json URL from the release page, or point to a local/shared version.json file.')}</div>`;
      } else if (!u.ok) {
        status = `<div class="bios-box warn">${icon('alert')}<div>${esc(u.error || t('检查更新失败', 'Update check failed'))}</div></div>`;
      } else if (u.has_update) {
        const ignored = !!u.ignored;
        status = `<div class="update-box has-update">
          <div class="update-head">${icon('sparkles')}<b>${tf('发现新版本 v{latest}', 'New version v{latest} available', { latest: esc(u.latest) })}</b><span class="badge accent">${tf('当前 v{cur}', 'Current v{cur}', { cur: esc(u.current) })}</span></div>
          ${u.published_at ? `<div class="update-time">${tf('发布时间：{t}', 'Published: {t}', { t: esc(u.published_at) })}</div>` : ''}
          ${u.notes ? `<div class="update-notes">${esc(u.notes)}</div>` : ''}
          ${ignored ? `<div class="scan-note">${t('已忽略此版本，不再主动提示。', 'This version is ignored and will not be prompted again.')}</div>` : ''}
          <div class="btn-row">
            <button class="btn primary sm" id="btn-update-open">${icon('download')}${t('下载更新', 'Download Update')}</button>
            ${u.sha256 ? `<span class="update-sha" title="${t('SHA256 校验值', 'SHA256 checksum')}">SHA256: ${esc(u.sha256)}</span>` : ''}
            ${!ignored ? `<button class="btn ghost sm" id="btn-update-ignore">${t('忽略此版本', 'Ignore this version')}</button>` : ''}
          </div>
        </div>`;
      } else {
        status = `<div class="bios-box ok">${icon('check')}<div>${tf('当前已是最新版本 v{ver}（检查时间：{time}）。', 'You are on the latest version v{ver} (checked {time}).', { ver: esc(u.current), time: esc(fmtRelative(u.checked_at)) })}</div></div>`;
      }
    }
    return `<p class="setting-desc">${t('从远程或共享目录的版本清单检查是否有新版本，展示更新说明并引导下载安装包。', 'Check a remote or shared version manifest for newer releases, show release notes and guide you to the download.')}</p>
      ${toggleRow(t('启动时自动检查更新', 'Check for updates on startup'), t('开启后每次启动会在后台读取一次更新清单；离线或未配置更新源时不会打扰。', 'When on, the manifest is read once in the background at startup. Offline or unconfigured feeds stay silent.'), 'update_check', s.update_check !== false)}
      <label class="field-label" for="set-update-feed">${t('更新清单地址（version.json 的网址或本地/共享路径）', 'Update manifest (URL or local/shared path to version.json)')}</label>
      <div class="input-row">
        <input class="text-input" id="set-update-feed" type="text" value="${esc(s.update_feed || '')}" placeholder="${t('例如 https://example.com/retrox/version.json 或 G:\\retrox\\version.json', 'e.g. https://example.com/retrox/version.json or G:\\retrox\\version.json')}" spellcheck="false">
        <button class="btn ghost" id="set-save-update-feed">${icon('check')}${t('保存', 'Save')}</button>
        <button class="btn primary" id="btn-check-update" ${state.updateChecking ? 'disabled' : ''}>${state.updateChecking ? `<span class="spinner sm"></span>${t('检查中…', 'Checking…')}` : `${icon('refresh')}${t('检查更新', 'Check for Updates')}`}</button>
      </div>
      <div class="update-status">${status}</div>`;
  }

  async function checkUpdate(force, silent) {
    if (state.updateChecking) return null;
    state.updateChecking = true;
    const box = $('#update-card');
    if (box && state.view === 'settings') box.innerHTML = updateCardHtml();
    try {
      const res = await post('/api/update/check', { force: !!force });
      state.update = res;
      state.updateChecking = false;
      if (box && state.view === 'settings') box.innerHTML = updateCardHtml();
      if (!silent) {
        if (res.ok && res.configured && res.has_update) toast(tf('发现新版本 v{latest}', 'New version v{latest} available', { latest: res.latest }), 'info', 3000);
        else if (res.ok && res.configured) toast(t('当前已是最新版本', 'You are on the latest version'), 'success', 2200);
        else if (!res.configured) toast(t('请先填写更新清单地址', 'Please enter an update manifest address first'), 'warn', 2400);
        else toast(res.error || t('检查更新失败', 'Update check failed'), 'error');
      }
      if (res.ok && res.configured && res.has_update && !res.ignored && !state.updatePrompted && silent) {
        state.updatePrompted = true;
        showUpdateDialog(res);
      }
      return res;
    } catch (e) {
      state.updateChecking = false;
      if (box && state.view === 'settings') box.innerHTML = updateCardHtml();
      if (!silent) toast(t('检查更新失败：', 'Update check failed: ') + e.message, 'error');
      return null;
    }
  }

  async function openUpdateUrl() {
    const u = state.update;
    if (!u || !u.url) { toast(t('更新清单未提供下载地址', 'The update manifest provides no download URL'), 'warn'); return; }
    try {
      const res = await post('/api/update/open', { url: u.url });
      if (!res.ok) toast(res.error || t('无法打开下载地址', 'Cannot open the download location'), 'error');
      else toast(t('已打开更新下载位置', 'Opened the update download location'), 'info', 2400);
    } catch (e) { toast(e.message, 'error'); }
  }

  function showUpdateDialog(u) {
    showDialog({
      type: 'info', icon: 'sparkles',
      title: tf('发现新版本 v{latest}', 'New version v{latest} available', { latest: u.latest }),
      message: tf('当前版本 v{cur}，最新版本 v{latest}。', 'Current version v{cur}, latest v{latest}.', { cur: u.current, latest: u.latest }) + (u.notes ? '\n\n' + u.notes : ''),
      actions: [
        { label: t('稍后', 'Later'), action: 'close', style: 'ghost' },
        { label: t('忽略此版本', 'Ignore'), action: 'ignore-update', style: 'ghost' },
        { label: t('下载更新', 'Download'), action: 'open-update', style: 'primary' }
      ]
    });
  }

  function diagCardHtml() {
    const d = state.diag;
    const header = `<p class="setting-desc">${t('查看最近的错误与警告日志摘要，导出包含日志、版本、运行环境与脱敏设置的诊断包，便于反馈问题。', 'Review recent errors and warnings, and export a diagnostic bundle with logs, version, environment and redacted settings for troubleshooting.')}</p>`;
    const buttons = `<div class="btn-row">
        <button class="btn ghost sm" id="btn-diag-refresh" ${state.diagBusy ? 'disabled' : ''}>${icon('refresh')}${t('刷新诊断', 'Refresh')}</button>
        <button class="btn ghost sm" id="btn-diag-copy" ${d ? '' : 'disabled'}>${icon('list')}${t('复制诊断摘要', 'Copy Summary')}</button>
        <button class="btn primary sm" id="btn-diag-export" ${state.diagBusy ? 'disabled' : ''}>${icon('download')}${t('导出诊断包', 'Export Bundle')}</button>
        <button class="btn ghost sm" data-open-folder="logs">${icon('folder')}${t('打开日志目录', 'Open Logs Folder')}</button>
      </div>`;
    if (!d) return `${header}${buttons}<div class="scan-note">${t('正在读取诊断信息…', 'Loading diagnostics…')}</div>`;
    const env = d.environment || {};
    const lib = d.library || {};
    const counts = (d.logs && d.logs.counts) || {};
    const errs = d.recent_errors || [];
    const errHtml = errs.length ? errs.slice(-12).reverse().map(e => `<div class="diag-err ${e.level === 'ERROR' ? 'error' : 'warn'}"><span class="diag-time">${esc(String(e.time || '').replace(/^\d{4}-/, '').slice(0, 14))}</span><span class="diag-level">${esc(e.level)}</span><span class="diag-msg">${esc(e.message)}</span></div>`).join('') : `<div class="ext-empty">${t('最近没有错误或警告日志。', 'No recent errors or warnings.')}</div>`;
    const bundles = d.bundles || [];
    const bundleHtml = bundles.length ? bundles.map(b => `<div class="backup-row"><div class="backup-main"><span class="backup-ic">${icon('download')}</span><div><div class="backup-name">${esc(b.name)}</div><div class="backup-sub">${esc(fmtRelative(b.time))} · ${fmtSize(b.size)}</div></div></div><div class="backup-actions"><a class="btn ghost sm" href="${esc(b.url)}" download>${icon('download')}${t('下载', 'Download')}</a></div></div>`).join('') : '';
    return `${header}${buttons}
      <div class="diag-summary">
        <div class="diag-stat"><span>${t('版本', 'Version')}</span><b>v${esc(state.app.version || '1.0.8')}</b></div>
        <div class="diag-stat"><span>${t('运行环境', 'Platform')}</span><b title="${esc(env.platform || '')}">${esc(String(env.platform || '').split(' ').slice(0, 2).join(' '))} · Python ${esc(env.python || '')}</b></div>
        <div class="diag-stat"><span>${t('游戏库', 'Library')}</span><b>${tf('{g} 条 · 缺封面 {m}', '{g} games · {m} missing covers', { g: fmtNum(lib.games), m: fmtNum(lib.missing_covers) })}</b></div>
        <div class="diag-stat"><span>${t('日志计数', 'Log counts')}</span><b>ERROR ${fmtNum(counts.ERROR)} · WARNING ${fmtNum(counts.WARNING)}</b></div>
      </div>
      <label class="field-label">${t('最近错误与警告', 'Recent errors & warnings')}</label>
      <div class="diag-errors">${errHtml}</div>
      ${bundleHtml ? `<label class="field-label">${t('已导出的诊断包', 'Exported bundles')}</label><div class="backup-list">${bundleHtml}</div>` : ''}`;
  }

  async function loadDiagnostics() {
    if (state.diagBusy) return;
    state.diagBusy = true;
    const box = $('#diag-card');
    if (box && state.view === 'settings') box.innerHTML = diagCardHtml();
    try {
      const res = await api('/api/diagnostics');
      state.diag = res;
    } catch (e) { toast(t('读取诊断信息失败：', 'Failed to load diagnostics: ') + e.message, 'error'); }
    state.diagBusy = false;
    if (box && state.view === 'settings') box.innerHTML = diagCardHtml();
    gpAfterRender();
  }

  async function copyDiagnostics() {
    const d = state.diag;
    if (!d) return;
    const text = d.summary_text || '';
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        toast(t('诊断摘要已复制到剪贴板', 'Diagnostic summary copied to clipboard'), 'success', 2200);
        return;
      }
    } catch (e) { /* fallback below */ }
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
      toast(t('诊断摘要已复制到剪贴板', 'Diagnostic summary copied to clipboard'), 'success', 2200);
    } catch (e) {
      toast(t('复制失败，请手动导出诊断包', 'Copy failed; please export the bundle instead'), 'warn');
    }
  }

  async function exportDiagnostics() {
    if (state.diagBusy) return;
    state.diagBusy = true;
    const box = $('#diag-card');
    if (box && state.view === 'settings') box.innerHTML = diagCardHtml();
    try {
      const res = await post('/api/diagnostics/export', {});
      state.diagBusy = false;
      if (!res.ok) { toast(res.error || t('导出失败', 'Export failed'), 'error'); if (box) box.innerHTML = diagCardHtml(); return; }
      if (state.diag) state.diag.bundles = res.bundles || state.diag.bundles || [];
      if (box && state.view === 'settings') box.innerHTML = diagCardHtml();
      toast(tf('诊断包已导出：{name}（{size}）', 'Diagnostic bundle exported: {name} ({size})', { name: res.name, size: fmtSize(res.size) }), 'success', 3600);
      try { window.open(res.url, '_blank'); } catch (e) {}
    } catch (e) {
      state.diagBusy = false;
      if (box) box.innerHTML = diagCardHtml();
      toast(t('导出失败：', 'Export failed: ') + e.message, 'error');
    }
  }

  function detailSavesInner(data) {
    if (!data) return `<div class="detail-saves-head"><div class="detail-saves-title">${icon('save')}${t('存档与截图', 'Saves & Screenshots')}</div></div><div class="scan-note">${t('正在读取存档信息…', 'Loading save data…')}</div>`;
    const counts = data.counts || {};
    const saves = data.saves || [];
    const states = data.states || [];
    const shots = data.shots || [];
    const slots = data.slots || {};
    const backups = data.backups || [];
    const latest = data.latest ? fmtRelative(data.latest) : t('尚无存档', 'No saves yet');
    const saveRows = saves.length ? saves.map(f => `<div class="save-file-row">
        <span class="save-kind">${t('存档', 'SAVE')}</span>
        <span class="save-name" title="${esc(f.rel)}">${esc(f.name)}</span>
        <span class="save-core">${esc(f.core || '—')}</span>
        <span class="save-meta">${fmtSize(f.size)} · ${esc(fmtRelative(f.mtime_iso))}</span>
        <a class="save-dl" href="${esc(f.url)}" target="_blank" rel="noopener" title="${t('下载', 'Download')}">${icon('download')}</a>
      </div>`).join('') : `<div class="ext-empty">${t('还没有游戏内存档（.srm 等）。启动游戏并保存进度后会自动出现在这里。', 'No in-game save files yet (.srm etc.). They appear here automatically after saving in a game.')}</div>`;
    const slotKeys = Object.keys(slots).sort((a, b) => {
      if (a === 'auto') return -1;
      if (b === 'auto') return 1;
      return Number(a) - Number(b);
    });
    const slotHtml = slotKeys.length ? `<div class="save-slot-grid">${slotKeys.map(k => {
      const s = slots[k];
      const label = k === 'auto' ? t('自动存档', 'Auto') : (k === '0' ? t('即时存档 0', 'State 0') : tf('即时存档 {n}', 'State {n}', { n: k }));
      return `<a class="save-slot" href="${esc(s.url)}" target="_blank" rel="noopener" title="${esc(s.name)}">
        <span class="ss-ic">${icon('save')}</span>
        <span class="ss-main"><b>${esc(label)}</b><i>${esc(fmtRelative(s.mtime_iso))} · ${fmtSize(s.size)}</i></span>
      </a>`;
    }).join('')}</div>` : '';
    const shotHtml = shots.length ? `<div class="shot-grid">${shots.slice(0, 8).map(s => `<a class="shot-thumb" href="${esc(s.url)}" target="_blank" rel="noopener" title="${esc(s.name)} · ${esc(fmtRelative(s.mtime_iso))}"><img loading="lazy" src="${esc(s.url)}" alt=""></a>`).join('')}</div>` : '';
    const backupRows = backups.length ? backups.map(b => `<div class="save-backup-row">
        <span class="save-name">${esc(b.name)}</span>
        <span class="save-meta">${esc(fmtRelative(b.created_at || b.time))} · ${fmtSize(b.size)} · ${tf('{n} 个文件', '{n} files', { n: b.file_count || 0 })}${b.kind === 'pre-restore' ? ' · ' + t('还原前自动备份', 'pre-restore') : ''}</span>
        <a class="save-dl" href="${esc(b.url)}" download title="${t('下载', 'Download')}">${icon('download')}</a>
        <button class="btn ghost sm" data-restore-game-save="${esc(b.name)}">${icon('refresh')}${t('还原', 'Restore')}</button>
        <button class="btn ghost sm danger" data-delete-game-save="${esc(b.name)}">${icon('trash')}</button>
      </div>`).join('') : `<div class="ext-empty">${t('还没有此游戏的存档备份。', 'No save backups for this game yet.')}</div>`;
    return `<div class="detail-saves-head">
        <div class="detail-saves-title">${icon('save')}${t('存档与截图', 'Saves & Screenshots')}<span class="ds-meta">${tf('最近更新：{t}', 'Last updated: {t}', { t: esc(latest) })} · ${tf('存档 {s} · 即时存档 {st} · 截图 {sh}', '{s} saves · {st} states · {sh} screenshots', { s: counts.save || 0, st: counts.state || 0, sh: counts.shot || 0 })}</span></div>
        <div class="detail-saves-actions">
          <button class="btn ghost sm" id="detail-saves-refresh">${icon('refresh')}${t('刷新', 'Refresh')}</button>
          <button class="btn ghost sm" id="detail-open-saves">${icon('folder')}${t('打开存档文件夹', 'Open Saves Folder')}</button>
          <button class="btn primary sm" id="detail-saves-backup" ${(counts.total || 0) ? '' : 'disabled'}>${icon('save')}${t('备份此游戏存档', 'Back Up This Game')}</button>
        </div>
      </div>
      <label class="field-label">${t('游戏内存档', 'In-game saves')}</label>
      <div class="save-file-list">${saveRows}</div>
      ${slotHtml ? `<label class="field-label">${t('即时存档槽位', 'Save state slots')}</label>${slotHtml}` : ''}
      ${shotHtml ? `<label class="field-label">${t('游戏截图', 'Screenshots')}</label>${shotHtml}` : ''}
      <label class="field-label">${t('单游戏存档备份', 'Per-game save backups')}</label>
      <div class="save-backup-list">${backupRows}</div>`;
  }

  async function loadDetailSaves(id) {
    id = Number(id);
    try {
      const data = await api('/api/game/' + id + '/saves');
      if (!data || data.ok === false) return;
      if (state.modalGameId !== id) return;
      data.id = id;
      state.modalSaves = data;
      const el = $('#detail-saves');
      if (el) { el.innerHTML = detailSavesInner(data); gpAfterRender(); }
    } catch (e) { /* ignore */ }
  }

  async function backupGameSaves() {
    const d = state.modalDetail;
    if (!d) return;
    try {
      const res = await post('/api/game/saves/backup', { id: d.id });
      if (!res.ok) { toast(res.error || t('备份失败', 'Backup failed'), 'error'); return; }
      if (state.modalGameId === Number(d.id) && res.saves) {
        res.saves.id = d.id;
        state.modalSaves = res.saves;
        const el = $('#detail-saves');
        if (el) el.innerHTML = detailSavesInner(res.saves);
      }
      toast(t('游戏存档已备份', 'Game saves backed up'), 'success', 2400);
    } catch (e) { toast(t('备份失败：', 'Backup failed: ') + e.message, 'error'); }
  }

  function restoreGameSaves(name) {
    const d = state.modalDetail;
    if (!d) return;
    confirmAction(t('还原游戏存档', 'Restore Game Saves'),
      tf('将使用备份 {name} 覆盖此游戏当前的存档、即时存档与截图（还原前会自动保存当前存档）。确定继续吗？', 'Restoring {name} will overwrite this game’s current saves, states and screenshots (a safety backup is created first). Continue?', { name }),
      async () => {
        try {
          const res = await post('/api/game/saves/restore', { id: d.id, name });
          if (!res.ok) { toast(res.error || t('还原失败', 'Restore failed'), 'error'); return; }
          if (state.modalGameId === Number(d.id) && res.saves) {
            res.saves.id = d.id;
            state.modalSaves = res.saves;
            const el = $('#detail-saves');
            if (el) el.innerHTML = detailSavesInner(res.saves);
          }
          toast(t('存档已还原', 'Saves restored'), 'success', 2400);
        } catch (e) { toast(t('还原失败：', 'Restore failed: ') + e.message, 'error'); }
      }, t('还原', 'Restore'));
  }

  function deleteGameSaveBackup(name) {
    const d = state.modalDetail;
    if (!d) return;
    confirmAction(t('删除存档备份', 'Delete Save Backup'),
      tf('确定删除备份 {name} 吗？', 'Delete backup {name}?', { name }),
      async () => {
        try {
          const res = await post('/api/game/saves/delete', { id: d.id, name });
          if (!res.ok) { toast(res.error || t('删除失败', 'Delete failed'), 'error'); return; }
          if (state.modalGameId === Number(d.id) && res.saves) {
            res.saves.id = d.id;
            state.modalSaves = res.saves;
            const el = $('#detail-saves');
            if (el) el.innerHTML = detailSavesInner(res.saves);
          }
          toast(t('备份已删除', 'Backup deleted'), 'success', 2000);
        } catch (e) { toast(t('删除失败：', 'Delete failed: ') + e.message, 'error'); }
      }, t('删除', 'Delete'));
  }

  // ------------------------------------------------------------------ settings view
  function toggleRow(title, sub, key, checked) {
    return `<div class="toggle-row">
      <div class="toggle-info"><div class="toggle-title">${esc(title)}</div><div class="toggle-sub">${esc(sub)}</div></div>
      <label class="switch"><input type="checkbox" data-setting="${key}" ${checked ? 'checked' : ''}><span class="slider"></span></label>
    </div>`;
  }

  function coversBoxHtml() {
    const cs = (state.covers && state.covers.status) || {};
    const running = !!cs.running;
    const total = cs.total || 0, done = cs.done || 0, ok = cs.ok || 0, failed = cs.failed || 0;
    const pct = running ? (total > 0 ? Math.max(0, Math.min(100, Math.round(done / total * 100))) : 0) : (total > 0 ? 100 : 0);
    const missing = cs.missing || 0, failedTotal = cs.failed_total || 0, gamesTotal = cs.games_total || 0;
    const failLabels = {
      empty_title: t('标题为空', 'Empty title'), not_found: t('未找到相关图片', 'No relevant image'),
      no_image: t('图片无法下载或不合格', 'Image invalid/unavailable'), network: t('网络/搜索接口异常', 'Network/search error'),
      other: t('其他错误', 'Other')
    };
    const workers = cs.workers || 0, workerCount = cs.worker_count || 3;
    let statusLine = '';
    if (running) {
      statusLine = tf('正在抓取封面：{done} / {total} · 成功 {ok} · 失败 {failed}', 'Fetching covers: {done} / {total} · {ok} succeeded · {failed} failed', { done: fmtNum(done), total: fmtNum(total), ok: fmtNum(ok), failed: fmtNum(failed) });
      statusLine += ' · ' + tf('并发 {w}/{m}', 'workers {w}/{m}', { w: workers, m: workerCount });
      if (cs.paused) statusLine += ' · ' + t('已暂停', 'Paused');
      if (cs.backoff_remaining > 0) statusLine += ' · ' + tf('等待 {s}s 后重试', 'backing off {s}s', { s: cs.backoff_remaining });
      if (cs.current) statusLine += ' · ' + tf('当前：{name}', 'Current: {name}', { name: cs.current });
    } else if (total > 0 && done > 0) {
      statusLine = tf('上一轮抓取已完成：成功 {ok} 张 · 失败 {failed} 张', 'Last run finished: {ok} succeeded · {failed} failed', { ok: fmtNum(ok), failed: fmtNum(failed) });
    } else {
      statusLine = t('当前没有正在运行的抓取任务。', 'No cover fetch job is running.');
    }
    const fr = cs.fail_reasons || {};
    const frKeys = Object.keys(fr).filter(k => fr[k] > 0);
    const frText = frKeys.map(k => `${failLabels[k] || k} ${fmtNum(fr[k])}`).join(' · ');
    let note = missing > 0
      ? tf('共 {games} 款游戏，仍有 <b>{missing}</b> 款缺少封面（其中 {failed} 款抓取失败）。', 'Of {games} games, <b>{missing}</b> still lack a cover ({failed} failed).', { games: fmtNum(gamesTotal), missing: fmtNum(missing), failed: fmtNum(failedTotal) })
      : tf('共 {games} 款游戏，全部已有封面。', 'All {games} games have covers.', { games: fmtNum(gamesTotal) });
    if (frText) note += `<br><span class="fail-reasons">${t('失败原因', 'Failure reasons')}：${esc(frText)}</span>`;
    const buttons = `<button class="btn primary sm" id="btn-covers-start" ${running ? 'disabled' : ''}>${running ? `<span class="spinner"></span>${t('抓取中…', 'Fetching…')}` : `${icon('download')}${t('立即抓取缺失封面', 'Fetch Missing Covers Now')}`}</button>` +
      (running ? `<button class="btn ghost sm" id="btn-covers-pause">${cs.paused ? `${icon('play')}${t('继续', 'Resume')}` : `${icon('clock')}${t('暂停', 'Pause')}`}</button>` : '') +
      (failedTotal > 0 ? `<button class="btn ghost sm" id="btn-covers-retry" ${running ? 'disabled' : ''}>${icon('refresh')}${tf('仅重试失败项（{n}）', 'Retry failed only ({n})', { n: fmtNum(failedTotal) })}</button>` : '');
    return `<div class="cover-fetch-head">
        <div class="cover-fetch-title">${icon('image')}${t('抓取进度', 'Fetch progress')}</div>
        <div class="cover-fetch-actions">${buttons}</div>
      </div>
      <div class="cover-fetch-status" id="cover-status-text">${esc(statusLine)}</div>
      <div class="cover-progress ${running && total === 0 ? 'indeterminate' : ''}"><span style="width:${running && total === 0 ? 35 : pct}%"></span></div>
      <div class="scan-note">${note}</div>`;
  }

  function renderSettings() {
    const view = $('#view-settings');
    const s = state.settings || {};
    const stats = state.stats || {};
    const platCount = id => { const p = (state.platforms || []).find(x => x.id === id); return p ? p.count : 0; };
    const winDirs = Array.isArray(s.win_dirs) ? s.win_dirs : [];
    const romRoots = Array.isArray(s.rom_roots) && s.rom_roots.length ? s.rom_roots : (s.rom_root ? [s.rom_root] : []);
    const romRootsHtml = romRoots.length
      ? romRoots.map((d, i) => `<div class="ext-item"><span class="ext-item-main">${icon('folder')}<span class="ext-item-title" title="${esc(d)}">${esc(d)}</span>${i === 0 ? `<span class="badge soft">${t('主目录', 'Primary')}</span>` : ''}</span><button class="btn ghost sm" data-remove-romroot="${esc(d)}">${icon('trash')}${t('移除', 'Remove')}</button></div>`).join('')
      : `<div class="ext-empty">${t('尚未添加 ROM 目录', 'No ROM folders added yet')}</div>`;
    const isWin = isWinPlatform();
    const extSummary = isWin
      ? tf('当前已收录 <b>{w}</b> 款 Windows 游戏、<b>{s}</b> 款 Steam 游戏、<b>{c}</b> 款串流游戏。', 'Currently <b>{w}</b> Windows games, <b>{s}</b> Steam games and <b>{c}</b> streaming games in the library.', { w: fmtNum(platCount('windows')), s: fmtNum(platCount('steam')), c: fmtNum(platCount('stream')) })
      : tf('当前已收录 <b>{c}</b> 款自定义启动器 / 串流游戏。', 'Currently <b>{c}</b> custom launcher / streaming entries in the library.', { c: fmtNum(platCount('stream')) });
    const winDirsHtml = winDirs.length
      ? winDirs.map(d => `<div class="ext-item"><span class="ext-item-main">${icon('folder')}<span class="ext-item-title" title="${esc(d)}">${esc(d)}</span></span><button class="btn ghost sm" data-remove-windir="${esc(d)}">${icon('trash')}${t('移除', 'Remove')}</button></div>`).join('')
      : `<div class="ext-empty">${t('尚未添加自动扫描目录，可点击上方「添加 Windows 游戏」单独添加程序。', 'No auto-scan folders yet. Use “Add Windows Game” above to add individual programs.')}</div>`;
    const themes = [
      ['violet', t('星云紫', 'Nebula Violet'), '#8b5cf6', '#22d3ee'], ['cyan', t('赛博青', 'Cyber Cyan'), '#22d3ee', '#818cf8'],
      ['amber', t('落日橙', 'Sunset Amber'), '#f59e0b', '#fb7185'], ['rose', t('霓虹粉', 'Neon Rose'), '#fb7185', '#a78bfa'],
      ['emerald', t('翡翠绿', 'Emerald'), '#34d399', '#22d3ee']
    ];
    const shortcuts = [
      [t('搜索游戏', 'Search games'), '/'], [t('打开当前游戏', 'Open focused game'), 'Enter'], [t('关闭弹窗 / 搜索', 'Close dialog / search'), 'Esc'],
      [t('手柄：A 确认 · B 返回 · Y 启动 · X 菜单 · Select 搜索 · Start 快捷菜单', 'Gamepad: A OK · B Back · Y Launch · X Actions · Select Search · Start Menu'), t('? / 侧栏手柄徽标查看全部', 'Press ? or sidebar gamepad badge for help')],
      [t('RetroArch 菜单', 'RetroArch menu'), 'F1'], [t('即时存档', 'Save state'), 'F2'], [t('读取即时存档', 'Load state'), 'F4'],
      [t('游戏截图', 'Screenshot'), 'F8'], [t('切换全屏', 'Toggle fullscreen'), 'F'], [t('退出游戏', 'Exit game'), 'Alt + F4']
    ];
    const lang = s.language || 'auto';
    view.innerHTML = `<div class="settings-grid">
      <div class="setting-card span-2">
        <div class="setting-head"><span class="sh-ic">${icon('folder')}</span><h3>${t('游戏库与 ROM 目录', 'Library & ROM Folders')}</h3></div>
        <p class="setting-desc">${t('可以添加多个存放 ROM 的根目录（例如不同硬盘或不同合集）。RetroX Win 会自动识别每个目录中的各平台文件夹、gamelist 元数据与本地封面，并合并去重为一个游戏库，不会修改或移动你的 ROM 文件。', 'Add one or more root folders that store your ROMs (e.g. different drives or collections). RetroX Win detects platform folders, gamelist metadata and local covers in every folder and merges them into one deduplicated library without modifying or moving your files.')}</p>
        <label class="field-label">${t('已添加的 ROM 根目录', 'ROM root folders')}</label>
        <div class="ext-list" id="rom-roots-list">${romRootsHtml}</div>
        <label class="field-label" for="set-rom-root">${t('添加新的 ROM 根目录', 'Add a ROM root folder')}</label>
        <div class="input-row">
          <input class="text-input" id="set-rom-root" type="text" value="" placeholder="${t('例如 F:\\ROMS分类下载 或 D:\\ROMs', 'e.g. F:\\ROMS or D:\\ROMs')}" spellcheck="false">
          <button class="btn ghost" id="set-pick-romroot">${icon('folder')}${t('浏览…', 'Browse…')}</button>
          <button class="btn primary" id="set-apply-root">${icon('plus')}${t('添加并扫描', 'Add & Scan')}</button>
        </div>
        <div class="btn-row">
          <button class="btn ghost sm" id="set-rescan">${icon('refresh')}${t('重新扫描游戏库', 'Rescan Library')}</button>
          <button class="btn ghost sm" data-open-folder="rom_root">${icon('external')}${t('打开 ROM 文件夹', 'Open ROM Folder')}</button>
          <button class="btn ghost sm" data-open-folder="saves">${icon('save')}${t('打开存档目录', 'Open Saves Folder')}</button>
          <button class="btn ghost sm" data-open-folder="data">${icon('folder')}${t('打开数据目录', 'Open Data Folder')}</button>
          <button class="btn ghost sm" id="btn-rerun-wizard">${icon('sparkles')}${t('重新运行首次设置向导', 'Setup Wizard')}</button>
        </div>
        <div class="scan-note">${tf('当前收录 <b>{total}</b> 款可玩游戏（原始 ROM {all} 个，已按内容去重 {dup} 个重复版本），覆盖 <b>{plats}</b> 个平台，总大小 <b>{size}</b>，其中 <b>{covers}</b> 款带本地封面。上次扫描：{last}。', 'Currently <b>{total}</b> playable games ({all} raw ROMs, {dup} duplicate versions deduplicated by content) across <b>{plats}</b> platforms, total size <b>{size}</b>, with <b>{covers}</b> local covers. Last scan: {last}.', { total: fmtNum(stats.total), all: fmtNum(stats.total_all), dup: fmtNum((stats.total_all || 0) - (stats.total || 0)), plats: fmtNum(stats.platforms), size: fmtSize(stats.total_size), covers: fmtNum(stats.covers), last: s.last_scan ? esc(fmtRelative(s.last_scan)) : t('尚未扫描', 'never') })}</div>
      </div>

      <div class="setting-card">
        <div class="setting-head"><span class="sh-ic">${icon('globe')}</span><h3>${t('界面语言', 'Interface Language')}</h3></div>
        <p class="setting-desc">${t('选择界面显示语言。默认跟随系统语言自动选择；切换后立即生效并自动保存。', 'Choose the display language. “Follow system” is selected by default and picks the language automatically. Changes apply immediately and are saved.')}</p>
        <label class="field-label" for="set-language">${t('语言', 'Language')}</label>
        <div class="select-wrap" style="width:100%"><select id="set-language" style="width:100%">
          <option value="auto" ${lang === 'auto' ? 'selected' : ''}>${t('跟随系统', 'Follow system')}</option>
          <option value="zh" ${lang === 'zh' ? 'selected' : ''}>简体中文</option>
          <option value="en" ${lang === 'en' ? 'selected' : ''}>English</option>
        </select></div>
        <div class="scan-note">${tf('当前界面语言：<b>{lang}</b>（系统语言：{sys}）', 'Current interface language: <b>{lang}</b> (system language: {sys})', { lang: state.lang === 'en' ? 'English' : '简体中文', sys: esc(navigator.language || '—') })}</div>
      </div>

      <div class="setting-card">
        <div class="setting-head"><span class="sh-ic">${icon('sparkles')}</span><h3>${t('主题外观', 'Theme')}</h3></div>
        <p class="setting-desc">${t('选择界面明暗模式与强调色，立即生效并自动保存。', 'Pick the light/dark appearance and an accent color. Changes apply immediately and are saved automatically.')}</p>
        <label class="field-label">${t('明暗模式', 'Appearance')}</label>
        <div class="seg-row" id="appearance-row">
          <button class="seg-btn ${(s.appearance || 'dark') === 'dark' ? 'active' : ''}" data-appearance-pick="dark">${icon('sparkles')}${t('深色', 'Dark')}</button>
          <button class="seg-btn ${(s.appearance || 'dark') === 'light' ? 'active' : ''}" data-appearance-pick="light">${icon('image')}${t('浅色', 'Light')}</button>
          <button class="seg-btn ${(s.appearance || 'dark') === 'auto' ? 'active' : ''}" data-appearance-pick="auto">${icon('monitor')}${t('跟随系统', 'System')}</button>
        </div>
        <label class="field-label">${t('强调色', 'Accent color')}</label>
        <div class="theme-row">${themes.map(th => `<button class="theme-swatch ${((s.theme || 'violet') === th[0]) ? 'active' : ''}" data-theme-pick="${th[0]}" style="--c1:${th[2]};--c2:${th[3]}"><i></i>${esc(th[1])}</button>`).join('')}</div>
        <div class="scan-note">${t('所有图标、字体与封面均来自本地资源，不加载任何外部 CDN 或在线字体。', 'All icons, fonts and covers come from local resources — no external CDNs or web fonts.')}</div>
      </div>

      <div class="setting-card span-2">
        <div class="setting-head"><span class="sh-ic">${icon('image')}</span><h3>${t('封面自动抓取', 'Automatic Cover Fetching')}</h3></div>
        <p class="setting-desc">${t('对于本地缺少封面的游戏，RetroX Win 会在后台按游戏名称（优先使用你自定义的名称）自动搜索并下载封面，缓存到 data/covers。抓取失败的游戏可稍后重试，也可以在游戏详情页修改名称后重新抓取。', 'For games without local artwork, RetroX Win searches and downloads covers in the background using the game name (custom names take priority) and caches them in data/covers. Failed items can be retried later, or renamed on the game detail page and fetched again.')}</p>
        ${toggleRow(t('后台自动抓取缺失封面', 'Fetch missing covers in the background'), t('启动应用和扫描游戏库后自动补齐缺失封面；关闭后仍可在详情页手动抓取单款封面。', 'Automatically fill missing covers after startup and library scans. You can still fetch covers manually from the detail page when off.'), 'auto_cover_fetch', s.auto_cover_fetch !== false)}
        <div class="cover-fetch-box" id="covers-box">${coversBoxHtml()}</div>
      </div>

      <div class="setting-card span-2">
        <div class="setting-head"><span class="sh-ic">${icon('save')}</span><h3>${t('数据与存档备份', 'Data & Save Backups')}</h3></div>
        <div id="backup-card">${backupCardHtml()}</div>
      </div>

      <div class="setting-card span-2">
        <div class="setting-head"><span class="sh-ic">${icon('sparkles')}</span><h3>${t('检查更新', 'Check for Updates')}</h3></div>
        <div id="update-card">${updateCardHtml()}</div>
      </div>

      <div class="setting-card span-2">
        <div class="setting-head"><span class="sh-ic">${icon('alert')}</span><h3>${t('诊断与日志', 'Diagnostics & Logs')}</h3></div>
        <div id="diag-card">${diagCardHtml()}</div>
      </div>

      ${isWin ? `<div class="setting-card">
        <div class="setting-head"><span class="sh-ic">${icon('windows')}</span><h3>${t('本地 Windows 游戏', 'Local Windows Games')}</h3></div>
        <p class="setting-desc">${t('直接添加本机的 .exe / .lnk / .bat 程序，或指定存放游戏的目录（目录下每个子文件夹视为一款游戏）。ROM 目录 ports 中的 Windows 原生移植也会自动收录。', 'Add local .exe / .lnk / .bat programs directly, or point to a folder of games (each subfolder is treated as one game). Native Windows ports in the ROM folder’s ports directory are picked up automatically.')}</p>
        <div class="btn-row">
          <button class="btn primary sm" id="btn-add-win">${icon('plus')}${t('添加 Windows 游戏', 'Add Windows Game')}</button>
          <button class="btn ghost sm" id="btn-add-stream">${icon('cast')}${t('添加串流游戏', 'Add Streaming Game')}</button>
        </div>
        <label class="field-label" for="set-win-dir-input">${t('自动扫描目录', 'Auto-scan folders')}</label>
        <div class="input-row">
          <input class="text-input" id="set-win-dir-input" type="text" placeholder="${t('例如 D:\\Games', 'e.g. D:\\Games')}" spellcheck="false">
          <button class="btn ghost" id="set-pick-windir">${icon('folder')}${t('浏览…', 'Browse…')}</button>
          <button class="btn primary" id="set-add-windir">${icon('plus')}${t('添加目录', 'Add Folder')}</button>
        </div>
        <div class="ext-list" id="win-dirs-list">${winDirsHtml}</div>
      </div>

      <div class="setting-card">
        <div class="setting-head"><span class="sh-ic">${icon('steam')}</span><h3>${t('Steam 游戏', 'Steam Games')}</h3></div>
        <p class="setting-desc">${t('自动读取本机 Steam 安装目录与所有游戏库（libraryfolders.vdf / appmanifest），已安装的 Steam 游戏会自动出现在游戏库中，并通过 Steam 客户端启动。', 'Reads your local Steam install folder and all libraries (libraryfolders.vdf / appmanifest). Installed Steam games appear in the library automatically and launch through the Steam client.')}</p>
        <label class="field-label" for="set-steam-dir">${t('Steam 安装目录（留空则自动检测）', 'Steam folder (leave empty to auto-detect)')}</label>
        <div class="input-row">
          <input class="text-input" id="set-steam-dir" type="text" value="${esc(s.steam_dir || '')}" placeholder="${t('自动检测，例如 C:\\Program Files (x86)\\Steam', 'Auto-detected, e.g. C:\\Program Files (x86)\\Steam')}" spellcheck="false">
          <button class="btn ghost" id="set-pick-steam">${icon('folder')}${t('浏览…', 'Browse…')}</button>
        </div>
        <div class="btn-row">
          <button class="btn primary sm" id="set-save-steam">${icon('refresh')}${t('保存并刷新 Steam 库', 'Save & Refresh Steam')}</button>
          <button class="btn ghost sm" id="set-refresh-external">${icon('refresh')}${t('重新扫描外部游戏', 'Rescan External Games')}</button>
        </div>
        ${toggleRow(t('联网获取 Steam 封面与简介', 'Fetch Steam covers & descriptions online'), t('从 Steam 下载游戏封面并缓存到本地，同时按需拉取中文简介；网络不可用时自动跳过，不影响游戏启动。', 'Download Steam cover art and cache it locally, and fetch Chinese descriptions on demand. Skipped automatically when offline — launching is unaffected.'), 'steam_cover', s.steam_cover !== false)}
        <div class="scan-note">${extSummary}${platCount('steam') === 0 ? '<br>' + t('未检测到 Steam 游戏：请确认本机已安装并登录过 Steam，或在上方手动指定 Steam 安装目录后点击「保存并刷新 Steam 库」。', 'No Steam games detected. Make sure Steam is installed and signed in, or set the Steam folder above and click “Save & Refresh Steam”.') : ''}</div>
      </div>` : `<div class="setting-card">
        <div class="setting-head"><span class="sh-ic">${icon('cast')}</span><h3>${t('自定义启动器 / 串流游戏', 'Custom Launchers / Streaming')}</h3></div>
        <p class="setting-desc">${t('添加本机可执行程序（如 Moonlight、Parsec、启动脚本）或串流 URL，启动后由 RetroX Win 监控进程。Linux 版不提供 Windows 原生程序与 Steam 库扫描。', 'Add local executables (e.g. Moonlight, Parsec, scripts) or streaming URLs; RetroX Win tracks the launched process. Windows-only programs and Steam library scanning are not available on Linux.')}</p>
        <div class="btn-row">
          <button class="btn primary sm" id="btn-add-stream">${icon('cast')}${t('添加启动器 / 串流', 'Add Launcher / Stream')}</button>
          <button class="btn ghost sm" id="set-refresh-external">${icon('refresh')}${t('重新扫描外部游戏', 'Rescan External Games')}</button>
        </div>
        <div class="scan-note">${extSummary}</div>
      </div>`}

      <div class="setting-card">
        <div class="setting-head"><span class="sh-ic">${icon('library')}</span><h3>${t('游戏库选项', 'Library Options')}</h3></div>
        <p class="setting-desc">${t('控制扫描与展示方式，修改后立即保存。', 'Control scanning and display behavior. Changes are saved immediately.')}</p>
        ${toggleRow(t('显示重复版本', 'Show duplicate versions'), t('不同合集里内容相同的 ROM 默认只展示一个优先版本；开启后显示全部原始条目。', 'ROMs with identical content in different collections show only one preferred version by default. Enable to show all raw entries.'), 'show_duplicates', !!s.show_duplicates)}
        ${toggleRow(t('启动时自动扫描', 'Scan automatically on startup'), t('当检测到 ROM 根目录变化或首次运行时自动重建索引。', 'Rebuild the index automatically when the ROM root changes or on first run.'), 'auto_scan', !!s.auto_scan)}
        <div class="btn-row"><button class="btn ghost sm" data-open-folder="states">${icon('save')}${t('打开即时存档目录', 'Open Save States Folder')}</button><button class="btn ghost sm" data-open-folder="screenshots">${icon('image')}${t('打开截图目录', 'Open Screenshots Folder')}</button></div>
      </div>

      <div class="setting-card">
        <div class="setting-head"><span class="sh-ic">${icon('monitor')}</span><h3>${t('画面与声音', 'Video & Audio')}</h3></div>
        <p class="setting-desc">${isWin ? t('以下选项会写入 RetroArch 配置，在下次启动游戏时生效。默认的 Direct3D 11 全屏已在当前环境验证通过。', 'These options are written to the RetroArch config and apply the next time you launch a game. The default Direct3D 11 fullscreen mode is verified in this environment.') : t('以下选项会写入 RetroArch 配置，在下次启动游戏时生效。Linux 版优先使用系统 RetroArch 与系统核心，也可在下方指定便携 RetroArch。', 'These options are written to the RetroArch config and apply the next time you launch a game. On Linux, RetroX Win prefers the system RetroArch and cores; you can also point to a portable RetroArch below.')}</p>
        <label class="field-label" for="set-driver">${t('视频驱动', 'Video driver')}</label>
        <div class="select-wrap" style="width:100%"><select id="set-driver" data-setting="video_driver" style="width:100%">
          ${isWin ? `<option value="d3d11" ${s.video_driver === 'd3d11' ? 'selected' : ''}>${t('Direct3D 11（推荐，最稳定）', 'Direct3D 11 (recommended, most stable)')}</option>
          <option value="gl" ${s.video_driver === 'gl' ? 'selected' : ''}>${t('OpenGL（备选）', 'OpenGL (alternative)')}</option>` : `<option value="gl" ${s.video_driver === 'gl' ? 'selected' : ''}>${t('OpenGL（推荐，兼容性最好）', 'OpenGL (recommended)')}</option>
          <option value="glcore" ${s.video_driver === 'glcore' ? 'selected' : ''}>${t('OpenGL Core（备选）', 'OpenGL Core (alternative)')}</option>
          <option value="vulkan" ${s.video_driver === 'vulkan' ? 'selected' : ''}>Vulkan</option>
          <option value="wayland" ${s.video_driver === 'wayland' ? 'selected' : ''}>Wayland</option>`}
        </select></div>
        ${isWin ? '' : `<label class="field-label" for="set-retroarch-path">${t('RetroArch 可执行文件（留空自动探测系统 RetroArch / 便携包）', 'RetroArch executable (leave empty to auto-detect system RetroArch / portable bundle)')}</label>
        <div class="input-row">
          <input class="text-input" id="set-retroarch-path" type="text" value="${esc(s.retroarch_path || '')}" placeholder="/usr/bin/retroarch" spellcheck="false">
          <button class="btn ghost" id="set-pick-retroarch">${icon('folder')}${t('浏览…', 'Browse…')}</button>
          <button class="btn primary" id="set-save-retroarch">${icon('check')}${t('保存', 'Save')}</button>
        </div>`}
        <div style="margin-top:10px">
          ${toggleRow(t('全屏运行游戏', 'Run games fullscreen'), t('启动游戏时由 RetroArch 自动进入全屏；关闭后以窗口模式运行。', 'RetroArch enters fullscreen automatically on launch. Turn off to run in a window.'), 'fullscreen', s.fullscreen !== false)}
          ${toggleRow(t('平滑滤镜', 'Smooth filter'), t('关闭时保持像素锐利（推荐）；开启后缩放更柔和。', 'Off keeps pixels crisp (recommended); on gives smoother scaling.'), 'video_smooth', !!s.video_smooth)}
          ${toggleRow(t('整数缩放', 'Integer scaling'), t('尽量按整数倍放大画面，可能留下黑边，但像素更规整。', 'Scale by whole-number multiples when possible. May add black bars but keeps pixels even.'), 'integer_scale', !!s.integer_scale)}
        </div>
      </div>

      <div class="setting-card span-2">
        <div class="setting-head"><span class="sh-ic">${icon('keyboard')}</span><h3>${t('快捷键与手柄', 'Shortcuts & Gamepad')}</h3></div>
        <p class="setting-desc">${t('前端导航支持键盘、鼠标与手柄：方向键 / 左摇杆移动，A 确认与打开屏幕键盘、B 逐级返回、X 游戏快捷操作菜单、Y 一键启动、LB / RB 切换栏目、LT / RT 在游戏库切平台（其他页翻屏）、Select 搜索（带拼音联想与屏幕键盘）、Start 全局快捷菜单，L3 切换侧栏焦点、R3 回顶部、右摇杆平滑滚动。进入游戏后由 RetroArch 接管输入。', 'Gamepad support: D-Pad / left stick to move, A confirm & on-screen keyboard, B back, X game quick actions, Y quick launch, LB / RB sections, LT / RT platform filter in Library (page scroll elsewhere), Select search, Start global menu, L3 sidebar focus, R3 top, right stick scroll. RetroArch takes over input in-game.')}</p>
        <div class="shortcut-grid">${shortcuts.map(x => `<div class="shortcut-item"><span>${esc(x[0])}</span><kbd>${esc(x[1])}</kbd></div>`).join('')}</div>
      </div>

      <div class="setting-card span-2">
        <div class="setting-head"><span class="sh-ic">${icon('info')}</span><h3>${t('关于 RetroX Win', 'About RetroX Win')}</h3></div>
        <div class="about-list">
          <div><b>${t('版本', 'Version')}</b>${t('：', ': ')}v${esc(state.app.version || '1.0.8')} · ${t('本地离线模拟器前端，使用 RetroArch / libretro 核心运行游戏。', 'Local offline emulator frontend powered by RetroArch / libretro cores.')}</div>
          <div><b>${t('游戏库', 'Library')}</b>${t('：', ': ')}${tf('{total} 款可玩游戏 · {plats} 个平台 · {ci} / {ct} 个核心就绪 · 已收藏 {fav} 款。', '{total} playable games · {plats} platforms · {ci} / {ct} cores ready · {fav} favorites.', { total: fmtNum(stats.total), plats: fmtNum(stats.platforms), ci: fmtNum(stats.cores_installed || 0), ct: fmtNum(stats.cores_total || 0), fav: fmtNum(stats.favorites) })}</div>
          <div><b>${t('数据位置', 'Data location')}</b>${isWin ? t('：游戏库索引与设置保存在程序目录的 <b>data/</b>，存档与即时存档分别位于 <b>data/saves</b> 与 <b>data/states</b>，核心运行时位于 <b>runtime/retroarch</b>。', ': The library index and settings live in <b>data/</b> under the app folder; saves and save states live in <b>data/saves</b> and <b>data/states</b>; the core runtime lives in <b>runtime/retroarch</b>.') : t('：游戏库索引与设置保存在 <b>~/.local/share/retroxwin</b>（遵循 XDG 规范），存档与即时存档分别位于其下的 <b>saves</b> 与 <b>states</b>，核心运行时位于 <b>runtime/retroarch</b>。', ': The library index and settings live in <b>~/.local/share/retroxwin</b> (XDG); saves and save states live in <b>saves</b> and <b>states</b> below it; the core runtime lives in <b>runtime/retroarch</b>.')}</div>
          <div><b>${t('说明', 'Notes')}</b>${t('：RetroX Win 不包含任何游戏 ROM 或 BIOS 文件，所有游戏均来自你本地指定的 ROM 目录；libretro 核心为各自开源项目，遵循其原始许可。请确保你拥有所游玩 ROM 的合法使用权。', ': RetroX Win ships with no game ROMs or BIOS files. All games come from the ROM folder you specify; libretro cores are separate open-source projects under their original licenses. Make sure you have the legal right to use the ROMs you play.')}</div>
        </div>
      </div>
    </div>`;
    gpAfterRender();
  }

  async function saveSetting(patch, opts) {
    try {
      const res = await post('/api/settings', patch);
      if (!res.ok) { toast(res.error || t('保存失败', 'Failed to save'), 'error'); return null; }
      state.settings = res.settings || state.settings;
      applyTheme(state.settings.theme);
      applyAppearance();
      if (patch.auto_cover_fetch === true) { startCoversPolling(); }
      if (res.root_changed && res.scan) {
        state.scan = res.scan;
        showScanOverlay();
        return res;
      }
      if (!opts || !opts.silent) toast(t('设置已保存', 'Settings saved'), 'success', 1800);
      if (patch.show_duplicates !== undefined) {
        loadHome(false).then(() => { if (isLibraryView()) loadGames(true); });
      }
      return res;
    } catch (e) {
      toast(t('保存失败：', 'Failed to save: ') + e.message, 'error');
      return null;
    }
  }

  // ------------------------------------------------------------------ cover fetch polling
  function startCoversPolling() {
    if (state.covers.timer) return;
    const tick = async () => {
      state.covers.timer = null;
      let st = null;
      try {
        const res = await api('/api/covers/status');
        st = res.status || null;
      } catch (e) { /* backend busy */ }
      if (st) {
        const prev = state.covers.status || {};
        state.covers.status = st;
        if (st.running) {
          state.covers.timer = setTimeout(tick, st.paused ? 2200 : (state.view === 'settings' ? 1400 : 2600));
        } else if (state.covers.wasRunning) {
          if ((st.ok || 0) > 0) {
            toast(tf('封面抓取完成：新增 {n} 张封面', 'Cover fetch finished: {n} new covers', { n: fmtNum(st.ok || 0) }), 'success', 3200);
          }
          if (state.view === 'home') loadHome(false);
          if (isLibraryView()) loadGames(true);
        }
        state.covers.wasRunning = !!st.running;
        state.covers.lastOk = st.ok || 0;
        state.covers.lastDone = st.done || 0;
        if (state.view === 'settings') {
          const box = $('#covers-box');
          if (box) box.innerHTML = coversBoxHtml();
        }
        // 详情页打开且没有封面时，自动抓取完成后刷新详情
        if (state.modalDetail && !state.modalDetail.cover_url && st.done > (prev.done || 0) && !state.coverFetchingId) {
          try {
            const nd = await api('/api/game/' + state.modalDetail.id);
            if (state.modalDetail && nd && Number(nd.id) === Number(state.modalDetail.id) && nd.cover_url) {
              state.modalDetail = nd;
              if (state.modalGameId === Number(nd.id)) renderDetail(nd);
              syncCoverToLists(nd.id, nd);
            }
          } catch (e) { /* ignore */ }
        }
      } else {
        state.covers.timer = setTimeout(tick, 4000);
      }
    };
    state.covers.timer = setTimeout(tick, 900);
  }

  async function toggleCoversPause() {
    const cs = (state.covers && state.covers.status) || {};
    try {
      const res = await post('/api/covers/pause', { paused: !cs.paused });
      if (res && res.status) state.covers.status = res.status;
      if (state.view === 'settings') { const box = $('#covers-box'); if (box) box.innerHTML = coversBoxHtml(); }
      if (res && res.status) {
        toast(res.status.paused ? t('已暂停封面抓取', 'Cover fetching paused') : t('已继续封面抓取', 'Cover fetching resumed'), 'info', 1800);
        startCoversPolling();
      }
    } catch (e) { toast(t('操作失败：', 'Action failed: ') + e.message, 'error'); }
  }

  async function startCoverFetch(retryFailed) {
    try {
      const res = await post('/api/covers/start', retryFailed ? { retry_failed: true } : { force: false });
      if (!res.ok) { toast(res.error || t('无法开始抓取', 'Cannot start cover fetch'), 'error'); return; }
      if (res.status) state.covers.status = res.status;
      if (!res.queued && res.status && !res.status.running) {
        toast(retryFailed ? t('没有需要重试的失败项', 'No failed items to retry') : t('没有需要抓取的缺失封面', 'No missing covers to fetch'), 'info', 2200);
      } else {
        toast(retryFailed ? t('已开始重试失败的封面抓取', 'Retrying failed covers') : t('已开始在后台抓取缺失封面', 'Fetching missing covers in the background'), 'info', 2400);
      }
      state.covers.wasRunning = true;
      startCoversPolling();
      if (state.view === 'settings') { const box = $('#covers-box'); if (box) box.innerHTML = coversBoxHtml(); }
    } catch (e) {
      toast(t('抓取失败：', 'Fetch failed: ') + e.message, 'error');
    }
  }

  // ------------------------------------------------------------------ search dropdown
  function hideSearchDrop() {
    const d = $('#search-drop');
    if (d) { d.classList.add('hidden'); d.innerHTML = ''; }
  }
  function renderSearchDrop(items, q, total) {
    const d = $('#search-drop');
    if (!d) return;
    if (!items || !items.length) {
      d.innerHTML = `<div class="search-empty">${tf('没有找到与 “{q}” 相关的游戏', 'No games found for “{q}”', { q: esc(q) })}<br><span style="font-size:11.5px;opacity:.75">${t('试试英文名、拼音首字母或常见别名', 'Try an English name, pinyin initials or a common alias')}</span></div>`;
      d.classList.remove('hidden');
      return;
    }
    d.innerHTML = `<div class="search-head"><span>${t('搜索建议', 'Suggestions')}</span><span>${tf('共 {n} 款', '{n} games', { n: fmtNum(total) })}</span></div>` +
      items.map(it => {
        const pc = it.platform_color, pc2 = it.platform_color2;
        const thumb = it.cover_url
          ? `<img src="${esc(it.cover_url)}" alt="" onerror="this.style.display='none';this.nextElementSibling.style.display='grid'"><span class="fallback" style="display:none;--pc1:${pc};--pc2:${pc2}">${esc(it.platform_short)}</span>`
          : `<span class="fallback" style="--pc1:${pc};--pc2:${pc2}">${esc(it.platform_short)}</span>`;
        return `<button class="search-item" data-search-id="${it.id}">
          <span class="search-thumb">${thumb}</span>
          <span class="search-item-main"><span class="search-item-title">${esc(it.title)}</span><span class="search-item-sub">${esc(it.platform_name)}${it.year ? ' · ' + it.year : ''}${it.collection ? ' · ' + esc(it.collection) : ''}</span></span>
          <span class="search-item-arrow">${icon('chevronRight')}</span>
        </button>`;
      }).join('') +
      `<div class="search-head" style="padding-top:8px;border-top:1px solid var(--line);margin-top:4px"><span>${t('按 Enter 在游戏库中查看全部结果', 'Press Enter to view all results in the library')}</span></div>`;
    d.classList.remove('hidden');
  }
  async function fetchSearchDrop(q) {
    const token = ++state.searchToken;
    try {
      const data = await api('/api/games?' + qs({ q, page_size: 6, sort: 'plays' }));
      if (token !== state.searchToken) return;
      if ($('#global-search').value.trim() !== q) return;
      renderSearchDrop(data.items || [], q, data.total || 0);
    } catch (e) { /* ignore */ }
  }
  function onSearchInput() {
    const input = $('#global-search');
    const q = input.value.trim();
    if (state.view === 'library') {
      state.library.q = q;
      clearTimeout(state.libSearchTimer);
      state.libSearchTimer = setTimeout(() => {
        if (state.view !== 'library') return;
        updateLibraryHash();
        loadGames(true);
      }, 280);
    }
    clearTimeout(state.searchTimer);
    if (!q) { hideSearchDrop(); state.searchToken++; return; }
    state.searchTimer = setTimeout(() => fetchSearchDrop(q), 170);
  }
  function onSearchKeydown(e) {
    if (e.key === 'Enter') {
      e.preventDefault();
      const q = $('#global-search').value.trim();
      hideSearchDrop();
      $('#global-search').blur();
      if (state.view === 'library') {
        state.library.q = q;
        updateLibraryHash();
        loadGames(true);
      } else {
        navigate('#/library' + (q ? '?q=' + encodeURIComponent(q) : ''));
      }
    } else if (e.key === 'Escape') {
      hideSearchDrop();
      $('#global-search').blur();
    }
  }

  // ------------------------------------------------------------------ routing
  function parseHash() {
    const raw = (location.hash || '#/home').replace(/^#\/?/, '');
    const [pathPart, queryPart] = raw.split('?');
    const parts = pathPart.split('/').filter(Boolean);
    let view = parts[0] || 'home';
    if (!['home', 'library', 'recent', 'favorites', 'cores', 'settings'].includes(view)) view = 'home';
    return { view, params: new URLSearchParams(queryPart || '') };
  }
  function navigate(hash) {
    if (location.hash === hash) handleRoute();
    else location.hash = hash;
  }

  async function handleRoute() {
    const { view, params } = parseHash();
    state.view = view;
    setNavActive(view);
    setTopbar(view);
    $$('.view').forEach(v => v.classList.remove('active'));
    if (view === 'home') {
      $('#view-home').classList.add('active');
      state.heroIndex = 0;
      renderHome();
      $('#global-search').value = '';
      hideSearchDrop();
      if (!state.home) await loadHome(true);
      else startHeroRotation();
    } else if (view === 'library' || view === 'recent' || view === 'favorites') {
      $('#view-library').classList.add('active');
      initLibraryFromRoute(params);
      if (view !== 'library') $('#global-search').value = '';
      renderLibraryShell();
      await loadGames(true);
    } else if (view === 'cores') {
      $('#view-cores').classList.add('active');
      $('#global-search').value = '';
      await loadCores(true);
    } else if (view === 'settings') {
      $('#view-settings').classList.add('active');
      $('#global-search').value = '';
      renderSettings();
      loadBackupInfo();
      loadDiagnostics();
      if (state.settings.update_check !== false && state.settings.update_feed && !state.update) checkUpdate(false, true);
    }
    gpAfterRender();
  }

  // ------------------------------------------------------------------ event handlers
  function onHomeClick(e) {
    const heroDot = e.target.closest('[data-hero-index]');
    if (heroDot) {
      state.heroIndex = Number(heroDot.dataset.heroIndex) || 0;
      renderHero();
      return;
    }
    const plat = e.target.closest('[data-platform]');
    if (plat) { navigate('#/library?platform=' + encodeURIComponent(plat.dataset.platform)); return; }
    const actionEl = e.target.closest('[data-action]');
    if (actionEl) {
      const action = actionEl.dataset.action;
      const id = actionEl.dataset.id;
      if (action === 'favorite') { e.stopPropagation(); toggleFavorite(id); return; }
      if (action === 'play') { e.stopPropagation(); launchGame(id); return; }
      if (action === 'detail') { e.stopPropagation(); openDetail(id); return; }
      if (action === 'toggle-platforms') { state.showAllPlatforms = !state.showAllPlatforms; renderHome(); return; }
      if (action === 'go-library') { navigate('#/library'); return; }
      if (action === 'go-recent') { navigate('#/recent'); return; }
      if (action === 'go-favorites') { navigate('#/favorites'); return; }
      if (action === 'go-settings') { navigate('#/settings'); return; }
      if (action === 'rescan') { startManualScan(); return; }
    }
    const card = e.target.closest('.game-card');
    if (card) { openDetail(card.dataset.id); return; }
  }

  function onLibraryClick(e) {
    const L = state.library;
    if (e.target.closest('#btn-add-game')) { openAddDialog(); return; }
    if (e.target.closest('#btn-lib-select')) {
      L.selectMode = !L.selectMode;
      L.selected = new Set();
      renderLibraryHead();
      renderLibraryItems();
      return;
    }
    const bulkBtn = e.target.closest('[data-bulk]');
    if (bulkBtn) {
      const act = bulkBtn.dataset.bulk;
      if (act === 'exit') { L.selectMode = false; L.selected = new Set(); renderLibraryHead(); renderLibraryItems(); return; }
      if (act === 'select-all') { L.items.forEach(it => L.selected.add(Number(it.id))); renderLibraryHead(); renderLibraryItems(); return; }
      if (act === 'clear-select') { L.selected = new Set(); renderLibraryHead(); renderLibraryItems(); return; }
      runBulkAction(act);
      return;
    }
    if (e.target.closest('#btn-lib-hidden')) {
      L.hidden = !L.hidden; L.selected = new Set();
      updateLibraryHash();
      loadGames(true);
      return;
    }
    if (e.target.closest('#btn-lib-clear-filters')) {
      L.year = ''; L.genre = ''; L.played = ''; L.hasSave = ''; L.hasCover = ''; L.hidden = false;
      updateLibraryHash();
      loadGames(true);
      return;
    }
    const modeBtn = e.target.closest('[data-view-mode]');
    if (modeBtn) {
      const mode = modeBtn.dataset.viewMode;
      if (mode !== state.library.viewMode) {
        state.library.viewMode = mode;
        try { localStorage.setItem('retrox_view_mode', mode); } catch (err) {}
        renderLibraryHead();
        renderLibraryItems();
      }
      return;
    }
    const platChip = e.target.closest('[data-filter-platform]');
    if (platChip) {
      const L = state.library;
      L.platform = platChip.dataset.filterPlatform || '';
      L.collection = '';
      updateLibraryHash();
      loadGames(true);
      return;
    }
    const colChip = e.target.closest('[data-filter-collection]');
    if (colChip) {
      state.library.collection = colChip.dataset.filterCollection || '';
      loadGames(true);
      return;
    }
    if (e.target.closest('[data-clear-q]')) {
      const L = state.library;
      L.q = '';
      $('#global-search').value = '';
      updateLibraryHash();
      loadGames(true);
      return;
    }
    const actionEl = e.target.closest('[data-action]');
    if (actionEl) {
      const action = actionEl.dataset.action;
      if (action === 'favorite') { e.stopPropagation(); toggleFavorite(actionEl.dataset.id); return; }
      if (action === 'play') { e.stopPropagation(); launchGame(actionEl.dataset.id); return; }
      if (action === 'unhide') { e.stopPropagation(); runBulkAction('unhide', [Number(actionEl.dataset.id)]); return; }
      if (action === 'clear-filters') {
        const L = state.library;
        L.platform = ''; L.collection = ''; L.q = '';
        L.year = ''; L.genre = ''; L.played = ''; L.hasSave = ''; L.hasCover = ''; L.hidden = false;
        if (L.mode === 'library') $('#global-search').value = '';
        updateLibraryHash();
        loadGames(true);
        return;
      }
      if (action === 'go-library') { navigate('#/library'); return; }
      if (action === 'retry-load') { loadGames(true); return; }
    }
    if (e.target.closest('#btn-load-more')) { loadGames(false); return; }
    const card = e.target.closest('.game-card, .game-row');
    if (card) {
      if (e.target.closest('.fav-btn') || e.target.closest('.fav-btn-row') || e.target.closest('.play-orb') || e.target.closest('.row-play') || e.target.closest('.unhide-btn')) return;
      if (L.selectMode) {
        const id = Number(card.dataset.id);
        if (L.selected.has(id)) L.selected.delete(id); else L.selected.add(id);
        renderLibraryHead();
        renderLibraryItems();
        return;
      }
      openDetail(card.dataset.id);
    }
  }

  async function runBulkAction(action, overrideIds) {
    const L = state.library;
    const ids = overrideIds || Array.from(L.selected);
    if (!ids.length) { toast(t('请先选择游戏', 'Select some games first'), 'info', 2000); return; }
    const doRun = async () => {
      try {
        const res = await post('/api/games/batch', { ids, action });
        if (!res.ok) { toast(res.error || t('批量操作失败', 'Batch action failed'), 'error'); return; }
        const labels = {
          favorite: tf('已收藏 {n} 款游戏', 'Favorited {n} games', { n: res.affected }),
          unfavorite: tf('已取消收藏 {n} 款游戏', 'Unfavorited {n} games', { n: res.affected }),
          hide: tf('已隐藏 {n} 款游戏', 'Hid {n} games', { n: res.affected }),
          unhide: tf('已恢复显示 {n} 款游戏', 'Restored {n} games', { n: res.affected }),
          refetch_cover: tf('已加入封面重抓队列：{n} 款', 'Queued cover refetch: {n}', { n: res.queued || 0 }),
          remove: res.message || tf('已移出 {n} 款游戏', 'Removed {n} games', { n: res.affected })
        };
        toast(labels[action] || t('操作完成', 'Done'), 'success', 2600);
        if (action === 'refetch_cover') {
          state.covers.wasRunning = true;
          startCoversPolling();
        }
        if (action === 'hide' || action === 'unhide' || action === 'remove') {
          ids.forEach(id => L.selected.delete(Number(id)));
          if (action === 'remove') L.selectMode = false;
        }
        if (overrideIds) {
          // 单款恢复：只刷新列表
          await loadGames(true);
        } else {
          await loadGames(true);
        }
        if (state.view === 'home') loadHome(false);
      } catch (err) {
        toast(t('批量操作失败：', 'Batch action failed: ') + err.message, 'error');
      }
    };
    if (action === 'hide') {
      confirmAction(t('隐藏游戏', 'Hide Games'), tf('确定隐藏所选的 {n} 款游戏吗？隐藏后可在「已隐藏」中恢复显示。', 'Hide the {n} selected games? You can restore them from Hidden later.', { n: ids.length }), doRun, t('隐藏', 'Hide'));
    } else if (action === 'remove') {
      confirmAction(t('移出游戏库', 'Remove from Library'), tf('确定将所选的 {n} 款游戏移出游戏库吗？仅外部添加的 Windows / 串流游戏可移出，ROM 游戏不会被删除（可选择隐藏）。', 'Remove the {n} selected games from the library? Only externally added Windows / streaming games can be removed; ROM files are never deleted (use Hide instead).', { n: ids.length }), doRun, t('移出', 'Remove'));
    } else {
      doRun();
    }
  }

  function onLibraryChange(e) {
    const L = state.library;
    if (!e.target) return;
    if (e.target.id === 'lib-filter-year') {
      L.year = e.target.value || '';
    } else if (e.target.id === 'lib-filter-genre') {
      L.genre = e.target.value || '';
    } else if (e.target.id === 'lib-filter-status') {
      const v = e.target.value || '';
      L.played = ''; L.hasSave = ''; L.hasCover = '';
      if (v === 'played') L.played = '1';
      else if (v === 'unplayed') L.played = '0';
      else if (v === 'saved') L.hasSave = '1';
      else if (v === 'nosave') L.hasSave = '0';
      else if (v === 'covered') L.hasCover = '1';
      else if (v === 'nocover') L.hasCover = '0';
    } else {
      return;
    }
    L.selected = new Set();
    updateLibraryHash();
    loadGames(true);
  }

  function onModalClick(e) {
    // add-game dialog
    if (e.target.closest('[data-add-close]')) { closeModal(); return; }
    if (e.target.matches && e.target.matches('[data-add-backdrop]')) { closeModal(); return; }
    const addTab = e.target.closest('[data-add-tab]');
    if (addTab) { state.addTab = addTab.dataset.addTab; renderAddDialog(); return; }
    if (e.target.closest('#add-win-browse')) { pickNativePath('file', t('选择 Windows 游戏程序', 'Select Windows game program'), '#add-win-path', '#add-win-browse'); return; }
    if (e.target.closest('#add-win-browse-dir')) { pickNativePath('folder', t('选择 Windows 游戏文件夹', 'Select Windows game folder'), '#add-win-path', '#add-win-browse-dir'); return; }
    if (e.target.closest('#add-win-submit')) { submitAddWin(); return; }
    if (e.target.closest('#add-stream-browse')) { pickNativePath('file', t('选择串流启动程序', 'Select streaming launcher'), '#add-stream-exe', '#add-stream-browse'); return; }
    if (e.target.closest('#add-stream-submit')) { submitAddStream(); return; }
    if (e.target.closest('#add-steam-refresh')) { refreshExternalGames(); return; }
    if (e.target.closest('[data-add-go-settings]')) { closeModal(); navigate('#/settings'); return; }
    const rmGame = e.target.closest('[data-remove-game]');
    if (rmGame) { removeExternalGame(rmGame.dataset.removeGame); return; }
    // dialog actions
    const da = e.target.closest('[data-dialog-action]');
    if (da) {
      const act = da.dataset.dialogAction;
      if (act === 'close') {
        if (state.dialogConfirm) cancelConfirmDialog(); else closeModal();
      } else if (act === 'confirm') {
        const fn = state.dialogConfirm;
        state.dialogConfirm = null;
        closeModal();
        if (fn) fn();
      } else if (act === 'ignore-update') {
        closeModal();
        if (state.update && state.update.latest) {
          post('/api/update/ignore', { version: state.update.latest }).then(res => {
            if (res && res.ok) {
              state.update.ignored = true;
              const box = $('#update-card');
              if (box && state.view === 'settings') box.innerHTML = updateCardHtml();
              toast(t('已忽略此版本', 'Version ignored'), 'info', 2000);
            }
          }).catch(() => {});
        }
      } else if (act === 'open-update') {
        closeModal();
        openUpdateUrl();
      } else if (act === 'go-cores') {
        closeModal(); navigate('#/cores');
      } else if (act === 'go-settings') {
        closeModal(); navigate('#/settings');
      }
      return;
    }
    if (e.target.closest('[data-dialog-backdrop]')) {
      if (e.target.matches('[data-dialog-backdrop]')) { if (state.dialogConfirm) cancelConfirmDialog(); else closeModal(); }
      return;
    }
    // detail modal close (backdrop itself or the close button only)
    const closeEl = e.target.closest('[data-close]');
    if (closeEl) {
      if (closeEl.classList.contains('modal-close') || e.target === closeEl) closeModal();
      if (closeEl.classList.contains('modal-close') || e.target === closeEl) return;
    }
    // setup wizard (does not use modalDetail)
    if (state.wizard) {
      if (e.target.closest('#wiz-pick')) { pickWizardDir(); return; }
      if (e.target.closest('#wiz-next')) { wizardNext(); return; }
      if (e.target.closest('#wiz-back')) { state.wizard.step = 1; renderWizard(); return; }
      if (e.target.closest('#wiz-scan')) { wizardScan(); return; }
      if (e.target.closest('#wiz-skip')) { wizardSkip(); return; }
      if (e.target.closest('#wiz-finish')) { wizardFinish(); return; }
      return;
    }
    if (!state.modalDetail) return;
    const d = state.modalDetail;
    if (e.target.closest('#detail-video-btn')) { toggleDetailVideo(); return; }
    if (e.target.closest('#detail-fav')) { toggleFavorite(d.id); return; }
    if (e.target.closest('#detail-rename-btn')) { startRename(); return; }
    if (e.target.closest('#detail-rename-cancel')) { cancelRename(); return; }
    if (e.target.closest('#detail-rename-save')) { saveRename(); return; }
    if (e.target.closest('#detail-refetch-cover')) { refetchCover(); return; }
    if (e.target.closest('#detail-local-cover')) { setLocalCover(); return; }
    if (e.target.closest('#detail-meta-edit')) { state.metaEditing = true; renderDetail(d); const ta = $('#meta-description'); if (ta) ta.focus(); return; }
    if (e.target.closest('#detail-meta-cancel')) { state.metaEditing = false; renderDetail(d); return; }
    if (e.target.closest('#detail-meta-save')) { saveMeta(); return; }
    if (e.target.closest('#detail-saves-refresh')) { loadDetailSaves(d.id); return; }
    if (e.target.closest('#detail-saves-backup')) { backupGameSaves(); return; }
    if (e.target.closest('#detail-open-saves')) {
      post('/api/open', { which: 'saves' }).then(res => { if (!res.ok) toast(res.error || t('无法打开目录', 'Cannot open folder'), 'error'); }).catch(err => toast(err.message, 'error'));
      return;
    }
    const rs = e.target.closest('[data-restore-game-save]');
    if (rs) { restoreGameSaves(rs.dataset.restoreGameSave); return; }
    const ds = e.target.closest('[data-delete-game-save]');
    if (ds) { deleteGameSaveBackup(ds.dataset.deleteGameSave); return; }
    if (e.target.closest('#detail-play')) {
      const core = $('#detail-core') ? $('#detail-core').value : state.modalCore;
      launchGame(d.id, core, d);
      return;
    }
    if (e.target.closest('#detail-go-cores')) { closeModal(); navigate('#/cores'); return; }
    if (e.target.closest('#detail-remove')) { removeExternalGame(d.id); return; }
    if (e.target.closest('#detail-open-folder')) {
      post('/api/open', { which: 'game', id: d.id }).then(res => { if (!res.ok) toast(res.error || t('无法打开文件夹', 'Cannot open folder'), 'error'); }).catch(err => toast(err.message, 'error'));
      return;
    }
    const rel = e.target.closest('[data-related-id]');
    if (rel) { openDetail(rel.dataset.relatedId); return; }
  }

  function onModalChange(e) {
    if (e.target && e.target.id === 'detail-core') {
      state.modalCore = e.target.value;
    }
  }

  function onModalKeydown(e) {
    if (e.target && e.target.id === 'detail-rename-input') {
      if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); saveRename(); }
      else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); cancelRename(); }
    }
  }

  function onCoresClick(e) {
    const btn = e.target.closest('[data-core-install]');
    if (btn) { installCore(btn.dataset.coreInstall); return; }
    if (e.target.closest('#btn-install-all')) { installAllCores(); return; }
    const folderBtn = e.target.closest('[data-open-folder]');
    if (folderBtn) {
      post('/api/open', { which: folderBtn.dataset.openFolder }).then(res => { if (!res.ok) toast(res.error || t('无法打开目录', 'Cannot open folder'), 'error'); }).catch(err => toast(err.message, 'error'));
      return;
    }
    if (e.target.closest('[data-action="retry-cores"]')) loadCores(true);
  }

  function onSettingsClick(e) {
    const themeBtn = e.target.closest('[data-theme-pick]');
    if (themeBtn) {
      const theme = themeBtn.dataset.themePick;
      state.settings.theme = theme;
      applyTheme(theme);
      $$('[data-theme-pick]').forEach(b => b.classList.toggle('active', b.dataset.themePick === theme));
      saveSetting({ theme }, { silent: true });
      return;
    }
    const folderBtn = e.target.closest('[data-open-folder]');
    if (folderBtn) {
      post('/api/open', { which: folderBtn.dataset.openFolder }).then(res => { if (!res.ok) toast(res.error || t('无法打开目录', 'Cannot open folder'), 'error'); }).catch(err => toast(err.message, 'error'));
      return;
    }
    const appBtn = e.target.closest('[data-appearance-pick]');
    if (appBtn) {
      const val = appBtn.dataset.appearancePick;
      saveSetting({ appearance: val }, { silent: true }).then(res => {
        if (res) { applyAppearance(); renderSettings(); toast(t('外观已更新', 'Appearance updated'), 'success', 1800); }
      });
      return;
    }
    if (e.target.closest('#btn-covers-start')) { startCoverFetch(false); return; }
    if (e.target.closest('#btn-covers-retry')) { startCoverFetch(true); return; }
    if (e.target.closest('#btn-covers-pause')) { toggleCoversPause(); return; }
    if (e.target.closest('#btn-backup-create')) { createBackup(); return; }
    if (e.target.closest('#btn-backup-refresh')) { loadBackupInfo(); return; }
    const rb = e.target.closest('[data-restore-backup]');
    if (rb) { restoreBackup(rb.dataset.restoreBackup); return; }
    const db = e.target.closest('[data-delete-backup]');
    if (db) { deleteBackup(db.dataset.deleteBackup); return; }
    if (e.target.closest('#btn-check-update')) { checkUpdate(true, false); return; }
    if (e.target.closest('#btn-update-open')) { openUpdateUrl(); return; }
    if (e.target.closest('#btn-update-ignore')) {
      if (state.update && state.update.latest) {
        post('/api/update/ignore', { version: state.update.latest }).then(res => {
          if (res && res.ok) {
            state.update.ignored = true;
            const box = $('#update-card'); if (box) box.innerHTML = updateCardHtml();
            toast(t('已忽略此版本', 'Version ignored'), 'info', 2000);
          }
        }).catch(() => {});
      }
      return;
    }
    if (e.target.closest('#set-save-update-feed')) {
      const inp = $('#set-update-feed');
      const val = ((inp && inp.value) || '').trim();
      saveSetting({ update_feed: val }, { silent: true }).then(res => {
        if (res) {
          state.update = null;
          const box = $('#update-card'); if (box) box.innerHTML = updateCardHtml();
          toast(t('更新清单地址已保存', 'Update manifest saved'), 'success', 2000);
          if (val) checkUpdate(true, false);
        }
      });
      return;
    }
    if (e.target.closest('#btn-diag-refresh')) { loadDiagnostics(); return; }
    if (e.target.closest('#btn-diag-copy')) { copyDiagnostics(); return; }
    if (e.target.closest('#btn-diag-export')) { exportDiagnostics(); return; }
    if (e.target.closest('#set-pick-romroot')) { pickNativePath('folder', t('选择 ROM 根目录', 'Select ROM root folder'), '#set-rom-root', '#set-pick-romroot'); return; }
    if (e.target.closest('#set-pick-retroarch')) { pickNativePath('file', t('选择 RetroArch 可执行文件', 'Select RetroArch executable'), '#set-retroarch-path', '#set-pick-retroarch'); return; }
    if (e.target.closest('#set-save-retroarch')) {
      const inp = $('#set-retroarch-path');
      const val = ((inp && inp.value) || '').trim();
      saveSetting({ retroarch_path: val }, { silent: true }).then(res => {
        if (res) { toast(t('RetroArch 路径已保存', 'RetroArch path saved'), 'success', 1800); loadCores(false); }
      });
      return;
    }
    if (e.target.closest('#set-apply-root')) {
      const val = (($('#set-rom-root').value || '').trim()).replace(/^"|"$/g, '');
      if (!val) { toast(t('请输入或选择 ROM 根目录路径', 'Enter or choose a ROM root folder path'), 'warn'); return; }
      const cur = (Array.isArray(state.settings.rom_roots) && state.settings.rom_roots.length ? state.settings.rom_roots : (state.settings.rom_root ? [state.settings.rom_root] : [])).slice();
      if (cur.some(d => d.toLowerCase() === val.toLowerCase())) {
        toast(t('该目录已在 ROM 目录列表中', 'This folder is already in the ROM folder list'), 'info', 2200);
        return;
      }
      cur.push(val);
      const btn = $('#set-apply-root');
      btn.disabled = true; btn.innerHTML = `<span class="spinner"></span>${t('正在应用…', 'Applying…')}`;
      saveSetting({ rom_roots: cur }).then(res => {
        if (btn) { btn.disabled = false; btn.innerHTML = `${icon('plus')}${t('添加并扫描', 'Add & Scan')}`; }
        if (res) {
          const inp = $('#set-rom-root'); if (inp) inp.value = '';
          toast(t('已添加 ROM 目录，正在重新扫描游戏库', 'ROM folder added, rescanning library'), 'success', 2400);
        }
      });
      return;
    }
    const rmRomRoot = e.target.closest('[data-remove-romroot]');
    if (rmRomRoot) {
      const dir = rmRomRoot.dataset.removeRomroot;
      const cur = (Array.isArray(state.settings.rom_roots) && state.settings.rom_roots.length ? state.settings.rom_roots : (state.settings.rom_root ? [state.settings.rom_root] : [])).filter(d => d !== dir);
      if (!cur.length) { toast(t('至少需要保留一个 ROM 目录', 'At least one ROM folder must be kept'), 'warn', 2200); return; }
      saveSetting({ rom_roots: cur }).then(res => {
        if (res) toast(t('已移除 ROM 目录，正在重新扫描游戏库', 'ROM folder removed, rescanning library'), 'success', 2400);
      });
      return;
    }
    if (e.target.closest('#set-rescan')) { startManualScan(); return; }
    if (e.target.closest('#btn-rerun-wizard')) {
      const root = (state.settings.rom_roots || [])[0] || state.settings.rom_root || '';
      state.wizard = { step: 1, romDir: root, scanning: false, scanDone: false, autoFetch: state.settings.auto_cover_fetch !== false };
      showWizard(1);
      return;
    }
    if (e.target.closest('#btn-add-win')) { openAddDialog('win'); return; }
    if (e.target.closest('#btn-add-stream')) { openAddDialog('stream'); return; }
    if (e.target.closest('#set-pick-windir')) { pickNativePath('folder', t('选择 Windows 游戏目录', 'Select Windows games folder'), '#set-win-dir-input', '#set-pick-windir'); return; }
    if (e.target.closest('#set-add-windir')) {
      const inp = $('#set-win-dir-input');
      const val = ((inp && inp.value) || '').trim().replace(/^"|"$/g, '');
      if (!val) { toast(t('请输入或选择要扫描的游戏目录', 'Enter or choose a games folder to scan'), 'warn'); return; }
      const dirs = (Array.isArray(state.settings.win_dirs) ? state.settings.win_dirs : []).slice();
      if (!dirs.some(d => d.toLowerCase() === val.toLowerCase())) dirs.push(val);
      saveSetting({ win_dirs: dirs }, { silent: true }).then(res => {
        if (res) { toast(t('已添加扫描目录并同步外部游戏', 'Folder added and external games synced'), 'success'); refreshExternalUI(); }
      });
      return;
    }
    const rmDir = e.target.closest('[data-remove-windir]');
    if (rmDir) {
      const dir = rmDir.dataset.removeWindir;
      const dirs = (Array.isArray(state.settings.win_dirs) ? state.settings.win_dirs : []).filter(d => d !== dir);
      saveSetting({ win_dirs: dirs }, { silent: true }).then(res => { if (res) { toast(t('已移除扫描目录', 'Folder removed'), 'success'); refreshExternalUI(); } });
      return;
    }
    if (e.target.closest('#set-pick-steam')) { pickNativePath('folder', t('选择 Steam 安装目录', 'Select Steam folder'), '#set-steam-dir', '#set-pick-steam'); return; }
    if (e.target.closest('#set-save-steam')) {
      const val = (($('#set-steam-dir') && $('#set-steam-dir').value) || '').trim();
      saveSetting({ steam_dir: val }, { silent: true }).then(res => {
        if (res) {
          const x = res.external || {};
          toast(tf('Steam 库已刷新：{n} 款游戏', 'Steam library refreshed: {n} games', { n: x.steam || 0 }) + (x.steam_dir ? '' : t('（未检测到 Steam 目录）', ' (no Steam folder detected)')), x.steam_dir ? 'success' : 'warn', 3200);
          refreshExternalUI();
        }
      });
      return;
    }
    if (e.target.closest('#set-refresh-external')) { refreshExternalGames(); return; }
  }

  function onSettingsChange(e) {
    const el = e.target;
    if (!el) return;
    if (el.id === 'set-language') {
      const val = el.value;
      state.settings.language = val;
      saveSetting({ language: val }, { silent: true }).then(res => {
        if (!res) return;
        const changed = applyLanguage();
        updateSidebar();
        loadHome(false).then(() => {
          if (state.view === 'settings') renderSettings();
          if (isLibraryView()) loadGames(true);
        });
        toast(t('语言已切换', 'Language changed'), 'success', 1800);
      });
      return;
    }
    if (!el.dataset || !el.dataset.setting) return;
    const key = el.dataset.setting;
    let value;
    if (el.type === 'checkbox') value = el.checked;
    else value = el.value;
    state.settings[key] = value;
    saveSetting({ [key]: value }, { silent: true }).then(res => {
      if (res) toast(t('设置已保存', 'Settings saved') + (['video_driver', 'fullscreen', 'video_smooth', 'integer_scale'].includes(key) ? t('，下次启动游戏生效', ' — applies next launch') : ''), 'success', 2000);
      if (res && key === 'steam_cover') refreshExternalUI();
      if (res && key === 'auto_cover_fetch' && state.view === 'settings') renderSettings();
    });
  }

  function onLaunchOverlayClick(e) {
    if (e.target.closest('#launch-stop')) { confirmStopGame(); return; }
    if (e.target.closest('#launch-focus')) { focusGame(); return; }
    if (e.target.closest('#launch-minimize')) { minimizeLaunchOverlay(); return; }
  }

  function onScanOverlayClick(e) {
    if (e.target.closest('#scan-close')) { hideScanOverlay(); return; }
    if (e.target.closest('#scan-go-settings')) { hideScanOverlay(); navigate('#/settings'); return; }
  }

  function onKeydown(e) {
    const tag = (e.target && e.target.tagName || '').toLowerCase();
    const typing = tag === 'input' || tag === 'textarea' || tag === 'select';
    if (e.key === 'Escape') {
      if (state.gpStack.length) { gpPopTopLayer(); e.preventDefault(); return; }
      if (state.gp.helpVisible) { gpToggleHelp(false); e.preventDefault(); return; }
      if (state.dialogConfirm) { cancelConfirmDialog(); e.preventDefault(); return; }
      if (state.modalGameId) { closeModal(); return; }
      if (state.overlayVisible) return;
      if ($('#scan-overlay') && !$('#scan-overlay').classList.contains('hidden') && state.scan && state.scan.error) { hideScanOverlay(); return; }
      if (typing) { e.target.blur(); hideSearchDrop(); }
      return;
    }
    if (e.key === '?' && !typing && !state.gpStack.length) {
      e.preventDefault();
      gpToggleHelp();
      return;
    }
    if (e.key === '/' && !typing && !state.modalGameId && !state.overlayVisible) {
      e.preventDefault();
      $('#global-search').focus();
      return;
    }
    if (e.key === 'Enter' && !typing) {
      const card = e.target.closest && e.target.closest('.game-card, .game-row');
      if (card) { e.preventDefault(); openDetail(card.dataset.id); return; }
      if (state.modalGameId && state.modalDetail) {
        const play = $('#detail-play');
        if (play) { e.preventDefault(); play.click(); }
      }
    }
  }

  function bindEvents() {
    $('#view-home').addEventListener('click', onHomeClick);
    $('#view-home').addEventListener('keydown', e => {
      if (e.key === 'Enter' && e.target.classList && e.target.classList.contains('game-card')) openDetail(e.target.dataset.id);
    });
    $('#view-home').addEventListener('mouseover', e => { if (e.target.closest && e.target.closest('#hero')) state.heroPaused = true; });
    $('#view-home').addEventListener('mouseout', e => {
      const hero = e.target.closest && e.target.closest('#hero');
      if (hero && !hero.contains(e.relatedTarget)) state.heroPaused = false;
    });
    $('#view-library').addEventListener('click', onLibraryClick);
    $('#view-library').addEventListener('change', e => {
      if (e.target && e.target.id === 'lib-sort') {
        state.library.sort = e.target.value;
        updateLibraryHash();
        loadGames(true);
      } else if (e.target && e.target.id && e.target.id.indexOf('lib-filter-') === 0) {
        onLibraryChange(e);
      }
    });
    $('#view-library').addEventListener('keydown', e => {
      if (e.key === 'Enter' && e.target.classList && (e.target.classList.contains('game-card') || e.target.classList.contains('game-row'))) openDetail(e.target.dataset.id);
    });
    $('#modal-root').addEventListener('click', onModalClick);
    $('#modal-root').addEventListener('change', onModalChange);
    $('#modal-root').addEventListener('keydown', onModalKeydown);
    $('#view-cores').addEventListener('click', onCoresClick);
    $('#view-settings').addEventListener('click', onSettingsClick);
    $('#view-settings').addEventListener('change', onSettingsChange);
    $('#launch-overlay').addEventListener('click', onLaunchOverlayClick);
    $('#scan-overlay').addEventListener('click', onScanOverlayClick);

    // 手柄导航：状态提示与帮助、连接事件、鼠标/键盘输入时自动退出焦点环
    const gpStatus = $('#gp-status');
    if (gpStatus) gpStatus.addEventListener('click', () => gpToggleHelp(true));
    const gpHelp = $('#gp-help');
    if (gpHelp) gpHelp.addEventListener('click', e => { if (e.target === gpHelp || e.target.closest('#gp-help-close')) gpToggleHelp(false); });
    const sessionMini = $('#session-mini');
    if (sessionMini) sessionMini.addEventListener('click', e => {
      if (e.target.closest('#mini-focus')) { focusGame(); return; }
      if (e.target.closest('#mini-stop')) { confirmStopGame(); return; }
    });
    window.addEventListener('gamepadconnected', e => {
      state.gp.connected = true;
      state.gp.padId = (e.gamepad && e.gamepad.id) || '';
      gpUpdateStatus();
      toast(t('手柄已连接：A 确认 · Y 启动 · X 菜单 · Select 搜索 · Start 快捷菜单', 'Gamepad connected: A OK · Y Launch · X Actions · Select Search · Start Menu'), 'success', 3600);
    });
    window.addEventListener('gamepaddisconnected', () => {
      if (!gpFirstPad()) { state.gp.connected = false; gpUpdateStatus(); }
    });
    window.addEventListener('pointerdown', e => {
      // 手柄弹层内用鼠标点击不退出手柄焦点环，方便鼠标与手柄混用测试
      if (e.target.closest && e.target.closest('#gp-layer-root, #gp-help')) return;
      if (state.gp.active) { state.gp.active = false; gpClearRing(); }
    }, true);
    window.addEventListener('keydown', e => {
      if (handleOskPhysicalKey(e)) return;
      if (state.gp.active && e.key !== 'Tab') { state.gp.active = false; gpClearRing(); }
    }, true);

    $$('.nav-item').forEach(b => b.addEventListener('click', () => navigate('#/' + b.dataset.nav)));
    window.addEventListener('hashchange', handleRoute);
    $('#btn-random').addEventListener('click', async () => {
      try {
        const L = state.library;
        const inLib = state.view === 'library';
        const data = await api('/api/random?' + qs({
          platform: inLib ? L.platform : '', q: inLib ? L.q : '',
          favorites: state.view === 'favorites' ? 1 : ''
        }));
        if (data.game) openDetail(data.game.id);
        else toast(t('当前筛选条件下没有可随机选择的游戏', 'No games to pick from with the current filters'), 'info');
      } catch (e) { toast(t('随机选择失败：', 'Random pick failed: ') + e.message, 'error'); }
    });
    $('#btn-scan-top').addEventListener('click', () => startManualScan());
    $('#btn-settings-top').addEventListener('click', () => navigate('#/settings'));

    const search = $('#global-search');
    search.addEventListener('input', onSearchInput);
    search.addEventListener('keydown', onSearchKeydown);
    search.addEventListener('focus', () => { const q = search.value.trim(); if (q) fetchSearchDrop(q); });
    $('#search-drop').addEventListener('mousedown', e => e.preventDefault());
    $('#search-drop').addEventListener('click', e => {
      const item = e.target.closest('[data-search-id]');
      if (item) {
        hideSearchDrop();
        search.blur();
        openDetail(item.dataset.searchId);
      }
    });
    document.addEventListener('click', e => {
      if (!e.target.closest || !e.target.closest('#search-wrap')) hideSearchDrop();
    });
    document.addEventListener('keydown', onKeydown);

    // Restore view mode preference.
    try {
      const vm = localStorage.getItem('retrox_view_mode');
      if (vm === 'grid' || vm === 'list') state.library.viewMode = vm;
    } catch (e) { /* ignore */ }
  }

  // ------------------------------------------------------------------ gamepad navigation
  const GP_VIEWS = ['home', 'library', 'recent', 'favorites', 'cores', 'settings'];
  const GP_SELECTOR = [
    'button:not([disabled])',
    'a[href]',
    'select:not([disabled])',
    'input[type="checkbox"]:not([disabled])',
    'input[type="text"]:not([disabled])',
    'input[type="search"]:not([disabled])',
    'input[type="number"]:not([disabled])',
    'input[type="url"]:not([disabled])',
    'textarea:not([disabled])',
    '[role="button"][tabindex]',
    '.game-card', '.game-row', '.continue-card', '.related-card'
  ].join(',');
  const GP_EXCLUDE_SEL = '.game-card .fav-btn, .game-row .fav-btn-row, .game-row .row-play, .game-card .play-orb, .continue-card .cc-play, .search-drop, #toast-root, #gp-help';
  let gpLayerSeq = 0;

  function isGpTextInput(el) {
    if (!el || !el.tagName) return false;
    if (el.tagName === 'TEXTAREA') return true;
    if (el.tagName !== 'INPUT') return false;
    return !['checkbox', 'radio', 'button', 'submit', 'range', 'file', 'hidden'].includes(String(el.type || 'text').toLowerCase());
  }

  function gpLayerRoot() { return $('#gp-layer-root'); }
  function gpTopEntry() { return state.gpStack.length ? state.gpStack[state.gpStack.length - 1] : null; }

  function gpScope() {
    if (state.gp.helpVisible) {
      const gh = $('#gp-help');
      if (gh) return { key: 'gphelp', root: gh };
    }
    const top = gpTopEntry();
    if (top && top.el && top.el.isConnected) return { key: 'gpl:' + top.id, root: top.el };
    const lo = $('#launch-overlay');
    if (lo && !lo.classList.contains('hidden') && lo.children.length) return { key: 'launch', root: lo };
    const mr = $('#modal-root');
    if (mr && mr.children.length) {
      const panel = mr.firstElementChild && mr.firstElementChild.firstElementChild;
      const pcls = panel ? String(panel.className || '').split(' ')[0] : '';
      return { key: `modal:${pcls}:${state.modalDetail ? 'ready' : 'loading'}:${state.addTab || ''}`, root: mr };
    }
    const so = $('#scan-overlay');
    if (so && !so.classList.contains('hidden') && so.children.length) return { key: 'scan', root: so };
    return { key: 'view:' + state.view, root: document };
  }

  function gpVisual(el) {
    if (!el) return null;
    if (el.matches && el.matches('input[type="checkbox"]')) return el.closest('.toggle-row') || el.closest('.switch') || el;
    if (el.tagName === 'SELECT') return el.closest('.select-wrap') || el;
    return el;
  }

  function gpVisible(el) {
    if (!el || !el.isConnected) return false;
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') return false;
    if (el.closest && el.closest('.hidden, [hidden], .search-drop, #gp-help, #toast-root')) return false;
    const vis = gpVisual(el) || el;
    const r = vis.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    const cs = getComputedStyle(vis);
    if (cs.visibility === 'hidden' || cs.display === 'none' || parseFloat(cs.opacity || '1') <= 0.05) return false;
    if (el.matches && el.matches('input[type="checkbox"]')) {
      const row = el.closest('.toggle-row') || el.closest('.switch');
      if (!row || row.getBoundingClientRect().width < 2) return false;
    }
    return true;
  }

  function gpCandidates(root) {
    if (!root) return [];
    let list = Array.from(root.querySelectorAll(GP_SELECTOR));
    if (root === document) {
      list = list.filter(el => !el.closest('#modal-root, #gp-layer-root, #launch-overlay, #scan-overlay, .view:not(.active), .search-drop, #toast-root, #gp-help'));
    }
    return list.filter(el => !el.closest(GP_EXCLUDE_SEL) && gpVisible(el));
  }

  function gpDefaultFocus(scope) {
    const root = scope.root;
    const cands = gpCandidates(root);
    if (!cands.length) return null;
    const pick = sel => {
      const el = root.querySelector(sel);
      return el && cands.includes(el) ? el : null;
    };
    if (scope.key.startsWith('gpl:')) {
      const top = gpTopEntry();
      if (top && top.kind === 'osk') return pick('[data-osk-pos="2-3"]') || pick('.osk-key') || cands[0];
      if (top && top.kind === 'pick') return pick('.gp-opt.active') || pick('.gp-opt') || cands[0];
      return pick('[data-gp-default="1"]') || pick('.gp-menu-item') || cands[0];
    }
    if (scope.key === 'gphelp') return pick('#gp-help-close') || cands[0];
    if (scope.key === 'launch') return pick('#launch-focus') || pick('#launch-stop') || cands[0];
    if (scope.key.startsWith('modal')) {
      if (state.dialogConfirm || root.querySelector('[role="alertdialog"]')) return pick('[data-dialog-action="close"]') || cands[0];
      return pick('#detail-play') || pick('#detail-go-cores') || pick('.dialog-actions .btn.primary') || pick('.dialog-actions .btn')
        || pick('.add-tab.active') || pick('.add-card .btn.primary') || pick('.modal-close') || cands[0];
    }
    if (scope.key === 'scan') return pick('#scan-go-settings') || pick('#scan-close') || cands[0];
    if (state.view === 'home') {
      const heroPlay = pick('#hero .hero-actions .btn.primary') || pick('#hero .hero-actions .btn');
      if (heroPlay) return heroPlay;
    }
    const viewCands = cands.filter(el => el.closest('.view.active'));
    if (['library', 'recent', 'favorites'].includes(state.view)) {
      const cards = viewCands.filter(el => el.matches('.game-card, .game-row'));
      if (cards.length) return cards[0];
      if (state.library.loading) return null;
      const emptyBtn = viewCands.find(el => el.closest('.empty-state') && el.matches('.btn'));
      if (emptyBtn) return emptyBtn;
    }
    const order = state.view === 'cores' ? ['.core-card .btn', '.btn.primary', '.btn']
      : state.view === 'settings' ? ['.btn.primary', '.btn']
      : ['.game-card', '.game-row', '.continue-card', '.platform-card', '.btn.primary', '.btn'];
    for (const sel of order) {
      const hit = viewCands.find(c => c.matches(sel));
      if (hit) return hit;
    }
    if (viewCands[0]) return viewCands[0];
    return pick('.nav-item.active') || pick('.nav-item') || cands[0];
  }

  function gpFocusDescriptor(el) {
    if (!el) return '';
    if (el.id) return '#' + (window.CSS && CSS.escape ? CSS.escape(el.id) : el.id);
    const d = el.dataset || {};
    const escVal = v => (window.CSS && CSS.escape ? CSS.escape(String(v)) : String(v));
    if (d.oskPos) return `[data-osk-pos="${escVal(d.oskPos)}"]`;
    if (d.gpCmd) return `[data-gp-cmd="${escVal(d.gpCmd)}"]`;
    if (d.gpIdx !== undefined) return `[data-gp-idx="${escVal(d.gpIdx)}"]`;
    if (d.oskGid) return `[data-osk-gid="${escVal(d.oskGid)}"]`;
    if (d.setting) return `[data-setting="${d.setting}"]`;
    if (d.coreInstall) return `[data-core-install="${d.coreInstall}"]`;
    if (d.themePick) return `[data-theme-pick="${d.themePick}"]`;
    if (el.hasAttribute('data-filter-platform')) return `[data-filter-platform="${escVal(d.filterPlatform)}"]`;
    if (el.hasAttribute('data-filter-collection')) return `[data-filter-collection="${escVal(d.filterCollection)}"]`;
    if (d.viewMode) return `[data-view-mode="${escVal(d.viewMode)}"]`;
    if (el.hasAttribute('data-clear-q')) return '[data-clear-q]';
    if (el.closest && el.closest('#hero') && d.action) return `#hero [data-action="${d.action}"]`;
    if (d.platform && el.classList && el.classList.contains('platform-card')) return `.platform-card[data-platform="${d.platform}"]`;
    if (d.addTab) return `.add-tab[data-add-tab="${d.addTab}"]`;
    if (d.nav) return `.nav-item[data-nav="${d.nav}"]`;
    if (d.id) {
      if (el.classList && el.classList.contains('game-card')) return `.game-card[data-id="${d.id}"]`;
      if (el.classList && el.classList.contains('game-row')) return `.game-row[data-id="${d.id}"]`;
      if (el.classList && el.classList.contains('continue-card')) return `.continue-card[data-id="${d.id}"]`;
      if (el.classList && el.classList.contains('related-card')) return `.related-card[data-related-id="${d.id}"]`;
      return `[data-id="${d.id}"]`;
    }
    if (d.action) return `[data-action="${d.action}"]`;
    return '';
  }

  function gpRecoverFocus(scope, cands) {
    const key = state.gp.focusKey;
    if (!key) return null;
    let again = null;
    try { again = scope.root.querySelector(key); } catch (e) { again = null; }
    if (again && cands.includes(again)) return again;
    return null;
  }

  function gpClearRing() {
    if (state.gp.focusEl) {
      const ov = gpVisual(state.gp.focusEl);
      if (ov) ov.classList.remove('gp-focus');
    }
    state.gp.focusEl = null;
    state.gp.focusKey = '';
    state.gp.scopeKey = '';
  }

  function gpSetFocus(el, opts) {
    if (!el || !document.contains(el)) return;
    const old = state.gp.focusEl;
    if (old && old !== el) {
      const ov = gpVisual(old);
      if (ov) ov.classList.remove('gp-focus');
    }
    state.gp.focusEl = el;
    state.gp.focusKey = gpFocusDescriptor(el);
    const v = gpVisual(el);
    if (v) v.classList.add('gp-focus');
    try { el.focus({ preventScroll: true }); } catch (e) { try { el.focus(); } catch (e2) {} }
    if (!opts || !opts.noScroll) {
      const target = v || el;
      try { target.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'auto' }); } catch (e) { try { target.scrollIntoView(); } catch (e2) {} }
    }
    state.heroPaused = !!(el.closest && el.closest('#hero'));
    state.gp.scopeKey = gpScope().key;
    state.gp.pendingDefault = false;
  }

  function gpAfterRender() {
    if (!state.gp.active) return;
    const scope = gpScope();
    const cands = gpCandidates(scope.root);
    const cur = state.gp.focusEl;
    const scopeChanged = state.gp.scopeKey !== scope.key;
    if (!scopeChanged && cur && document.contains(cur) && cands.includes(cur)) return;
    if (!scopeChanged) {
      const again = gpRecoverFocus(scope, cands);
      if (again) { gpSetFocus(again); return; }
    }
    const def = gpDefaultFocus(scope);
    if (def) gpSetFocus(def);
    else gpClearRing();
  }

  function gpAdjustSelect(sel, delta) {
    const opts = Array.from(sel.options || []);
    if (!opts.length) return;
    const idx = Math.max(0, Math.min(opts.length - 1, (sel.selectedIndex || 0) + delta));
    if (idx === sel.selectedIndex) return;
    sel.selectedIndex = idx;
    clearTimeout(state.gp._selTimer);
    state.gp._selTimer = setTimeout(() => {
      if (sel.isConnected) sel.dispatchEvent(new Event('change', { bubbles: true }));
    }, 280);
  }

  function gpScrollElement() {
    const top = gpTopEntry();
    if (top) return top.el.querySelector('.gp-scroll') || top.el.querySelector('.gp-card') || top.el;
    const mr = $('#modal-root');
    if (mr && mr.children.length) return mr.querySelector('.detail-body') || mr.querySelector('.add-card') || mr.querySelector('.wizard-card') || mr.querySelector('.dialog-card') || mr;
    return document.scrollingElement || document.documentElement;
  }

  function gpMove(dir) {
    const scope = gpScope();
    const cands = gpCandidates(scope.root);
    if (!cands.length) return;
    const cur = state.gp.focusEl;
    if (!cur || !document.contains(cur) || !cands.includes(cur)) {
      const def = gpDefaultFocus(scope);
      if (def) gpSetFocus(def);
      return;
    }
    if (cur.tagName === 'SELECT' && (dir === 'left' || dir === 'right') && scope.key.indexOf('gpl:') !== 0) {
      gpAdjustSelect(cur, dir === 'right' ? 1 : -1);
      return;
    }
    if (cur.classList && cur.classList.contains('nav-item')) {
      if (dir === 'left') return;
      if (dir === 'right') {
        const mainDef = gpDefaultFocus({ key: 'view:' + state.view, root: document });
        if (mainDef && !mainDef.classList.contains('nav-item')) { gpSetFocus(mainDef); return; }
      }
    }
    const cr = (gpVisual(cur) || cur).getBoundingClientRect();
    const ccx = cr.left + cr.width / 2, ccy = cr.top + cr.height / 2;
    let best = null, bestScore = Infinity;
    for (const el of cands) {
      if (el === cur) continue;
      const r = (gpVisual(el) || el).getBoundingClientRect();
      if (r.width < 2 || r.height < 2) continue;
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      const dx = cx - ccx, dy = cy - ccy;
      let primary, perp, overlap;
      if (dir === 'left') {
        if (dx > -6) continue;
        primary = -dx; perp = Math.abs(dy);
        overlap = Math.min(cr.bottom, r.bottom) - Math.max(cr.top, r.top);
      } else if (dir === 'right') {
        if (dx < 6) continue;
        primary = dx; perp = Math.abs(dy);
        overlap = Math.min(cr.bottom, r.bottom) - Math.max(cr.top, r.top);
      } else if (dir === 'up') {
        if (dy > -6) continue;
        primary = -dy; perp = Math.abs(dx);
        overlap = Math.min(cr.right, r.right) - Math.max(cr.left, r.left);
      } else {
        if (dy < 6) continue;
        primary = dy; perp = Math.abs(dx);
        overlap = Math.min(cr.right, r.right) - Math.max(cr.left, r.left);
      }
      const perpCost = overlap > 0 ? perp * 0.22 : perp * 2.4 + 70;
      const score = primary + perpCost;
      if (score < bestScore) { bestScore = score; best = el; }
    }
    if (dir === 'down' && isLibraryView() && scope.key.indexOf('view:') === 0 && state.library.hasMore && !state.library.loading) {
      const cards = cands.filter(el => el.matches('.game-card, .game-row'));
      const lastFew = best ? cards.slice(-4).includes(best) : true;
      if (lastFew && cards.includes(cur)) loadGames(false);
    }
    if (best) gpSetFocus(best);
  }

  // ------------------------------------------------------------- gp overlay stack
  function gpPushLayer(kind, html, opts) {
    opts = opts || {};
    const root = gpLayerRoot();
    if (!root) return null;
    const wrap = document.createElement('div');
    wrap.className = 'gp-backdrop';
    wrap.dataset.gpKind = kind;
    wrap.innerHTML = html;
    root.appendChild(wrap);
    const entry = {
      id: ++gpLayerSeq, kind, el: wrap, meta: opts.meta || {},
      prevEl: state.gp.focusEl, prevKey: state.gp.focusKey,
      onClick: opts.onClick || null, onOk: opts.onOk || null
    };
    state.gpStack.push(entry);
    if (kind === 'osk') state.gpOsk = entry;
    state.gp.repeatDir = '';
    state.gp.nextRepeatAt = Date.now() + 380;
    wrap.addEventListener('click', e => {
      if (e.target === wrap) { gpPopLayer(entry); return; }
      if (entry.onClick) entry.onClick(e, entry);
    });
    gpAfterRender();
    return entry;
  }

  function gpPopLayer(entry) {
    if (!entry) return;
    const idx = state.gpStack.indexOf(entry);
    if (idx < 0) return;
    state.gpStack.splice(idx, 1);
    entry.el.remove();
    if (state.gpOsk === entry) state.gpOsk = null;
    clearTimeout(entry.meta.searchTimer);
    gpClearRing();
    const restore = (entry.prevEl && document.contains(entry.prevEl) && entry.prevEl.closest('.hidden') === null)
      ? entry.prevEl : null;
    state.gp.repeatDir = '';
    state.gp.nextRepeatAt = Date.now() + 300;
    if (restore && (!gpScope().root || gpScope().root === document || gpScope().root.contains(restore))) gpSetFocus(restore);
    else gpAfterRender();
  }

  function gpPopTopLayer() {
    const top = gpTopEntry();
    if (top) gpPopLayer(top);
  }

  function closeAllGpLayers() {
    const bottom = state.gpStack[0];
    const restore = bottom && bottom.prevEl && document.contains(bottom.prevEl) ? bottom.prevEl : null;
    state.gpStack.forEach(e => e.el.remove());
    state.gpStack = [];
    state.gpOsk = null;
    gpClearRing();
    state.gp.repeatDir = '';
    if (restore) gpSetFocus(restore);
    else gpAfterRender();
  }

  function gpPushMenu(opts) {
    const items = opts.items || [];
    const listHtml = items.map(it => `<button type="button" class="gp-menu-item" data-gp-cmd="${esc(it.cmd)}" ${it.default ? 'data-gp-default="1"' : ''}>${icon(it.icon || 'chevronRight')}<span class="gp-mi-body"><b>${esc(it.label)}</b>${it.hint ? `<small>${esc(it.hint)}</small>` : ''}</span></button>`).join('');
    const html = `<div class="gp-card" role="dialog" aria-modal="true"><div class="gp-card-head">${icon(opts.icon || 'gamepad')}<h3>${esc(opts.title || '')}</h3><button type="button" class="btn ghost sm" data-gp-cmd="__close">✕</button></div>${opts.sub ? `<p class="gp-card-sub">${esc(opts.sub)}</p>` : ''}<div class="gp-scroll">${listHtml}</div></div>`;
    return gpPushLayer('menu', html, {
      meta: { onPick: opts.onPick },
      onClick: (e, entry) => {
        const btn = e.target.closest('[data-gp-cmd]');
        if (!btn || !entry.el.contains(btn)) return;
        const cmd = btn.dataset.gpCmd;
        if (cmd === '__close') { gpPopLayer(entry); return; }
        const fn = entry.meta.onPick;
        gpPopLayer(entry);
        if (fn) fn(cmd);
      }
    });
  }

  function gpPushConfirm(opts) {
    const html = `<div class="gp-card" role="alertdialog" aria-modal="true" style="width:min(520px,92vw)"><div class="gp-card-head">${icon('alert')}<h3>${esc(opts.title || '')}</h3></div><div class="gp-dialog-msg">${esc(opts.message || '')}</div><div class="gp-dialog-actions"><button type="button" class="btn ghost" data-gp-cmd="cancel" data-gp-default="1">${esc(t('取消', 'Cancel'))}</button><button type="button" class="btn ${opts.danger ? 'danger' : 'primary'}" data-gp-cmd="ok">${esc(opts.okLabel || t('确定', 'Confirm'))}</button></div></div>`;
    return gpPushLayer('confirm', html, {
      meta: { onOk: opts.onOk },
      onClick: (e, entry) => {
        const btn = e.target.closest('[data-gp-cmd]');
        if (!btn) return;
        const cmd = btn.dataset.gpCmd;
        if (cmd === 'cancel') { gpPopLayer(entry); return; }
        if (cmd === 'ok') {
          const fn = entry.meta.onOk;
          gpPopLayer(entry);
          if (fn) fn();
        }
      }
    });
  }

  function gpOpenSelectPicker(sel) {
    const opts = Array.from(sel.options || []).map((o, i) => ({ label: o.textContent, idx: i, active: i === sel.selectedIndex }));
    if (!opts.length || sel.disabled) return;
    const label = sel.getAttribute('aria-label') || (sel.labels && sel.labels[0] ? sel.labels[0].textContent : '') || t('选择选项', 'Choose an option');
    const html = `<div class="gp-card" role="dialog" aria-modal="true"><div class="gp-card-head">${icon('list')}<h3>${esc(label)}</h3><button type="button" class="btn ghost sm" data-gp-idx="__close">✕</button></div><p class="gp-card-sub">${esc(t('上下选择后按 A 确认，按 B 取消不修改', 'Move up/down and press A to apply, B to cancel'))}</p><div class="gp-scroll">${opts.map(o => `<button type="button" class="gp-opt ${o.active ? 'active' : ''}" data-gp-idx="${o.idx}" ${o.active ? 'data-gp-default="1"' : ''}><span class="gp-mi-body"><b>${esc(o.label)}</b></span>${o.active ? '<span class="gp-opt-check">✓</span>' : ''}</button>`).join('')}</div></div>`;
    gpPushLayer('pick', html, {
      onClick: (e, entry) => {
        const btn = e.target.closest('[data-gp-idx]');
        if (!btn) return;
        if (btn.dataset.gpIdx === '__close') { gpPopLayer(entry); return; }
        const idx = Number(btn.dataset.gpIdx);
        sel.selectedIndex = idx;
        gpPopLayer(entry);
        sel.dispatchEvent(new Event('change', { bubbles: true }));
        gpAfterRender();
      }
    });
  }

  // ------------------------------------------------------------- on-screen keyboard (OSK)
  function oskRows(layout) {
    const digits = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'];
    if (layout === 'sym') return [
      digits,
      '!@#$%^&*()'.split(''),
      ['-', '_', '=', '+', '[', ']', '{', '}', ':', ';'],
      ["'", '"', ',', '.', '/', '?', '\\', '|', '~', '`']
    ];
    const upper = layout === 'upper';
    return [
      digits,
      (upper ? 'QWERTYUIOP' : 'qwertyuiop').split(''),
      (upper ? 'ASDFGHJKL' : 'asdfghjkl').split('').concat(['-']),
      (upper ? 'ZXCVBNM' : 'zxcvbnm').split('').concat(['.', '_', '\\'])
    ];
  }

  function oskGridHtml(entry) {
    const layout = entry.meta.layout || 'lower';
    const rows = oskRows(layout);
    let html = '';
    rows.forEach((row, r) => {
      row.forEach((ch, c) => {
        html += `<button type="button" class="osk-key" data-osk-key="${esc(ch)}" data-osk-pos="${r}-${c}">${esc(ch)}</button>`;
      });
    });
    return html;
  }

  function oskLabelInput(input) {
    if (!input) return t('输入内容', 'Text input');
    if (input.getAttribute('aria-label')) return input.getAttribute('aria-label');
    if (input.closest('label')) return input.closest('label').textContent.trim().slice(0, 40);
    return input.placeholder || t('输入内容', 'Text input');
  }

  function openOsk(opts) {
    opts = opts || {};
    const input = opts.input || null;
    const isSearch = !!opts.search;
    const initVal = opts.value != null ? String(opts.value) : (input ? input.value : '');
    const title = opts.title || (isSearch ? t('搜索游戏', 'Search Games') : oskLabelInput(input));
    const html = `<div class="gp-card gp-wide" role="dialog" aria-modal="true">
      <div class="gp-card-head">${icon('keyboard')}<h3>${esc(title)}</h3></div>
      <div class="osk-body">
        <div class="osk-preview"><span class="osk-preview-label">${isSearch ? t('搜索词', 'Query') : t('内容', 'Value')}</span><span class="osk-preview-text" id="osk-preview-text"></span><span class="osk-preview-cursor"></span></div>
        ${isSearch ? `<div class="osk-res-label"><span>${t('实时匹配结果（拼音 / 拼音首字母 / 英文均可）', 'Live matches (pinyin / initials / English)')}</span><span id="osk-res-hint"></span></div><div class="osk-results" id="osk-results"></div>` : ''}
        <div class="osk-grid" id="osk-grid">${oskRows('lower').map((row, r) => row.map((ch, c) => `<button type="button" class="osk-key" data-osk-key="${esc(ch)}" data-osk-pos="${r}-${c}">${esc(ch)}</button>`).join('')).join('')}</div>
        <div class="osk-special">
          <button type="button" class="osk-key" data-osk-act="space">空格 Space</button>
          <button type="button" class="osk-key" data-osk-act="back">退格 ⌫</button>
          <button type="button" class="osk-key" data-osk-act="case">大小写 ⇧</button>
          <button type="button" class="osk-key" data-osk-act="sym">123 / 符号</button>
          <button type="button" class="osk-key" data-osk-act="cancel">取消 Cancel</button>
          <button type="button" class="osk-key done" data-osk-act="done">完成 Done</button>
        </div>
        <div class="osk-foot">${t('手柄：A 输入 · B 退格 · Y 空格（结果上直接启动） · X 大小写 · LB/RB 符号层 · LT 跳到结果 · Start 完成 · Select 取消（直接接实体键盘打字也可以）', 'Gamepad: A Type · B Backspace · Y Space · X Case · LB/RB Symbols · LT Results · Start Done · Select Cancel (physical keyboard also works)')}</div>
      </div>
    </div>`;
    const entry = gpPushLayer('osk', html, {
      meta: { value: initVal, layout: 'lower', mode: opts.search ? 'search' : 'text', input, results: [], searchToken: 0, searchTimer: null },
      onClick: (e, en) => handleOskClick(e, en)
    });
    refreshOskPreview(entry);
    state.gp.focusKey = '';
    gpSetFocus(gpDefaultFocus(gpScope()));
    return entry;
  }

  function openOskForInput(input) {
    if (!input || input.disabled) return;
    openOsk({ input, value: input.value || '', search: false, title: oskLabelInput(input) });
  }

  function refreshOskPreview(entry) {
    if (!entry || !entry.el.isConnected) return;
    const pv = entry.el.querySelector('#osk-preview-text');
    if (pv) pv.textContent = entry.meta.value || '';
    if (entry.meta.mode === 'search') {
      clearTimeout(entry.meta.searchTimer);
      const q = entry.meta.value.trim();
      const box = entry.el.querySelector('#osk-results');
      const hint = entry.el.querySelector('#osk-res-hint');
      if (!q) {
        entry.meta.results = [];
        if (box) box.innerHTML = '';
        if (hint) hint.textContent = t('输入字母或拼音开始搜索', 'Type letters or pinyin to search');
        return;
      }
      if (hint) hint.textContent = t('搜索中…', 'Searching…');
      entry.meta.searchTimer = setTimeout(() => fetchOskResults(entry, q), 160);
    }
  }

  async function fetchOskResults(entry, q) {
    if (state.gpOsk !== entry || !entry.el.isConnected) return;
    const token = ++entry.meta.searchToken;
    try {
      const data = await api('/api/games?' + qs({ q, page_size: 6, sort: 'plays' }));
      if (token !== entry.meta.searchToken || state.gpOsk !== entry || !entry.el.isConnected) return;
      entry.meta.results = data.items || [];
      const box = entry.el.querySelector('#osk-results');
      const hint = entry.el.querySelector('#osk-res-hint');
      if (hint) hint.textContent = tf('找到 {n} 款游戏', '{n} games found', { n: fmtNum(data.total || 0) });
      if (box) box.innerHTML = entry.meta.results.map(g => `<button type="button" class="osk-res" data-osk-gid="${g.id}"><b>${esc(g.title)}</b><span>${esc(g.platform_short || '')} · A 详情 / Y 启动</span></button>`).join('');
      gpSyncFocus();
    } catch (e) { /* ignore */ }
  }

  function oskInsert(entry, ch) {
    entry.meta.value = String(entry.meta.value || '') + ch;
    refreshOskPreview(entry);
  }

  function oskBackspace(entry) {
    const v = String(entry.meta.value || '');
    entry.meta.value = v.slice(0, -1);
    refreshOskPreview(entry);
  }

  function oskSetLayout(entry, layout) {
    entry.meta.layout = layout;
    const grid = entry.el.querySelector('#osk-grid');
    if (!grid) return;
    grid.innerHTML = oskGridHtml(entry);
    const cur = state.gp.focusEl;
    const pos = cur && cur.dataset && cur.dataset.oskPos ? cur.dataset.oskPos : '2-3';
    const next = grid.querySelector(`[data-osk-pos="${pos}"]`) || grid.querySelector('.osk-key');
    if (next) gpSetFocus(next);
  }

  function oskSubmitSearch(entry) {
    const q = String(entry.meta.value || '').trim();
    const input = entry.meta.input;
    closeAllGpLayers();
    if ($('#modal-root').children.length && !state.wizard) closeModal();
    const gs = $('#global-search');
    if (gs) gs.value = q;
    hideSearchDrop();
    if (state.view === 'library') {
      state.library.q = q;
      updateLibraryHash();
      state.gp.pendingDefault = true;
      loadGames(true).then(() => { gpAfterRender(); });
    } else {
      state.gp.pendingDefault = true;
      navigate('#/library' + (q ? '?q=' + encodeURIComponent(q) : ''));
    }
  }

  function oskDone(entry) {
    if (!entry) return;
    if (entry.meta.mode === 'search') { oskSubmitSearch(entry); return; }
    const input = entry.meta.input;
    const val = entry.meta.value;
    const prevKey = entry.prevKey;
    gpPopLayer(entry);
    if (input && input.isConnected) {
      input.value = val;
      input.dispatchEvent(new Event('input', { bubbles: true }));
      if (state.gp.active) gpSetFocus(input);
    } else if (prevKey) {
      const el = document.querySelector(prevKey);
      if (el) gpSetFocus(el);
    }
    hideSearchDrop();
  }

  function handleOskClick(e, entry) {
    const keyBtn = e.target.closest('[data-osk-key]');
    if (keyBtn) { oskInsert(entry, keyBtn.dataset.oskKey); return; }
    const actBtn = e.target.closest('[data-osk-act]');
    if (actBtn) {
      const act = actBtn.dataset.oskAct;
      if (act === 'space') oskInsert(entry, ' ');
      else if (act === 'back') oskBackspace(entry);
      else if (act === 'case') oskSetLayout(entry, entry.meta.layout === 'lower' ? 'upper' : 'lower');
      else if (act === 'sym') oskSetLayout(entry, entry.meta.layout === 'sym' ? 'lower' : 'sym');
      else if (act === 'cancel') gpPopLayer(entry);
      else if (act === 'done') oskDone(entry);
      return;
    }
    const resBtn = e.target.closest('[data-osk-gid]');
    if (resBtn) {
      const gid = Number(resBtn.dataset.oskGid);
      closeAllGpLayers();
      openDetail(gid);
    }
  }

  function handleOskPhysicalKey(e) {
    const top = gpTopEntry();
    if (!top || top.kind !== 'osk') return false;
    if (e.ctrlKey || e.metaKey || e.altKey) return false;
    if (e.key === 'Backspace') { e.preventDefault(); oskBackspace(top); return true; }
    if (e.key === 'Enter') { e.preventDefault(); oskDone(top); return true; }
    if (e.key === 'Escape') { e.preventDefault(); gpPopLayer(top); return true; }
    if (e.key && e.key.length === 1) { e.preventDefault(); oskInsert(top, e.key); return true; }
    return false;
  }

  // ------------------------------------------------------------- context / global actions
  function gpConfirm() {
    const el = state.gp.focusEl;
    if (!el || !document.contains(el)) return;
    const scope = gpScope();
    if (!gpCandidates(scope.root).includes(el)) return;
    if (el.tagName === 'SELECT') { gpOpenSelectPicker(el); return; }
    if (isGpTextInput(el)) { openOskForInput(el); return; }
    el.click();
  }

  function gpBack() {
    if (state.gp.helpVisible) { gpToggleHelp(false); return; }
    if (state.gpStack.length) { gpPopTopLayer(); return; }
    const so = $('#scan-overlay');
    if (so && !so.classList.contains('hidden') && state.scan && state.scan.error) { hideScanOverlay(); return; }
    if (state.overlayVisible) { minimizeLaunchOverlay(); return; }
    if ($('#modal-root').children.length) {
      if (state.dialogConfirm) { cancelConfirmDialog(); return; }
      if (state.wizard) {
        const w = state.wizard;
        if (w.step > 1) { w.step -= 1; renderWizard(); return; }
        gpPushConfirm({
          title: t('跳过首次设置向导？', 'Skip setup wizard?'),
          message: t('跳过后将进入主界面（游戏库为空且不会自动扫描），之后可在「设置」中随时重新运行向导。', 'You can re-run the setup wizard anytime from Settings.'),
          okLabel: t('跳过向导', 'Skip Wizard'),
          onOk: () => { wizardSkip(); }
        });
        return;
      }
      closeModal();
      return;
    }
    const ae = document.activeElement;
    if (ae && isGpTextInput(ae)) { ae.blur(); hideSearchDrop(); return; }
    if (state.view !== 'home') { state.gp.pendingDefault = true; navigate('#/home'); }
  }

  function gpContextGameId() {
    const scope = gpScope();
    if (scope.key.startsWith('modal') && state.modalDetail) return Number(state.modalDetail.id);
    const el = state.gp.focusEl;
    if (!el) return null;
    const card = el.closest('.game-card, .game-row, .continue-card, .related-card');
    if (card && card.dataset.id) return Number(card.dataset.id);
    if (el.closest('#hero') && state.home && state.home.hero && state.home.hero[state.heroIndex]) return Number(state.home.hero[state.heroIndex].id);
    return null;
  }

  function gpContextMenu() {
    if (state.gp.helpVisible || state.gpStack.length || state.view === undefined) return;
    if (state.overlayVisible && gpScope().key === 'launch') return;
    const gid = gpContextGameId();
    if (!gid) { toast(t('请先选中一款游戏卡片，再按 X 打开快捷菜单', 'Focus a game card first to open quick actions'), 'info', 2200); return; }
    const dInModal = (state.modalDetail && Number(state.modalDetail.id) === gid) ? state.modalDetail : null;
    const item = dInModal || locateItem(gid) || { id: gid, title: '' };
    const isHiddenView = state.library.hidden && isLibraryView();
    const isExtSource = item.source === 'win' || item.source === 'stream' || !!item.external;
    const canOpenFolder = !(item.platform === 'stream' && String(item.launch_exe || '').includes('://'));
    const items = [
      { cmd: 'play', icon: 'play', label: t('开始游戏', 'Start Game'), default: true },
      { cmd: 'fav', icon: item.favorite ? 'heartFill' : 'heart', label: item.favorite ? t('取消收藏', 'Remove from Favorites') : t('加入收藏', 'Add to Favorites') }
    ];
    if (!dInModal) items.push({ cmd: 'detail', icon: 'info', label: t('查看游戏详情', 'View Game Details') });
    items.push(
      { cmd: 'core', icon: 'cpu', label: t('选择模拟核心 / 核心启动', 'Choose Core / Launch Options') },
      { cmd: 'refetch', icon: 'refresh', label: t('重新抓取封面', 'Refetch Cover') },
      { cmd: 'local-cover', icon: 'image', label: t('自定义封面（本地图片）…', 'Set Local Cover Image…') },
      { cmd: 'rename', icon: 'edit', label: t('重命名游戏', 'Rename Game') },
      { cmd: 'edit-meta', icon: 'edit', label: t('编辑游戏资料', 'Edit Game Info') }
    );
    if (!item.external) items.push({ cmd: 'backup-saves', icon: 'save', label: t('备份此游戏存档', 'Back Up Saves for This Game') });
    if (canOpenFolder) items.push({ cmd: 'open-folder', icon: 'folder', label: t('打开所在文件夹', 'Open Folder Location') });
    items.push({ cmd: 'toggle-hide', icon: 'grid', label: isHiddenView ? t('恢复显示这款游戏', 'Unhide This Game') : t('隐藏这款游戏', 'Hide This Game') });
    if (isExtSource) items.push({ cmd: 'remove-ext', icon: 'trash', label: t('移出游戏库（不删原文件）', 'Remove from Library (keep files)') });

    gpPushMenu({
      title: item.title || t('游戏快捷操作', 'Game Actions'),
      sub: t('上下移动选择操作，A 执行，B 返回', 'Choose an action with A, press B to go back'),
      icon: 'gamepad',
      items,
      onPick: async cmd => {
        try {
          if (cmd === 'play') launchGame(gid, dInModal && $('#detail-core') ? $('#detail-core').value : null, item);
          else if (cmd === 'fav') toggleFavorite(gid);
          else if (cmd === 'detail') openDetail(gid);
          else if (cmd === 'core') {
            await openDetail(gid);
            const sel = $('#detail-core');
            if (sel) gpSetFocus(sel);
          } else if (cmd === 'refetch') runBulkAction('refetch_cover', [gid]);
          else if (cmd === 'local-cover') setLocalCover(gid);
          else if (cmd === 'rename') {
            await openDetail(gid);
            startRename();
            const inp = $('#detail-rename-input');
            if (inp && state.gp.active) openOskForInput(inp);
          } else if (cmd === 'edit-meta') {
            await openDetail(gid);
            if (state.modalDetail) { state.metaEditing = true; renderDetail(state.modalDetail); }
          } else if (cmd === 'backup-saves') {
            const res = await post('/api/game/saves/backup', { id: gid });
            if (res && res.ok) toast(t('游戏存档已备份', 'Game saves backed up'), 'success', 2200);
            else toast((res && res.error) || t('备份失败', 'Backup failed'), 'error');
          } else if (cmd === 'open-folder') {
            const res = await post('/api/open', { which: 'game', id: gid });
            if (res && !res.ok) toast(res.error || t('无法打开文件夹', 'Cannot open folder'), 'error');
          } else if (cmd === 'toggle-hide') runBulkAction(isHiddenView ? 'unhide' : 'hide', [gid]);
          else if (cmd === 'remove-ext') {
            gpPushConfirm({
              title: t('移出游戏库？', 'Remove from library?'),
              message: t('仅从启动器列表移出，不会删除硬盘上的游戏文件。', 'Only removes from RetroX Win list; files on disk are untouched.'),
              okLabel: t('移出', 'Remove'), danger: true,
              onOk: () => removeExternalGame(gid)
            });
          }
        } catch (e) { toast(t('操作失败：', 'Operation failed: ') + e.message, 'error'); }
      }
    });
  }

  function gpGlobalMenu() {
    if (state.gp.helpVisible) { gpToggleHelp(false); return; }
    if (state.gpStack.length) return;
    const items = [];
    if (state.session) {
      items.push({ cmd: 'switch-game', icon: 'monitor', label: t('切回正在运行的游戏', 'Switch to Running Game'), hint: state.session.title || '' });
      if (state.overlayVisible) items.push({ cmd: 'minimize-game', icon: 'chevronDown', label: t('最小化游戏面板（后台继续）', 'Minimize Game Panel') });
    }
    items.push(
      { cmd: 'search', icon: 'search', label: t('搜索游戏（屏幕键盘）', 'Search Games (On-screen Keyboard)') },
      { cmd: 'random', icon: 'dice', label: t('随机玩一款', 'Play Random Game') },
      { cmd: 'scan', icon: 'refresh', label: t('重新扫描游戏库', 'Rescan Library') },
      { cmd: 'help', icon: 'gamepad', label: t('手柄按键说明', 'Gamepad Button Help') },
      { cmd: 'settings', icon: 'settings', label: t('前往设置', 'Open Settings') },
      { cmd: 'home', icon: 'home', label: t('返回首页', 'Go Home') }
    );
    gpPushMenu({
      title: t('快捷菜单', 'Quick Menu'), sub: t('常用全局功能一站直达', 'Quick access to global actions'), icon: 'gamepad', items,
      onPick: cmd => {
        if (cmd === 'switch-game') { if (state.session) showLaunchOverlay(state.session); focusGame(); }
        else if (cmd === 'minimize-game') minimizeLaunchOverlay();
        else if (cmd === 'search') gpQuickSearch();
        else if (cmd === 'random') { const b = $('#btn-random'); if (b) b.click(); }
        else if (cmd === 'scan') { if (state.overlayVisible) minimizeLaunchOverlay(); startManualScan(); }
        else if (cmd === 'help') gpToggleHelp(true);
        else if (cmd === 'settings') { state.gp.pendingDefault = true; navigate('#/settings'); }
        else if (cmd === 'home') { state.gp.pendingDefault = true; navigate('#/home'); }
      }
    });
  }

  function gpQuickSearch() {
    if (state.gp.helpVisible) return;
    if (state.overlayVisible) minimizeLaunchOverlay();
    if (gpTopEntry()) return;
    openOsk({ input: $('#global-search'), value: (isLibraryView() ? state.library.q : '') || '', search: true, title: t('搜索游戏', 'Search Games') });
  }

  function gpToggleFav() {
    const gid = gpContextGameId();
    if (gid) toggleFavorite(gid);
  }

  function gpQuickLaunch() {
    const scope = gpScope();
    if (scope.key === 'launch') { const b = $('#launch-focus'); if (b) b.click(); return; }
    if (scope.key.startsWith('gpl:')) return;
    if (scope.key.startsWith('modal')) {
      if (state.modalDetail) {
        const play = $('#detail-play') || $('#detail-go-cores');
        if (play) play.click();
      }
      return;
    }
    const el = state.gp.focusEl;
    if (el && el.closest && el.closest('#session-mini')) { focusGame(); return; }
    const card = el && el.closest && el.closest('.game-card, .game-row, .continue-card');
    if (card && card.dataset.id) {
      const item = locateItem(card.dataset.id) || {};
      launchGame(card.dataset.id, null, item);
      return;
    }
    if (el && el.closest && el.closest('#hero')) {
      const b = $('#hero .hero-actions [data-action="play"]');
      if (b) b.click();
    }
  }

  function gpCycleSection(delta) {
    if (state.gp.helpVisible || state.gpStack.length || state.overlayVisible) return;
    if ($('#modal-root').children.length) {
      const tabs = gpCandidates($('#modal-root')).filter(el => el.dataset && el.dataset.addTab);
      if (tabs.length > 1) {
        const idx = tabs.findIndex(b => b.classList.contains('active'));
        const next = tabs[(Math.max(0, idx) + delta + tabs.length) % tabs.length];
        next.click();
      }
      return;
    }
    const i = Math.max(0, GP_VIEWS.indexOf(state.view));
    const next = GP_VIEWS[(i + delta + GP_VIEWS.length) % GP_VIEWS.length];
    state.gp.pendingDefault = true;
    navigate('#/' + next);
  }

  function gpTriggerLtRt(delta) {
    const top = gpTopEntry();
    if (top) {
      const root = top.el;
      if (top.kind === 'osk') {
        if (delta < 0) {
          const firstRes = root.querySelector('.osk-res');
          if (firstRes) gpSetFocus(firstRes);
        } else {
          const def = root.querySelector('[data-osk-pos="2-3"]');
          if (def) gpSetFocus(def);
        }
        return;
      }
      const items = gpCandidates(root).filter(el => el.classList.contains('gp-menu-item') || el.classList.contains('gp-opt'));
      if (items.length) gpSetFocus(delta < 0 ? items[0] : items[items.length - 1]);
      return;
    }
    if (state.gp.helpVisible || $('#modal-root').children.length || state.overlayVisible) {
      const sc = gpScrollElement();
      if (sc && sc.scrollBy) sc.scrollBy({ top: delta * Math.round(window.innerHeight * 0.6), behavior: 'smooth' });
      return;
    }
    if (isLibraryView() && state.platforms.length) {
      const ids = [''].concat(state.platforms.map(p => p.id));
      const curIdx = Math.max(0, ids.indexOf(state.library.platform));
      const nextId = ids[(curIdx + delta + ids.length) % ids.length];
      state.library.platform = nextId;
      state.library.collection = '';
      updateLibraryHash();
      loadGames(true);
      if (nextId) {
        const p = state.platformMap[nextId];
        toast(t('平台筛选：', 'Platform: ') + (p ? p.name : nextId), 'info', 1400);
      } else {
        toast(t('平台筛选：全部平台', 'Platform: All Platforms'), 'info', 1200);
      }
      return;
    }
    window.scrollBy({ top: delta * Math.round(window.innerHeight * 0.72), behavior: 'smooth' });
  }

  function gpToggleSidebarFocus() {
    if (state.gp.helpVisible || state.gpStack.length || state.overlayVisible || $('#modal-root').children.length) return;
    const cur = state.gp.focusEl;
    if (cur && cur.classList && cur.classList.contains('nav-item')) {
      const def = gpDefaultFocus({ key: 'view:' + state.view, root: document });
      if (def && !(def.classList && def.classList.contains('nav-item'))) gpSetFocus(def);
      return;
    }
    const active = document.querySelector('.nav-item.active') || document.querySelector('.nav-item');
    if (active) gpSetFocus(active);
  }

  function gpScrollTop() {
    if (state.gp.helpVisible || state.gpStack.length) return;
    if ($('#modal-root').children.length) {
      const sc = gpScrollElement();
      if (sc && sc.scrollTo) sc.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
    state.gp.pendingDefault = true;
    gpAfterRender();
  }

  function gpToggleHelp(show) {
    const el = $('#gp-help');
    if (!el) return;
    const next = show === undefined ? !state.gp.helpVisible : !!show;
    state.gp.helpVisible = next;
    el.classList.toggle('hidden', !next);
    if (!next && state.gp.active) gpAfterRender();
    else if (next && state.gp.active) gpAfterRender();
  }

  function gpFirstPad() {
    try {
      const pads = navigator.getGamepads ? navigator.getGamepads() : [];
      for (const p of pads) { if (p && p.connected) return p; }
    } catch (e) { /* ignore */ }
    return null;
  }

  function gpUpdateStatus() {
    const el = $('#gp-status');
    if (!el) return;
    const pad = gpFirstPad();
    if (pad) {
      state.gp.connected = true;
      state.gp.padId = pad.id || '';
      const raw = (pad.id || t('手柄', 'Gamepad')).split(' (')[0];
      const nm = $('#gp-name');
      if (nm) nm.textContent = raw.length > 16 ? raw.slice(0, 16) + '…' : raw;
      el.classList.remove('hidden');
    } else {
      state.gp.connected = false;
      el.classList.add('hidden');
    }
  }

  function gpSyncFocus() {
    if (state.gp.pendingDefault) return;
    const scope = gpScope();
    const cands = gpCandidates(scope.root);
    const cur = state.gp.focusEl;
    if (scope.key !== state.gp.scopeKey) {
      state.gp.scopeKey = scope.key;
      if (!cur || !document.contains(cur) || !cands.includes(cur)) {
        const def = gpDefaultFocus(scope);
        if (def) gpSetFocus(def);
      }
      return;
    }
    if (!cur || !document.contains(cur) || !cands.includes(cur)) {
      const again = gpRecoverFocus(scope, cands);
      if (again) { gpSetFocus(again); return; }
      const def = gpDefaultFocus(scope);
      if (def) gpSetFocus(def);
    }
  }

  function gpPoll() {
    const pad = gpFirstPad();
    if (!pad) {
      if (state.gp.connected) gpUpdateStatus();
      state.gp.repeatDir = '';
      return;
    }
    if (!state.gp.connected) gpUpdateStatus();
    if (!document.hasFocus()) {
      state.gp.prevButtons = [];
      state.gp.repeatDir = '';
      return;
    }
    const btn = i => { const b = pad.buttons && pad.buttons[i]; return !!(b && (b.pressed || b.value > 0.5)); };
    const ax = pad.axes || [];
    const up = btn(12) || (ax[1] !== undefined && ax[1] < -0.55);
    const down = btn(13) || (ax[1] !== undefined && ax[1] > 0.55);
    const left = btn(14) || (ax[0] !== undefined && ax[0] < -0.55);
    const right = btn(15) || (ax[0] !== undefined && ax[0] > 0.55);
    const pressed = [];
    for (let i = 0; i < 16; i++) pressed[i] = btn(i);
    const dir = up ? 'up' : down ? 'down' : left ? 'left' : right ? 'right' : '';
    const anyInput = pressed.some(Boolean) || !!dir || Math.abs(ax[3] || 0) > 0.25;
    const gp = state.gp;
    if (!gp.active) {
      if (!anyInput) return;
      gp.active = true;
      gp.prevButtons = pressed;
      gp.repeatDir = dir;
      gp.nextRepeatAt = Date.now() + 380;
      gpAfterRender();
      return;
    }
    const edge = i => pressed[i] && !gp.prevButtons[i];
    const prevRepeatDir = gp.repeatDir;
    if (gp.helpVisible) {
      if (edge(0) || edge(1) || edge(8) || edge(9)) gpToggleHelp(false);
      gp.prevButtons = pressed;
      gp.repeatDir = '';
      return;
    }
    if (gp.pendingDefault) {
      const scope = gpScope();
      if (scope.key === 'view:' + state.view) {
        const viewEl = $('#view-' + state.view);
        let ready = false;
        if (viewEl) {
          if (['library', 'recent', 'favorites'].includes(state.view)) ready = !state.library.loading;
          else ready = gpCandidates(document).some(el => el.closest('.view.active'));
        }
        if (ready) {
          const def = gpDefaultFocus(scope);
          if (def) gpSetFocus(def);
          gp.pendingDefault = false;
        }
      } else {
        gp.pendingDefault = false;
      }
    }
    const top = gpTopEntry();
    const now = Date.now();
    if (dir) {
      if (dir !== prevRepeatDir) {
        gp.repeatDir = dir;
        gpMove(dir);
        gp.nextRepeatAt = now + 380;
      } else if (now >= gp.nextRepeatAt) {
        gpMove(dir);
        gp.nextRepeatAt = now + 120;
      }
    } else {
      gp.repeatDir = '';
    }

    if (top) {
      if (top.kind === 'osk') {
        if (edge(0)) gpConfirm();
        else if (edge(1)) oskBackspace(top);
        else if (edge(2)) oskSetLayout(top, top.meta.layout === 'lower' ? 'upper' : 'lower');
        else if (edge(3)) {
          const fe = state.gp.focusEl;
          if (fe && fe.dataset && fe.dataset.oskGid) {
            const gid = Number(fe.dataset.oskGid);
            closeAllGpLayers();
            launchGame(gid, null, locateItem(gid) || {});
          } else oskInsert(top, ' ');
        } else if (edge(4) || edge(5)) oskSetLayout(top, top.meta.layout === 'sym' ? 'lower' : 'sym');
        else if (edge(6) || edge(7)) gpTriggerLtRt(edge(6) ? -1 : 1);
        else if (edge(8)) gpPopLayer(top);
        else if (edge(9)) oskDone(top);
      } else {
        if (edge(0)) gpConfirm();
        else if (edge(1)) gpPopTopLayer();
        else if (edge(6) || edge(7)) gpTriggerLtRt(edge(6) ? -1 : 1);
      }
      gp.prevButtons = pressed;
      return;
    }

    // 右摇杆平滑滚动（不移动焦点）
    const ry = Number(ax[3] || 0);
    if (Math.abs(ry) > 0.22) {
      const sc = gpScrollElement();
      if (sc === document.documentElement || sc === document.scrollingElement) window.scrollBy(0, ry * 18);
      else if (sc && sc.scrollBy) sc.scrollBy(0, ry * 18);
    }

    gpSyncFocus();
    if (edge(0)) gpConfirm();
    else if (edge(1)) gpBack();
    else if (edge(2)) gpContextMenu();
    else if (edge(3)) gpQuickLaunch();
    else if (edge(4)) gpCycleSection(-1);
    else if (edge(5)) gpCycleSection(1);
    else if (edge(6) || edge(7)) gpTriggerLtRt(edge(6) ? -1 : 1);
    else if (edge(8)) gpQuickSearch();
    else if (edge(9)) gpGlobalMenu();
    else if (edge(10)) gpToggleSidebarFocus();
    else if (edge(11)) gpScrollTop();
    gp.prevButtons = pressed;
  }

  // ------------------------------------------------------------------ boot
  async function boot() {
    bindEvents();
    applyStaticI18n();
    applyTheme('violet');
    await loadHome(true);
    await handleRoute();
    setInterval(pollSession, 900);
    setInterval(updateLaunchTimer, 1000);
    setInterval(gpPoll, 50);
    gpUpdateStatus();
    // Pick up an already running session (e.g., page reloaded while game is running).
    pollSession();
    // 后台检查更新（仅在配置了更新清单且开启自动检查时）
    const st = state.settings || {};
    if (st.update_check !== false && st.update_feed) setTimeout(() => { checkUpdate(false, true); }, 1800);
    // 首次启动向导：未完成向导且游戏库为空时显示
    if (!state.settings.wizard_done && !(state.stats && state.stats.total)) {
      showWizard(1);
    }
    // 跟随系统明暗模式时监听系统主题变化
    try {
      const mq = window.matchMedia('(prefers-color-scheme: light)');
      if (mq && mq.addEventListener) mq.addEventListener('change', () => { if ((state.settings || {}).appearance === 'auto') applyAppearance(); });
    } catch (e) { /* ignore */ }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
