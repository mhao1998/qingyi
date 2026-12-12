/* 内容创作：关键词三榜、Listing 草稿、Claims 证据、图片计划 */
(function () {
  const params = new URLSearchParams(window.location.search);
  const state = {
    productId: params.get('product') || YF_STORE.getActiveProductId() || 'p1',
    tab: 'keywords',
    claimFilter: 'ALL',
    content: null,
    draft: null,
    lint: [],
    dirty: false
  };

  const els = {
    productSelect: document.getElementById('product-select'),
    tabs: document.getElementById('tabs'),
    tabContent: document.getElementById('tab-content'),
    tabHint: document.getElementById('tab-hint'),
    skillRoute: document.getElementById('skill-route')
  };

  document.getElementById('regen-icon').innerHTML = YF.icon('refresh-cw', 15);
  document.getElementById('lint-icon').innerHTML = YF.icon('scan-line', 15);
  document.getElementById('route-icon').innerHTML = YF.icon('route', 16);

  const EVIDENCE_LABEL = {
    OWN_FACT: '自有事实',
    COMPETITOR_FACT: '竞品事实',
    CUSTOMER_FEEDBACK: '客户反馈',
    PLATFORM_RULE: '平台规则',
    MARKET_DATA: '市场数据',
    INFERENCE: '模型推断'
  };

  function clone(value) { return JSON.parse(JSON.stringify(value)); }

  function product() {
    return YF_DATA.products.find(function (p) { return p.id === state.productId; }) || YF_DATA.products[0];
  }

  function volume(value) {
    return Number(value || 0).toLocaleString('en-US');
  }

  function competitionTag(level) {
    if (level === '高') return 'red';
    if (level === '中') return 'amber';
    return 'jade';
  }

  function issueCount() {
    return state.lint.filter(function (item) { return item.level !== 'PASS'; }).length;
  }

  function renderProductSelect() {
    els.productSelect.innerHTML = YF_DATA.products.map(function (item) {
      return '<option value="' + item.id + '" ' + (item.id === state.productId ? 'selected' : '') + '>' +
        item.title + '（' + item.site + '）</option>';
    }).join('');
  }

  function renderStats() {
    const keywords = state.content.keywords;
    const all = keywords.primary.concat(keywords.secondary, keywords.longTail);
    const covered = all.filter(function (item) { return item.coverage; }).length;
    const claims = state.content.claims;
    const unverified = claims.filter(function (item) { return item.status === 'UNVERIFIED'; }).length;
    document.getElementById('stat-keywords').innerHTML = covered + '/' + all.length + '<small>个</small>';
    document.getElementById('stat-claims').innerHTML = claims.length + '<small>条</small>';
    document.getElementById('stat-claims-meta').textContent = unverified ? unverified + ' 条未证实，不得进入最终包' : '全部已绑定证据';
    document.getElementById('stat-lint').innerHTML = issueCount() + '<small>个</small>';
    document.getElementById('stat-revision').innerHTML = 'r' + state.content.revision + '<small>版</small>';
  }

  function renderRoute() {
    els.skillRoute.innerHTML = state.content.route.map(function (skill, index) {
      return (index ? '<span class="route-arrow">' + YF.icon('chevron-right', 13) + '</span>' : '') +
        '<span class="route-skill">' + YF.icon('check', 10) + skill + '</span>';
    }).join('');
  }

  function renderTabs() {
    const claims = state.content.claims.length;
    const images = state.content.imagePlan.length;
    const tabs = [
      { key: 'keywords', label: '关键词', count: null },
      { key: 'listing', label: 'Listing 草稿', count: null },
      { key: 'claims', label: 'Claims 证据', count: claims },
      { key: 'images', label: '图片计划', count: images }
    ];
    els.tabs.innerHTML = tabs.map(function (tab) {
      return '<button class="tab-btn ' + (state.tab === tab.key ? 'is-active' : '') + '" type="button" data-tab="' + tab.key + '">' +
        tab.label + (tab.count != null ? '<span class="count">' + tab.count + '</span>' : '') + '</button>';
    }).join('');
    els.tabHint.textContent = state.dirty ? '有未校验修改，点击「运行校验」重新检查' : '编辑后点击「运行校验」重新检查';
  }

  function keywordCard(title, list) {
    return '<div class="keyword-card"><div class="keyword-head"><strong>' + title + '</strong>' +
      '<span class="tag">' + list.length + ' 个</span></div>' +
      list.map(function (item) {
        return '<div class="kw-row"><div><div class="kw-term">' + YF.esc(item.term) + '</div>' +
          '<div class="kw-meta">月搜索 ' + volume(item.volume) + '</div></div>' +
          '<div style="display:flex;align-items:center;gap:6px">' +
          '<span class="tag ' + competitionTag(item.competition) + '">' + item.competition + '竞争</span>' +
          (item.coverage ? '<span style="color:var(--jade)">' + YF.icon('check', 12) + '</span>' : '') +
          '</div></div>';
      }).join('') + '</div>';
  }

  function renderKeywords() {
    const kw = state.content.keywords;
    els.tabContent.innerHTML = '<div class="keyword-cols">' +
      keywordCard('主词 · Primary', kw.primary) +
      keywordCard('副词 · Secondary', kw.secondary) +
      keywordCard('长尾 · Long Tail', kw.longTail) +
      '</div>';
  }

  function lintItem(item) {
    const cls = item.level === 'ERROR' ? 'is-error' : item.level === 'WARNING' ? 'is-warning' : 'is-pass';
    const iconName = item.level === 'ERROR' ? 'alert-triangle' : item.level === 'WARNING' ? 'info' : 'check-circle';
    return '<div class="lint-item ' + cls + '"><span class="lint-icon">' + YF.icon(iconName, 14) + '</span>' +
      '<div><strong style="font-size:11.5px">' + item.code + '</strong>' +
      '<p style="font-size:11px;color:var(--ink-2);margin-top:2px">' + YF.esc(item.message) + '</p></div></div>';
  }

  function renderListing() {
    const draft = state.draft;
    const claims = state.content.claims;
    const unverified = claims.filter(function (item) { return item.status === 'UNVERIFIED'; });
    const errors = state.lint.filter(function (item) { return item.level === 'ERROR'; }).length;
    const warnings = state.lint.filter(function (item) { return item.level === 'WARNING'; }).length;

    const bullets = draft.bullets.map(function (bullet, index) {
      return '<div class="bullet-row">' +
        '<span class="bullet-no">0' + (index + 1) + '</span>' +
        '<div class="bullet-main">' +
        '<textarea class="editor-textarea" data-bullet="' + index + '">' + YF.esc(bullet.text) + '</textarea>' +
        '<span class="evidence-chip">' + YF.icon('file-text', 10) + YF.esc(bullet.evidenceId) + '</span>' +
        '</div></div>';
    }).join('');

    const claimsSummary = claims.map(function (claim) {
      return '<div class="rule-row"><span class="left">' +
        '<span class="tag ' + (claim.status === 'VERIFIED' ? 'jade' : 'amber') + '">' + (claim.status === 'VERIFIED' ? 'VERIFIED' : 'UNVERIFIED') + '</span>' +
        YF.esc(claim.text) + '</span></div>';
    }).join('');

    els.tabContent.innerHTML = '<div class="content-grid">' +
      '<div class="editor-card">' +
        '<div class="editor-field"><div class="editor-label"><strong>标题</strong><span class="char-count" id="count-title"></span></div>' +
          '<input class="editor-input" data-field="title" value="' + YF.esc(draft.title) + '" /></div>' +
        '<div class="editor-field"><div class="editor-label"><strong>五点描述</strong><span class="hint">每条卖点绑定 evidence_id</span></div>' + bullets + '</div>' +
        '<div class="editor-field"><div class="editor-label"><strong>描述</strong><span class="hint">不得出现未证实功效</span></div>' +
          '<textarea class="editor-textarea" data-field="description">' + YF.esc(draft.description) + '</textarea></div>' +
        '<div class="editor-field"><div class="editor-label"><strong>Search Terms</strong><span class="char-count" id="count-search"></span></div>' +
          '<textarea class="editor-textarea" data-field="searchTerms">' + YF.esc(draft.searchTerms) + '</textarea></div>' +
      '</div>' +
      '<div>' +
        '<div class="panel" style="box-shadow:none"><div class="panel-head"><div class="panel-title">Lint 结果</div>' +
          '<span class="tag ' + (errors ? 'red' : warnings ? 'amber' : 'jade') + '">' + errors + ' ERROR · ' + warnings + ' WARN</span></div>' +
          '<div class="panel-body"><div class="lint-list" id="lint-panel">' + state.lint.map(lintItem).join('') + '</div>' +
          '<div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">' +
            '<button class="btn btn-sm" type="button" data-action="fix">修复禁用词</button>' +
            '<a class="btn btn-sm" href="materials.html?product=' + state.productId + '">同步到素材库</a>' +
          '</div></div></div>' +
        '<div class="panel" style="box-shadow:none"><div class="panel-head"><div class="panel-title">Claims 摘要</div>' +
          '<span class="tag ' + (unverified.length ? 'amber' : 'jade') + '">' + unverified.length + ' 未证实</span></div>' +
          '<div class="panel-body"><div class="rule-list">' + claimsSummary + '</div>' +
          '<p class="hint" style="margin-top:8px">未证实声明在 G4 会被拦截，不能进入最终内容包。</p></div></div>' +
      '</div></div>';

    updateCounts();
  }

  function renderClaims() {
    const claims = state.content.claims;
    const filters = [
      { key: 'ALL', label: '全部', count: claims.length },
      { key: 'VERIFIED', label: '已证实', count: claims.filter(function (c) { return c.status === 'VERIFIED'; }).length },
      { key: 'UNVERIFIED', label: '未证实', count: claims.filter(function (c) { return c.status === 'UNVERIFIED'; }).length }
    ];
    const rows = claims.filter(function (claim) {
      return state.claimFilter === 'ALL' || claim.status === state.claimFilter;
    });
    els.tabContent.innerHTML = '<div class="chips" style="margin-bottom:14px">' +
      filters.map(function (filter) {
        return '<button class="chip ' + (state.claimFilter === filter.key ? 'is-active' : '') + '" type="button" data-claim-filter="' + filter.key + '">' +
          filter.label + '<span class="count">' + filter.count + '</span></button>';
      }).join('') + '</div>' +
      '<div class="claim-list">' + rows.map(function (claim) {
        return '<div class="claim-row"><div><div class="claim-text">' + YF.esc(claim.text) + '</div>' +
          '<div class="claim-ev">' +
            (claim.evidenceId
              ? '<span class="evidence-chip">' + YF.icon('file-text', 10) + YF.esc(claim.evidenceId) + '</span>'
              : '<span class="tag red">无证据</span>') +
            '<span>' + (EVIDENCE_LABEL[claim.sourceType] || claim.sourceType) + '</span>' +
            '<span>· 置信度 ' + claim.confidence + '</span>' +
          '</div></div>' +
          '<div style="text-align:right"><span class="tag ' + (claim.status === 'VERIFIED' ? 'jade' : 'amber') + '">' + claim.status + '</span>' +
          '<div style="margin-top:5px"><button class="link-btn" type="button" data-claim="' + claim.id + '">查看依据</button></div></div></div>';
      }).join('') + '</div>';
  }

  function imageStatusTag(status) {
    if (status === '已有素材') return 'jade';
    if (status === '兜底生成') return 'orange';
    if (status === '待匹配') return 'blue';
    return 'amber';
  }

  function renderImages() {
    const plan = state.content.imagePlan;
    els.tabContent.innerHTML = '<div class="imageplan-grid">' + plan.map(function (item) {
      return '<div class="imageplan-card"><div class="ip-type">' + item.type + '</div>' +
        '<div class="ip-spec">' + YF.esc(item.spec) + '</div>' +
        '<div class="ip-foot"><span class="tag ' + imageStatusTag(item.status) + '">' + item.status + '</span>' +
        (item.needId
          ? '<a class="link-btn" href="materials.html?product=' + state.productId + '&need=' + item.needId + '">查看匹配 →</a>'
          : '<a class="link-btn" href="materials.html?product=' + state.productId + '">去素材库 →</a>') +
        '</div></div>';
    }).join('') + '</div>' +
    '<p class="hint" style="margin-top:12px">图片计划由 image_plan Skill 生成，每个视觉需求进入素材匹配子图；低于 0.75 时走兜底生成或人工任务。</p>';
  }

  function renderTab() {
    renderTabs();
    if (state.tab === 'keywords') renderKeywords();
    if (state.tab === 'listing') renderListing();
    if (state.tab === 'claims') renderClaims();
    if (state.tab === 'images') renderImages();
  }

  function renderAll() {
    renderProductSelect();
    renderStats();
    renderRoute();
    renderTab();
  }

  function updateCounts() {
    const titleCount = document.getElementById('count-title');
    if (titleCount) {
      titleCount.textContent = state.draft.title.length + ' / 200';
      titleCount.classList.toggle('over', state.draft.title.length > 200);
    }
    const searchCount = document.getElementById('count-search');
    if (searchCount) {
      const bytes = typeof TextEncoder !== 'undefined'
        ? new TextEncoder().encode(state.draft.searchTerms).length
        : state.draft.searchTerms.length;
      searchCount.textContent = bytes + ' / 250 bytes';
      searchCount.classList.toggle('over', bytes > 250);
    }
  }

  async function load(productId) {
    state.productId = productId;
    state.tab = 'keywords';
    state.claimFilter = 'ALL';
    state.dirty = false;
    YF_STORE.setActiveProductId(productId);
    els.tabContent.innerHTML = '<div class="empty">' + YF.icon('file-text', 28) + '<strong>加载草稿中</strong><span>正在检查结构与证据</span></div>';
    const source = YF_DATA.content[productId] || YF_DATA.content.p1;
    state.content = clone(source);
    state.draft = clone(source.draft);
    state.lint = await YF_API.lintListing(state.draft, state.content.claims, product().keywords[0]);
    renderAll();
  }

  async function runLint() {
    const button = document.getElementById('lint-btn');
    button.disabled = true;
    button.innerHTML = YF.icon('refresh-cw', 15, 'spin') + '校验中…';
    const claims = state.content.claims;
    state.lint = await YF_API.lintListing(state.draft, claims, product().keywords[0]);
    state.dirty = false;
    button.disabled = false;
    button.innerHTML = YF.icon('scan-line', 15) + '运行校验';
    renderStats();
    if (state.tab === 'listing') renderListing();
    else renderTab();
    const errors = state.lint.filter(function (item) { return item.level === 'ERROR'; }).length;
    const warnings = state.lint.filter(function (item) { return item.level === 'WARNING'; }).length;
    YF.toast(errors ? '校验完成：' + errors + ' 个 ERROR，需修复' : warnings ? '校验完成：' + warnings + ' 个警告' : '校验通过，无阻断项', errors ? 'error' : warnings ? 'warn' : 'success');
  }

  async function regenerate() {
    const button = document.getElementById('regen-btn');
    button.disabled = true;
    button.innerHTML = YF.icon('refresh-cw', 15, 'spin') + '生成中…';
    await new Promise(function (resolve) { setTimeout(resolve, 750); });
    state.content.revision += 1;
    state.draft = clone(YF_DATA.content[state.productId].draft);
    state.lint = await YF_API.lintListing(state.draft, state.content.claims, product().keywords[0]);
    state.dirty = false;
    button.disabled = false;
    button.innerHTML = YF.icon('refresh-cw', 15) + '重新生成';
    renderAll();
    YF.toast('已重新生成 r' + state.content.revision + ' 草稿，旧素材匹配需重跑');
  }

  function stripForbidden(text) {
    return text
      .replace(/\bbest\b/gi, '')
      .replace(/100\s*%/gi, '')
      .replace(/(^|[^a-z-])free([^a-z-]|$)/gi, '$1$2')
      .replace(/\bwaterproof\b/gi, '')
      .replace(/\bcure\b/gi, '')
      .replace(/\bfda\b/gi, '')
      .replace(/\s{2,}/g, ' ')
      .trim();
  }

  async function fixForbidden() {
    state.draft.title = stripForbidden(state.draft.title);
    state.draft.description = stripForbidden(state.draft.description);
    state.draft.searchTerms = stripForbidden(state.draft.searchTerms);
    state.draft.bullets = state.draft.bullets.map(function (bullet) {
      return Object.assign({}, bullet, { text: stripForbidden(bullet.text) });
    });
    state.lint = await YF_API.lintListing(state.draft, state.content.claims, product().keywords[0]);
    state.dirty = false;
    renderStats();
    renderListing();
    YF.toast('已移除禁用词并重新校验');
  }

  // ---------- 事件 ----------
  els.tabs.addEventListener('click', function (event) {
    const tab = event.target.closest('[data-tab]');
    if (!tab) return;
    state.tab = tab.getAttribute('data-tab');
    renderTab();
  });

  els.tabContent.addEventListener('input', function (event) {
    const field = event.target.getAttribute('data-field');
    const bullet = event.target.getAttribute('data-bullet');
    if (field) state.draft[field] = event.target.value;
    if (bullet != null) state.draft.bullets[Number(bullet)].text = event.target.value;
    if (field || bullet != null) {
      state.dirty = true;
      els.tabHint.textContent = '有未校验修改，点击「运行校验」重新检查';
      updateCounts();
    }
  });

  els.tabContent.addEventListener('click', function (event) {
    const filter = event.target.closest('[data-claim-filter]');
    if (filter) {
      state.claimFilter = filter.getAttribute('data-claim-filter');
      renderClaims();
      return;
    }
    const claim = event.target.closest('[data-claim]');
    if (claim) {
      const item = state.content.claims.find(function (c) { return c.id === claim.getAttribute('data-claim'); });
      if (item) YF.toast('证据 ' + (item.evidenceId || '无') + '：' + (EVIDENCE_LABEL[item.sourceType] || item.sourceType) + ' · 置信度 ' + item.confidence, item.status === 'UNVERIFIED' ? 'warn' : 'success');
      return;
    }
    const action = event.target.closest('[data-action="fix"]');
    if (action) fixForbidden();
  });

  els.productSelect.addEventListener('change', function () {
    load(els.productSelect.value);
  });

  document.getElementById('lint-btn').addEventListener('click', runLint);
  document.getElementById('regen-btn').addEventListener('click', regenerate);

  if (!YF_DATA.content[state.productId]) state.productId = 'p1';
  load(state.productId);
})();
