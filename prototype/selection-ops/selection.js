/* 选品采集池：筛选、抽屉、采集、批量准入、CSV 导出 */
(function () {
  const state = {
    filters: { site: 'ALL', category: 'ALL', keyword: '', price: 'ALL', sales: 'ALL', sort: 'score' },
    page: 1,
    pageSize: 8,
    rows: [],
    extra: [],
    selected: new Set(),
    loading: false
  };

  const els = {
    rows: document.getElementById('product-rows'),
    pageInfo: document.getElementById('page-info'),
    pageBtns: document.getElementById('page-btns'),
    siteChips: document.getElementById('site-chips'),
    category: document.getElementById('category'),
    keyword: document.getElementById('keyword'),
    price: document.getElementById('price'),
    sales: document.getElementById('sales'),
    sort: document.getElementById('sort'),
    batchBar: document.getElementById('batch-bar'),
    batchCount: document.getElementById('batch-count'),
    filterSummary: document.getElementById('filter-summary'),
    drawer: document.getElementById('drawer'),
    drawerBackdrop: document.getElementById('drawer-backdrop'),
    modal: document.getElementById('modal')
  };

  document.getElementById('export-icon').innerHTML = YF.icon('download', 15);
  document.getElementById('collect-icon').innerHTML = YF.icon('plus', 15);
  document.getElementById('search-icon').innerHTML = YF.icon('search', 15);

  function statusOf(product) {
    const decision = YF_STORE.getDecisions()[product.id];
    if (decision && decision.status === 'approved') return '已通过';
    if (decision && decision.status === 'rejected') return '已驳回';
    if (YF_STORE.getQueue().some(function (entry) { return entry.productId === product.id; })) return '准入中';
    return product.status;
  }

  function sparkline(trend) {
    const width = 66;
    const height = 22;
    const min = Math.min.apply(null, trend);
    const max = Math.max.apply(null, trend);
    const points = trend.map(function (value, index) {
      const x = (index / (trend.length - 1)) * width;
      const y = height - 2 - ((value - min) / (max - min || 1)) * (height - 4);
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    const up = trend[trend.length - 1] >= trend[0];
    return '<svg class="spark" viewBox="0 0 ' + width + ' ' + height + '" fill="none"><polyline points="' + points +
      '" stroke="' + (up ? '#1f7a5c' : '#b23b3b') + '" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  }

  function scoreFill(score) {
    const cls = score >= 80 ? '' : score >= 70 ? 'warn' : 'bad';
    return '<span class="score-bar"><span class="score-fill ' + cls + '" style="width:' + score + '%"></span></span>';
  }

  function renderSiteChips() {
    const sites = [{ code: 'ALL', label: '全部站点' }].concat(YF_DATA.sites);
    els.siteChips.innerHTML = sites.map(function (site) {
      return '<button class="chip ' + (state.filters.site === site.code ? 'is-active' : '') +
        '" type="button" data-site="' + site.code + '">' + site.label + '</button>';
    }).join('');
  }

  function renderCategoryOptions() {
    els.category.innerHTML = '<option value="ALL">全部类目</option>' +
      YF_DATA.categories.map(function (category) {
        return '<option value="' + category + '" ' + (state.filters.category === category ? 'selected' : '') + '>' + category + '</option>';
      }).join('');
  }

  function allRows() {
    return state.rows.concat(state.extra);
  }

  function filteredRows() {
    let rows = allRows();
    const f = state.filters;
    if (f.site !== 'ALL') rows = rows.filter(function (p) { return p.site === f.site; });
    if (f.category !== 'ALL') rows = rows.filter(function (p) { return p.category === f.category; });
    if (f.keyword) {
      const key = f.keyword.toLowerCase();
      rows = rows.filter(function (p) {
        return (p.title + ' ' + p.shop + ' ' + p.keywords.join(' ')).toLowerCase().indexOf(key) >= 0;
      });
    }
    if (f.price !== 'ALL') {
      const range = f.price.split('-').map(Number);
      rows = rows.filter(function (p) { return p.price >= range[0] && p.price <= range[1]; });
    }
    if (f.sales !== 'ALL') rows = rows.filter(function (p) { return p.monthly_sales >= Number(f.sales); });
    rows.sort(function (a, b) {
      if (f.sort === 'sales') return b.monthly_sales - a.monthly_sales;
      if (f.sort === 'rating') return b.rating - a.rating;
      if (f.sort === 'price') return a.price - b.price;
      return b.admission - a.admission;
    });
    return rows;
  }

  function skeleton() {
    els.rows.innerHTML = new Array(6).fill(0).map(function () {
      return '<tr class="skeleton-row"><td><span class="skeleton" style="width:16px;height:16px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:240px;height:32px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:42px;height:18px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:58px;height:18px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:52px;height:18px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:44px;height:18px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:52px;height:18px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:66px;height:20px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:70px;height:18px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:48px;height:18px;display:block"></span></td>' +
        '<td><span class="skeleton" style="width:62px;height:18px;display:block"></span></td></tr>';
    }).join('');
  }

  async function load() {
    state.loading = true;
    state.page = 1;
    skeleton();
    try {
      state.rows = await YF_API.fetchProducts(state.filters);
      state.loading = false;
      render();
    } catch (error) {
      state.loading = false;
      YF.toast('商品加载失败，请重试', 'error');
    }
  }

  function render() {
    const rows = filteredRows();
    const total = rows.length;
    const pages = Math.max(1, Math.ceil(total / state.pageSize));
    if (state.page > pages) state.page = pages;
    const start = (state.page - 1) * state.pageSize;
    const pageRows = rows.slice(start, start + state.pageSize);

    if (!pageRows.length) {
      els.rows.innerHTML = '<tr><td colspan="11"><div class="empty">' + YF.icon('search', 28) +
        '<strong>没有匹配的候选商品</strong><span>调整站点、类目或关键词后重试</span></div></td></tr>';
    } else {
      els.rows.innerHTML = pageRows.map(function (product) {
        const status = statusOf(product);
        const queued = status === '准入中' || status === '已通过' || status === '已驳回';
        const selected = state.selected.has(product.id);
        return '<tr data-id="' + product.id + '">' +
          '<td class="check-col"><span class="check-box ' + (selected ? 'is-checked' : '') + '" data-select="' + product.id + '" role="checkbox">' + (selected ? YF.icon('check', 11) : '') + '</span></td>' +
          '<td><div class="product-cell">' + YF.productThumb(product) + '<div><div class="product-name">' + YF.esc(product.title) + '</div>' +
            '<div class="product-meta"><span class="mono-id">' + product.itemid + '</span><span>·</span><span>' + YF.esc(product.shop) + '</span></div></div></div></td>' +
          '<td><span class="tag blue">' + product.site + '</span></td>' +
          '<td>' + product.category + '</td>' +
          '<td><strong class="num">' + YF.money(product.price) + '</strong><div class="muted" style="font-size:10px">' + product.price_local + '</div></td>' +
          '<td><span class="num">' + product.monthly_sales.toLocaleString() + '</span></td>' +
          '<td><strong class="num">' + product.rating.toFixed(1) + '</strong><div class="muted" style="font-size:10px">' + product.reviews.toLocaleString() + ' 评价</div></td>' +
          '<td>' + sparkline(product.trend) + '</td>' +
          '<td><div class="score-cell"><span class="score-value">' + product.admission + '</span>' + scoreFill(product.admission) + '</div></td>' +
          '<td><span class="tag ' + YF.tagClass(status) + '">' + status + '</span></td>' +
          '<td><div class="row-actions"><button class="link-btn" type="button" data-action="view">查看</button>' +
            (queued ? '<span class="hint" style="font-size:10.5px">已入队</span>' : '<button class="link-btn danger" type="button" data-action="submit">准入</button>') +
          '</div></td></tr>';
      }).join('');
    }

    els.pageInfo.textContent = total ? '第 ' + (start + 1) + '-' + Math.min(start + state.pageSize, total) + ' 条 / 共 ' + total + ' 条' : '共 0 条';
    els.pageBtns.innerHTML = '';
    const prev = document.createElement('button');
    prev.className = 'page-btn';
    prev.textContent = '上一页';
    prev.disabled = state.page <= 1;
    prev.addEventListener('click', function () { state.page -= 1; render(); });
    els.pageBtns.appendChild(prev);
    for (let i = 1; i <= pages; i += 1) {
      const btn = document.createElement('button');
      btn.className = 'page-btn' + (i === state.page ? ' is-active' : '');
      btn.textContent = String(i);
      btn.addEventListener('click', (function (page) {
        return function () { state.page = page; render(); };
      })(i));
      els.pageBtns.appendChild(btn);
    }
    const next = document.createElement('button');
    next.className = 'page-btn';
    next.textContent = '下一页';
    next.disabled = state.page >= pages;
    next.addEventListener('click', function () { state.page += 1; render(); });
    els.pageBtns.appendChild(next);

    const pageIds = pageRows.map(function (p) { return p.id; });
    const allSelected = pageIds.length > 0 && pageIds.every(function (id) { return state.selected.has(id); });
    document.getElementById('check-all').classList.toggle('is-checked', allSelected);

    updateStats();
    updateBatchBar();
    updateFilterSummary();
  }

  function updateStats() {
    const products = allRows();
    const queued = YF_STORE.getQueue().map(function (entry) { return entry.productId; });
    const decisions = YF_STORE.getDecisions();
    const pending = products.filter(function (p) {
      if (queued.indexOf(p.id) >= 0) return false;
      return !decisions[p.id] && p.status === '待准入';
    }).length;
    document.getElementById('stat-total').innerHTML = products.length + '<small>个</small>';
    document.getElementById('stat-pending').innerHTML = pending + '<small>个</small>';
  }

  function updateFilterSummary() {
    const f = state.filters;
    const parts = [f.site === 'ALL' ? '全部站点' : YF.siteName(f.site)];
    if (f.category !== 'ALL') parts.push(f.category);
    if (f.keyword) parts.push('关键词「' + f.keyword + '」');
    els.filterSummary.textContent = parts.join(' · ');
  }

  function updateBatchBar() {
    els.batchBar.classList.toggle('hidden', state.selected.size === 0);
    els.batchCount.textContent = '已选 ' + state.selected.size + ' 个';
  }

  function openDrawer(productId) {
    const product = allRows().find(function (p) { return p.id === productId; });
    if (!product) return;
    const status = statusOf(product);
    const queued = status === '准入中' || status === '已通过' || status === '已驳回';
    const rules = [
      ['月销 ≥ 300', product.monthly_sales >= 300, product.monthly_sales.toLocaleString() + ' 件'],
      ['评分 ≥ 4.5', product.rating >= 4.5, product.rating.toFixed(1)],
      ['准入分 ≥ 75', product.admission >= 75, String(product.admission)],
      ['价格带匹配', product.price_band === '合适', product.price_band],
      ['IP 风险低', !product.ip_risk, product.ip_risk ? '高风险' : '低风险']
    ];
    els.drawer.innerHTML = `
      <div class="drawer-head">
        <div><h2>${YF.esc(product.title)}</h2><div class="sub">${product.itemid} · ${YF.esc(product.shop)} · 更新于 ${product.updated}</div></div>
        <button class="icon-btn" type="button" data-drawer="close">${YF.icon('x', 16)}</button>
      </div>
      <div class="drawer-body">
        <div class="product-hero" style="margin-bottom:18px">
          ${YF.productThumb(product, true)}
          <div>
            <div class="title">${YF.esc(product.title)}</div>
            <div class="product-meta" style="margin-top:7px">
              <span class="tag blue">${product.site} · ${YF.siteName(product.site)}</span>
              <span class="tag">${product.category}</span>
              <span class="tag ${YF.tagClass(status)}">${status}</span>
            </div>
            <div class="hint" style="margin-top:8px">${product.note}</div>
          </div>
        </div>
        <div class="drawer-section">
          <h3>核心数据</h3>
          <div class="kv-grid">
            <div class="kv"><small>价格</small><strong>${YF.money(product.price)} <span class="muted" style="font-weight:400">/ ${product.price_local}</span></strong></div>
            <div class="kv"><small>月销 / 累计</small><strong>${product.monthly_sales.toLocaleString()} / ${product.historical_sold.toLocaleString()}</strong></div>
            <div class="kv"><small>评分 / 评价</small><strong>${product.rating.toFixed(1)} / ${product.reviews.toLocaleString()}</strong></div>
            <div class="kv"><small>店铺 / 站点</small><strong>${YF.esc(product.shop)} · ${YF.siteName(product.site)}</strong></div>
          </div>
        </div>
        <div class="drawer-section">
          <h3>准入检查</h3>
          ${rules.map(function (rule) {
            return '<div class="rule-row"><span class="left">' +
              '<span class="check-icon ' + (rule[1] ? 'pass' : 'fail') + '">' + YF.icon(rule[1] ? 'check' : 'x', 11) + '</span>' +
              rule[0] + '</span><span class="mono" style="font-size:11px">' + rule[2] + '</span></div>';
          }).join('')}
        </div>
        <div class="drawer-section">
          <h3>关键词</h3>
          <div class="chips">${product.keywords.map(function (key) { return '<span class="tag">' + YF.esc(key) + '</span>'; }).join('')}</div>
        </div>
        <div class="drawer-section">
          <h3>7 日销量趋势</h3>
          ${sparkline(product.trend)}
          <div class="hint" style="margin-top:6px">基于知虾历史销量快照，仅供准入参考</div>
        </div>
      </div>
      <div class="drawer-foot">
        <a class="btn" href="materials.html?product=${product.id}">查看素材匹配</a>
        ${queued
          ? '<button class="btn btn-primary" type="button" disabled>已加入准入队列</button>'
          : '<button class="btn btn-accent" type="button" data-drawer="submit" data-id="' + product.id + '">发起准入</button>'}
      </div>`;
    els.drawer.classList.add('is-open');
    els.drawerBackdrop.classList.add('is-open');
  }

  function closeDrawer() {
    els.drawer.classList.remove('is-open');
    els.drawerBackdrop.classList.remove('is-open');
  }

  function submitToQueue(ids) {
    const added = YF_STORE.enqueue(ids);
    if (!added) {
      YF.toast('所选商品已在准入队列中', 'warn');
      return;
    }
    state.selected.clear();
    YF.toast('已提交 ' + added + ' 个商品到准入队列，可在合格判定中心查看');
    closeDrawer();
    render();
  }

  function openCollectModal() {
    els.modal.className = 'modal-backdrop is-open';
    els.modal.innerHTML = `
      <div class="modal" role="dialog" aria-modal="true">
        <div class="modal-head"><h2>采集新商品</h2><button class="icon-btn" type="button" data-modal="close">${YF.icon('x', 16)}</button></div>
        <div class="modal-body">
          <div class="form-grid">
            <div class="field"><label>站点</label>
              <select class="select" id="collect-site">${YF_DATA.sites.map(function (s) { return '<option value="' + s.code + '">' + s.label + '（' + s.code + '）</option>'; }).join('')}</select>
            </div>
            <div class="field"><label>类目</label>
              <select class="select" id="collect-category">${YF_DATA.categories.map(function (c) { return '<option value="' + c + '">' + c + '</option>'; }).join('')}</select>
            </div>
            <div class="field full"><label>关键词</label>
              <input class="input" id="collect-keyword" value="storage box" placeholder="例如 storage box / neck fan" />
            </div>
            <div class="field"><label>数据源</label><input class="input" value="知虾 Shopee MCP" disabled /></div>
            <div class="field"><label>返回上限</label><input class="input" value="2 个演示候选" disabled /></div>
            <div class="field full"><div class="hint">演示模式：将返回 2 个按知虾字段生成的候选商品，并自动加入采集池。</div></div>
          </div>
        </div>
        <div class="modal-foot">
          <button class="btn" type="button" data-modal="close">取消</button>
          <button class="btn btn-accent" type="button" id="collect-submit">${YF.icon('search', 15)}开始采集</button>
        </div>
      </div>`;
  }

  function closeModal() {
    els.modal.className = 'modal-backdrop';
    els.modal.innerHTML = '';
  }

  async function runCollect() {
    const button = document.getElementById('collect-submit');
    const site = document.getElementById('collect-site').value;
    const keyword = document.getElementById('collect-keyword').value.trim() || 'storage box';
    button.disabled = true;
    button.innerHTML = YF.icon('refresh-cw', 15, 'spin') + '采集中…';
    try {
      const items = await YF_API.collectProducts({ site: site, keyword: keyword });
      items.forEach(function (item) {
        if (!allRows().some(function (p) { return p.id === item.id; })) state.extra.push(item);
      });
      closeModal();
      state.filters.site = site;
      state.filters.category = 'ALL';
      state.filters.keyword = '';
      els.keyword.value = '';
      renderSiteChips();
      renderCategoryOptions();
      state.page = 1;
      render();
      YF.toast('采集完成：新增 ' + items.length + ' 个候选商品');
    } catch (error) {
      button.disabled = false;
      button.innerHTML = YF.icon('search', 15) + '开始采集';
      YF.toast('采集失败，请重试', 'error');
    }
  }

  function exportCsv() {
    const rows = filteredRows();
    const header = ['itemid', 'title', 'site', 'category', 'price_usd', 'monthly_sales', 'rating', 'admission_score', 'status'];
    const lines = [header.join(',')].concat(rows.map(function (p) {
      return [p.itemid, '"' + p.title.replace(/"/g, '""') + '"', p.site, p.category, p.price, p.monthly_sales, p.rating, p.admission, statusOf(p)].join(',');
    }));
    const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
    const link = document.createElement('a');
    const date = new Date();
    const stamp = date.getFullYear() + String(date.getMonth() + 1).padStart(2, '0') + String(date.getDate()).padStart(2, '0');
    link.href = URL.createObjectURL(blob);
    link.download = 'yf-selection-' + stamp + '.csv';
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
    YF.toast('已导出 ' + rows.length + ' 条候选商品');
  }

  // ---------- 事件绑定 ----------
  els.siteChips.addEventListener('click', function (event) {
    const chip = event.target.closest('[data-site]');
    if (!chip) return;
    state.filters.site = chip.getAttribute('data-site');
    renderSiteChips();
    state.page = 1;
    render();
  });

  let keywordTimer = null;
  els.keyword.addEventListener('input', function () {
    clearTimeout(keywordTimer);
    keywordTimer = setTimeout(function () {
      state.filters.keyword = els.keyword.value.trim();
      state.page = 1;
      render();
    }, 220);
  });
  els.category.addEventListener('change', function () { state.filters.category = els.category.value; state.page = 1; render(); });
  els.price.addEventListener('change', function () { state.filters.price = els.price.value; state.page = 1; render(); });
  els.sales.addEventListener('change', function () { state.filters.sales = els.sales.value; state.page = 1; render(); });
  els.sort.addEventListener('change', function () { state.filters.sort = els.sort.value; render(); });

  document.getElementById('reset-btn').addEventListener('click', function () {
    state.filters = { site: 'ALL', category: 'ALL', keyword: '', price: 'ALL', sales: 'ALL', sort: 'score' };
    els.keyword.value = '';
    els.category.value = 'ALL';
    els.price.value = 'ALL';
    els.sales.value = 'ALL';
    els.sort.value = 'score';
    state.page = 1;
    renderSiteChips();
    render();
    YF.toast('筛选条件已重置');
  });

  document.getElementById('check-all').addEventListener('click', function () {
    const rows = filteredRows().slice((state.page - 1) * state.pageSize, state.page * state.pageSize);
    const allSelected = rows.every(function (p) { return state.selected.has(p.id); });
    rows.forEach(function (p) {
      if (allSelected) state.selected.delete(p.id);
      else state.selected.add(p.id);
    });
    this.classList.toggle('is-checked', !allSelected);
    render();
  });

  els.rows.addEventListener('click', function (event) {
    const select = event.target.closest('[data-select]');
    if (select) {
      event.stopPropagation();
      const id = select.getAttribute('data-select');
      if (state.selected.has(id)) state.selected.delete(id);
      else state.selected.add(id);
      render();
      return;
    }
    const action = event.target.closest('[data-action]');
    if (action) {
      event.stopPropagation();
      const row = event.target.closest('tr[data-id]');
      const id = row.getAttribute('data-id');
      if (action.getAttribute('data-action') === 'view') openDrawer(id);
      if (action.getAttribute('data-action') === 'submit') submitToQueue([id]);
      return;
    }
    const row = event.target.closest('tr[data-id]');
    if (row) openDrawer(row.getAttribute('data-id'));
  });

  document.getElementById('batch-btn').addEventListener('click', function () {
    if (!state.selected.size) return;
    submitToQueue(Array.from(state.selected));
  });
  document.getElementById('batch-clear').addEventListener('click', function () {
    state.selected.clear();
    render();
  });

  els.drawerBackdrop.addEventListener('click', closeDrawer);
  els.drawer.addEventListener('click', function (event) {
    const close = event.target.closest('[data-drawer="close"]');
    if (close) { closeDrawer(); return; }
    const submit = event.target.closest('[data-drawer="submit"]');
    if (submit) submitToQueue([submit.getAttribute('data-id')]);
  });

  document.getElementById('collect-btn').addEventListener('click', openCollectModal);
  document.getElementById('export-btn').addEventListener('click', exportCsv);

  els.modal.addEventListener('click', function (event) {
    if (event.target === els.modal) { closeModal(); return; }
    if (event.target.closest('[data-modal="close"]')) { closeModal(); return; }
    if (event.target.closest('#collect-submit')) runCollect();
  });

  document.addEventListener('keydown', function (event) {
    if (event.key !== 'Escape') return;
    closeDrawer();
    closeModal();
  });

  renderSiteChips();
  renderCategoryOptions();
  load();
})();
