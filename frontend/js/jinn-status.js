/**
 * ChingTech OS - Jinn 工作狀態
 * 顯示 jinn-agent 每分鐘寫出的狀態快照（GET /api/jinn-status），唯讀。
 *
 * 安全：所有從快照來的字串一律用 textContent 放進 DOM，不拿資料拼 innerHTML。
 * innerHTML 只用在固定的圖示 SVG（getIcon）。
 */

const JinnStatusApp = (function() {
  'use strict';

  const APP_ID = 'jinn-status';
  const REFRESH_MS = 30 * 1000;
  const TZ = 'Asia/Taipei';

  let windowId = null;
  let timerId = null;
  let loading = false;
  let lastPayload = null;

  // ── 小工具 ─────────────────────────────────────────────────

  function getAuthHeaders() {
    const token = (typeof LoginModule !== 'undefined' && LoginModule?.getToken?.())
      || localStorage.getItem('chingtech_token');
    return token ? { 'Authorization': `Bearer ${token}` } : {};
  }

  function iconSpan(name) {
    const span = document.createElement('span');
    span.className = 'icon';
    if (typeof window.getIcon === 'function') {
      span.innerHTML = window.getIcon(name); // 固定圖示，不含資料
    }
    return span;
  }

  /** 建立元素，text 一律走 textContent */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null && text !== '') node.textContent = String(text);
    return node;
  }

  function str(v) {
    return (v === undefined || v === null) ? '' : String(v);
  }

  function arr(v) {
    return Array.isArray(v) ? v : [];
  }

  const dateFmt = new Intl.DateTimeFormat('zh-TW', {
    timeZone: TZ, month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false,
  });

  /** 毫秒數字或 ISO 字串 → 台北時間「MM/DD HH:mm」 */
  function fmtTime(v) {
    if (v === undefined || v === null || v === '') return '';
    const d = typeof v === 'number' ? new Date(v) : new Date(String(v));
    if (Number.isNaN(d.getTime())) return str(v);
    return dateFmt.format(d);
  }

  /** 只放行 http(s) 連結 */
  function safeUrl(v) {
    if (typeof v !== 'string') return null;
    try {
      const u = new URL(v);
      return (u.protocol === 'https:' || u.protocol === 'http:') ? u.href : null;
    } catch {
      return null;
    }
  }

  function linkTo(url, text) {
    const href = safeUrl(url);
    if (!href) return null;
    const a = el('a', 'jn-link', text);
    a.href = href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  /** 一列小標籤（略過空值） */
  function meta(parts) {
    const row = el('div', 'jn-meta');
    parts.forEach(p => {
      if (!p) return;
      if (p instanceof Node) {
        row.appendChild(p);
      } else if (str(p)) {
        row.appendChild(el('span', 'jn-meta-item', p));
      }
    });
    return row;
  }

  function badge(text, tone) {
    if (!str(text)) return null;
    return el('span', `jn-badge${tone ? ` jn-badge-${tone}` : ''}`, text);
  }

  function empty(text) {
    return el('div', 'jn-empty', text);
  }

  function section(key, title, opts = {}) {
    const sec = el('section', `jn-section jn-section-${key}${opts.prominent ? ' jn-prominent' : ''}`);
    const head = el('h3', 'jn-section-title');
    head.appendChild(iconSpan(opts.icon || 'information'));
    head.appendChild(el('span', null, title));
    if (opts.count !== undefined) head.appendChild(el('span', 'jn-count', opts.count));
    sec.appendChild(head);
    const body = el('div', 'jn-section-body');
    sec.appendChild(body);
    return { sec, body };
  }

  // ── 各區塊 ─────────────────────────────────────────────────

  const KIND_LABEL = { ticket: '工單', erp: '開發票', service: '服務', timer: '計時器' };

  function renderAttention(data) {
    const items = arr(data.attention);
    const { sec, body } = section('attention', '等你處理', {
      icon: 'alert-circle', prominent: items.length > 0, count: items.length,
    });
    if (!items.length) {
      body.appendChild(empty('目前沒有要你處理的事'));
      return sec;
    }
    items.forEach(it => {
      const card = el('div', 'jn-card jn-attention-item');
      const title = el('div', 'jn-card-title');
      const b = badge(KIND_LABEL[it.kind] || it.kind, 'warning');
      if (b) title.appendChild(b);
      title.appendChild(el('span', null, it.title || it.ref || '（沒有標題）'));
      card.appendChild(title);
      if (str(it.why)) card.appendChild(el('div', 'jn-why', it.why));
      card.appendChild(meta([str(it.ref) && `#${it.ref}`, it.since && `從 ${fmtTime(it.since)}`]));
      body.appendChild(card);
    });
    return sec;
  }

  function renderNow(data) {
    const now = data.now || {};
    const { sec, body } = section('now', '現在在做什麼', { icon: 'robot-outline' });

    // 進行中工作
    const working = arr(now.working);
    body.appendChild(el('h4', 'jn-sub', '進行中'));
    if (!working.length) {
      body.appendChild(empty('沒有進行中的工作'));
    } else {
      working.forEach(w => {
        const card = el('div', 'jn-card');
        const title = el('div', 'jn-card-title');
        const b = badge(w.what, 'info');
        if (b) title.appendChild(b);
        title.appendChild(el('span', null, w.title || w.ticketId || ''));
        card.appendChild(title);
        card.appendChild(meta([w.repo, str(w.ticketId) && `#${w.ticketId}`, w.since && `從 ${fmtTime(w.since)}`]));
        body.appendChild(card);
      });
    }

    // 服務
    const services = arr(now.services);
    body.appendChild(el('h4', 'jn-sub', '服務'));
    if (!services.length) {
      body.appendChild(empty('沒有服務資料'));
    } else {
      const list = el('div', 'jn-rows');
      services.forEach(s => {
        const row = el('div', 'jn-row');
        row.appendChild(el('span', `jn-dot ${s.active ? 'jn-dot-ok' : 'jn-dot-bad'}`));
        row.appendChild(el('span', 'jn-row-main', s.label || s.name));
        row.appendChild(el('span', 'jn-row-side', s.active ? '執行中' : '沒在跑'));
        if (s.since) row.appendChild(el('span', 'jn-row-side', `從 ${fmtTime(s.since)}`));
        list.appendChild(row);
      });
      body.appendChild(list);
    }

    // 計時器
    const timers = arr(now.timers);
    body.appendChild(el('h4', 'jn-sub', '計時器'));
    if (!timers.length) {
      body.appendChild(empty('沒有計時器資料'));
    } else {
      const list = el('div', 'jn-rows');
      timers.forEach(t => {
        const row = el('div', 'jn-row');
        const tone = t.lastResult === 'failed' ? 'jn-dot-bad' : (t.lastResult === 'success' ? 'jn-dot-ok' : 'jn-dot-idle');
        row.appendChild(el('span', `jn-dot ${tone}`));
        row.appendChild(el('span', 'jn-row-main', t.label || t.name));
        let result;
        if (t.lastResult === 'failed') result = '上次失敗';
        else if (t.lastResult === 'success') result = '上次成功';
        else if (t.lastRun) result = '上次結果不明';
        else result = '還沒跑過';
        row.appendChild(el('span', 'jn-row-side', result));
        if (t.lastRun) row.appendChild(el('span', 'jn-row-side', `上次 ${fmtTime(t.lastRun)}`));
        if (t.nextRun) row.appendChild(el('span', 'jn-row-side', `下次 ${fmtTime(t.nextRun)}`));
        list.appendChild(row);
      });
      body.appendChild(list);
    }
    return sec;
  }

  function renderBacklogs(data) {
    const backlogs = arr(data.backlogs);
    const { sec, body } = section('backlogs', '待辦清單進度', { icon: 'clipboard-check-outline' });
    if (!backlogs.length) {
      body.appendChild(empty('沒有待辦清單'));
      return sec;
    }
    backlogs.forEach(bl => {
      const items = arr(bl.items);
      const done = items.filter(i => i && i.state === 'done').length;
      const card = el('div', 'jn-card');
      const title = el('div', 'jn-card-title');
      title.appendChild(el('span', null, bl.title || bl.key));
      title.appendChild(el('span', 'jn-count', `${done}/${items.length}`));
      card.appendChild(title);
      card.appendChild(meta([bl.repo]));
      const bar = el('div', 'jn-progress');
      const fill = el('div', 'jn-progress-fill');
      fill.style.width = items.length ? `${Math.round((done / items.length) * 100)}%` : '0%';
      bar.appendChild(fill);
      card.appendChild(bar);
      if (items.length) {
        const list = el('ul', 'jn-items');
        items.forEach(i => {
          const li = el('li', `jn-item jn-state-${str(i.state).replace(/[^a-z_-]/gi, '') || 'unknown'}`);
          li.appendChild(el('span', 'jn-item-state', i.stateLabel || i.state));
          li.appendChild(el('span', 'jn-item-title', i.title || i.key));
          if (str(i.ticketId)) {
            li.appendChild(el('span', 'jn-item-side', `#${i.ticketId}${i.ticketStatus ? ` ${i.ticketStatus}` : ''}`));
          }
          list.appendChild(li);
        });
        card.appendChild(list);
      }
      body.appendChild(card);
    });
    return sec;
  }

  function renderTickets(data) {
    const tickets = arr(data.tickets);
    const { sec, body } = section('tickets', 'Jinn 工單', { icon: 'history', count: tickets.length });
    if (!tickets.length) {
      body.appendChild(empty('沒有工單'));
      return sec;
    }
    tickets.forEach(t => {
      const card = el('div', `jn-card${t.waitingForYaze ? ' jn-waiting' : ''}`);
      const title = el('div', 'jn-card-title');
      const b = badge(t.status, t.waitingForYaze ? 'warning' : null);
      if (b) title.appendChild(b);
      title.appendChild(el('span', null, t.title || t.id));
      card.appendChild(title);
      card.appendChild(meta([
        str(t.id) && `#${t.id}`,
        t.repo,
        t.source,
        t.devTicketNo,
        t.updatedAt && `更新 ${fmtTime(t.updatedAt)}`,
        linkTo(t.prUrl, 'PR'),
      ]));
      if (str(t.lastError)) card.appendChild(el('div', 'jn-error-text', t.lastError));
      body.appendChild(card);
    });
    return sec;
  }

  function renderErpTickets(data) {
    const erp = data.erp || {};
    const tickets = arr(erp.tickets);
    const { sec, body } = section('erp', 'ct-erp 開發票', { icon: 'file-document', count: tickets.length });
    if (str(erp.error)) body.appendChild(el('div', 'jn-error-text', `讀取失敗：${erp.error}`));
    if (erp.fetchedAt) body.appendChild(meta([`抓取時間 ${fmtTime(erp.fetchedAt)}`]));
    if (!tickets.length) {
      body.appendChild(empty('沒有開發票'));
      return sec;
    }
    tickets.forEach(t => {
      const card = el('div', `jn-card${t.waitingForYaze ? ' jn-waiting' : ''}`);
      const title = el('div', 'jn-card-title');
      const b = badge(t.statusLabel || t.status, t.waitingForYaze ? 'warning' : null);
      if (b) title.appendChild(b);
      title.appendChild(el('span', null, t.title || t.no));
      card.appendChild(title);
      card.appendChild(meta([
        t.no,
        t.requester,
        t.branch,
        t.updatedAt && `更新 ${fmtTime(t.updatedAt)}`,
      ]));
      body.appendChild(card);
    });
    return sec;
  }

  const PROBLEM_KIND = { error: '整則失敗', tool_http: '查詢回錯誤碼', no_tool: '沒送查詢就說出錯' };

  /** 壓成一行並限長 */
  function clip(v, max) {
    const t = str(v).replace(/\s+/g, ' ').trim();
    return t.length > max ? `${t.slice(0, max)}…` : t;
  }

  /**
   * 小擎出錯紀錄（/api/jinn/problems 的 problems 原樣：{at, user, kind, question, answer, calls}），
   * 呈現方式比照 jinn-agent src/erp-format.mjs 的 problemsMd。認不得的格式退回原始 JSON。
   */
  function renderProblem(p) {
    const li = el('li', 'jn-item jn-problem');
    const known = p && typeof p === 'object'
      && ['at', 'user', 'kind', 'question', 'answer', 'calls'].some(k => k in p);
    if (!known) {
      let text;
      if (p === null || p === undefined) text = '';
      else if (typeof p !== 'object') text = String(p);
      else {
        try { text = JSON.stringify(p); } catch { text = String(p); }
      }
      li.appendChild(el('span', 'jn-item-title', text));
      return li;
    }
    const card = el('div', 'jn-problem-body');
    card.appendChild(meta([
      p.at && fmtTime(p.at),
      clip(p.user, 20),
      badge(PROBLEM_KIND[p.kind] || clip(p.kind, 20), 'warning'),
    ]));
    if (str(p.question)) card.appendChild(el('div', 'jn-problem-q', `問：${clip(p.question, 80)}`));
    if (str(p.answer)) card.appendChild(el('div', 'jn-problem-a', `答：${clip(p.answer, 200)}`));
    const calls = arr(p.calls);
    const callText = calls.length
      ? calls.map(c => `${clip(c && c.path, 80)} → ${c && c.status != null ? c.status : '無回應'}`).join('；')
      : '沒有送出查詢';
    card.appendChild(el('div', 'jn-problem-calls', `查詢：${callText}`));
    li.appendChild(card);
    return li;
  }

  function renderXiaoqing(data) {
    const erp = data.erp || {};
    const { sec, body } = section('xiaoqing', '小擎狀態與出錯', { icon: 'alert-circle' });

    const services = erp.services && typeof erp.services === 'object' ? erp.services : null;
    body.appendChild(el('h4', 'jn-sub', '服務'));
    if (!services || !Object.keys(services).length) {
      body.appendChild(empty('沒有小擎服務資料'));
    } else {
      const list = el('div', 'jn-rows');
      Object.keys(services).forEach(name => {
        const s = services[name] || {};
        const row = el('div', 'jn-row');
        row.appendChild(el('span', `jn-dot ${s.online ? 'jn-dot-ok' : 'jn-dot-bad'}`));
        row.appendChild(el('span', 'jn-row-main', name));
        row.appendChild(el('span', 'jn-row-side', s.online ? '在線' : '離線'));
        if (s.running !== undefined) row.appendChild(el('span', 'jn-row-side', `執行 ${s.running}`));
        if (s.queued !== undefined) row.appendChild(el('span', 'jn-row-side', `排隊 ${s.queued}`));
        list.appendChild(row);
      });
      body.appendChild(list);
    }

    const problems = arr(erp.problems);
    body.appendChild(el('h4', 'jn-sub', '出錯'));
    if (!problems.length) {
      body.appendChild(empty('沒有回報的問題'));
    } else {
      const list = el('ul', 'jn-items');
      problems.forEach(p => list.appendChild(renderProblem(p)));
      body.appendChild(list);
    }

    const errors = arr(data.errors);
    if (errors.length) {
      body.appendChild(el('h4', 'jn-sub', '狀態頁讀不到的部分'));
      const list = el('ul', 'jn-items');
      errors.forEach(e => list.appendChild(el('li', 'jn-item jn-error-text', e)));
      body.appendChild(list);
    }
    return sec;
  }

  function renderDigest(data) {
    const digest = data.digest;
    const { sec, body } = section('digest', '最新警告摘要', { icon: 'file-document' });
    if (!digest || !str(digest.text)) {
      body.appendChild(empty('沒有警告摘要'));
      return sec;
    }
    body.appendChild(meta([digest.file, digest.at && fmtTime(digest.at)]));
    body.appendChild(el('pre', 'jn-digest', digest.text));
    return sec;
  }

  // ── 主畫面 ─────────────────────────────────────────────────

  function getContainer() {
    if (!windowId) return null;
    return document.querySelector(`#${windowId} .jinn-status`);
  }

  function setBanner(text, tone) {
    const container = getContainer();
    const banner = container?.querySelector('.jn-banner');
    if (!banner) return;
    banner.textContent = text || '';
    banner.className = `jn-banner${tone ? ` jn-banner-${tone}` : ''}`;
    banner.hidden = !text;
  }

  function render(payload) {
    const container = getContainer();
    if (!container) return;
    const content = container.querySelector('.jn-content');
    const updated = container.querySelector('.jn-updated');
    const data = payload && typeof payload.data === 'object' && payload.data ? payload.data : {};

    if (payload.stale) {
      const age = payload.ageSeconds;
      setBanner(
        typeof age === 'number' ? `Jinn 狀態 ${Math.floor(age / 60)} 分鐘沒更新` : 'Jinn 狀態沒有更新時間',
        'warning'
      );
    } else {
      setBanner('');
    }

    if (updated) {
      updated.textContent = data.generatedAt ? `資料時間 ${fmtTime(data.generatedAt)}` : '';
    }

    const frag = document.createDocumentFragment();
    frag.appendChild(renderAttention(data));
    frag.appendChild(renderNow(data));
    frag.appendChild(renderBacklogs(data));
    frag.appendChild(renderTickets(data));
    frag.appendChild(renderErpTickets(data));
    frag.appendChild(renderXiaoqing(data));
    frag.appendChild(renderDigest(data));
    content.replaceChildren(frag);
  }

  async function refresh() {
    if (loading || !windowId) return;
    loading = true;
    const container = getContainer();
    container?.querySelector('.jn-refresh-btn')?.classList.add('is-loading');
    try {
      const res = await fetch('/api/jinn-status', { headers: getAuthHeaders() });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        const detail = typeof err.detail === 'string' ? err.detail : `HTTP ${res.status}`;
        throw new Error(res.status === 403 ? '沒有「Jinn 工作狀態」權限' : detail);
      }
      lastPayload = await res.json();
      render(lastPayload);
    } catch (e) {
      // 保留上一次成功的內容，只在頂端提示
      setBanner(`讀取失敗：${e.message || e}`, 'error');
      if (!lastPayload) {
        const content = getContainer()?.querySelector('.jn-content');
        content?.replaceChildren(empty('還沒有資料'));
      }
    } finally {
      loading = false;
      getContainer()?.querySelector('.jn-refresh-btn')?.classList.remove('is-loading');
    }
  }

  function buildWindowContent() {
    return `
      <div class="jinn-status">
        <div class="jn-toolbar">
          <span class="jn-updated"></span>
          <button type="button" class="jn-refresh-btn" title="重新整理">
            <span class="icon">${typeof window.getIcon === 'function' ? window.getIcon('refresh') : ''}</span>
            <span>重新整理</span>
          </button>
        </div>
        <div class="jn-banner" hidden></div>
        <div class="jn-content">
          <div class="jn-empty">載入中…</div>
        </div>
      </div>`;
  }

  function stopTimer() {
    if (timerId) {
      clearInterval(timerId);
      timerId = null;
    }
  }

  function initApp(windowEl) {
    windowId = windowEl.id;
    const container = windowEl.querySelector('.jinn-status');
    container?.querySelector('.jn-refresh-btn')?.addEventListener('click', refresh);
    stopTimer();
    timerId = setInterval(refresh, REFRESH_MS);
    refresh();
  }

  function open() {
    const existingWindow = WindowModule.getWindowByAppId(APP_ID);
    if (existingWindow) {
      WindowModule.focusWindow(existingWindow.windowId);
      if (existingWindow.minimized) {
        WindowModule.restoreWindow(existingWindow.windowId);
      }
      return;
    }

    WindowModule.createWindow({
      title: 'Jinn 工作狀態',
      appId: APP_ID,
      icon: 'robot-outline',
      width: 760,
      height: 620,
      content: buildWindowContent(),
      onInit: initApp,
      onClose: () => {
        stopTimer();
        windowId = null;
        lastPayload = null;
      }
    });
  }

  function close() {
    if (windowId) {
      WindowModule.closeWindow(windowId);
    }
  }

  return { open, close };
})();
// 將模組掛載到 window，供 desktop.js lazy-loader 偵測
window.JinnStatusApp = JinnStatusApp;
