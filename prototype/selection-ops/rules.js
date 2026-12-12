/* 平台规则库：规则包、规则明细、规则到关卡的映射、命中记录 */
(function () {
  const state = { activeKey: 'amazon_us', type: 'ALL', keyword: '' };

  const TYPE = {
    max_length: { label: '字符上限', tag: 'blue' },
    max_bytes: { label: '字节上限', tag: 'blue' },
    count: { label: '数量', tag: 'jade' },
    forbidden: { label: '禁用词', tag: 'red' },
    image: { label: '图片规范', tag: 'blue' },
    gating: { label: '类目门槛', tag: 'amber' },
    disclosure: { label: '披露要求', tag: '' }
  };

  const MAPPING = [
    { types: 'max_length / max_bytes / count', stage: '上架合规 · 第 3 关', skill: 'listing_lint', level: 'ERROR' },
    { types: 'forbidden', stage: '上架合规 · 第 3 关', skill: 'listing_lint / platform_compliance', level: 'ERROR' },
    { types: 'image', stage: '素材合格 · 第 2 关', skill: 'image_plan / 素材检测', level: 'ERROR' },
    { types: 'gating / 认证', stage: '选品准入 + 上架合规', skill: 'product_strategy / platform_compliance', level: 'ERROR' },
    { types: 'disclosure', stage: 'G4 人工终审', skill: 'platform_compliance', level: 'WARNING' },
    { types: 'IP / 商标 / 专利', stage: '合规 · IP 初筛', skill: 'ip_screening', level: 'ERROR / WARNING' }
  ];

  document.getElementById('export-icon').innerHTML = YF.icon('download', 15);
  document.getElementById('refresh-icon').innerHTML = YF.icon('refresh-cw', 15);
  document.getElementById('search-icon').innerHTML = YF.icon('search', 15);

  function activePack() {
    return YF_DATA.rulePacks.find(function (pack) { return pack.key === state.activeKey; }) || YF_DATA.rulePacks[0];
  }

  function renderStats() {
    const packs = YF_DATA.rulePacks;
    const active = packs.filter(function (pack) { return pack.status === 'active'; });
    const pending = packs.filter(function (pack) { return pack.status !== 'active'; });
    const ruleCount = active.reduce(function (sum, pack) { return sum + pack.rules.length; }, 0);
    const latest = active.map(function (pack) { return pack.verifiedAt; }).sort().pop() || '—';
    document.getElementById('stat-packs').innerHTML = active.length + '<small>个</small>';
    document.getElementById('stat-packs-meta').textContent = '共 ' + packs.length + ' 个平台/站点，含 ' + pending.length + ' 个待接入';
    document.getElementById('stat-rules').innerHTML = ruleCount + '<small>条</small>';
    document.getElementById('stat-verified').textContent = latest;
    document.getElementById('stat-pending').innerHTML = pending.length + '<small>个</small>';
  }

  function renderPacks() {
    document.getElementById('pack-grid').innerHTML = YF_DATA.rulePacks.map(function (pack) {
      const pending = pack.status !== 'active';
      return '<button class="pack-card ' + (pack.key === state.activeKey ? 'is-active' : '') + (pending ? ' is-pending' : '') + '" type="button" data-pack="' + pack.key + '">' +
        '<div class="pack-head"><strong>' + pack.label + '</strong>' +
        '<span class="tag ' + (pending ? 'amber' : 'jade') + '">' + (pending ? '待接入' : 'v' + pack.version) + '</span></div>' +
        '<div class="pack-meta">' + pack.platform + ' · ' + pack.site + ' · ' + (pending ? '0' : pack.rules.length) + ' 条规则</div>' +
        '<div class="pack-foot">校验 ' + pack.verifiedAt + ' · ' + YF.esc(pack.source) + '</div></button>';
    }).join('');
  }

  function renderTypeChips() {
    const pack = activePack();
    const counts = { ALL: pack.rules.length };
    pack.rules.forEach(function (rule) { counts[rule.type] = (counts[rule.type] || 0) + 1; });
    const types = ['ALL'].concat(Object.keys(counts).filter(function (key) { return key !== 'ALL'; }));
    document.getElementById('type-chips').innerHTML = types.map(function (type) {
      const label = type === 'ALL' ? '全部规则' : (TYPE[type] ? TYPE[type].label : type);
      return '<button class="chip ' + (state.type === type ? 'is-active' : '') + '" type="button" data-type="' + type + '">' +
        label + '<span class="count">' + counts[type] + '</span></button>';
    }).join('');
  }

  function filteredRules() {
    const pack = activePack();
    const keyword = state.keyword.toLowerCase();
    return pack.rules.filter(function (rule) {
      if (state.type !== 'ALL' && rule.type !== state.type) return false;
      if (!keyword) return true;
      return (rule.id + ' ' + rule.statement + ' ' + rule.value).toLowerCase().indexOf(keyword) >= 0;
    });
  }

  function renderRules() {
    const pack = activePack();
    document.getElementById('active-pack-title').textContent = pack.label + ' · 规则明细';
    document.getElementById('active-pack-meta').textContent =
      pack.platform + ' / ' + pack.site + ' · v' + pack.version + ' · ' + pack.source + ' · 校验 ' + pack.verifiedAt;
    const rows = filteredRules();
    document.getElementById('rule-count').textContent = '显示 ' + rows.length + ' / ' + pack.rules.length + ' 条';
    if (!pack.rules.length) {
      document.getElementById('rule-rows').innerHTML = '<tr><td colspan="6"><div class="empty">' + YF.icon('shield-alert', 30) +
        '<strong>' + pack.label + ' 规则包待接入</strong><span>需要从官方文档 / 知虾整理标题、禁词、图片、类目门槛后导入</span>' +
        '<div style="margin-top:12px"><button class="btn btn-sm" type="button" data-action="import">登记采集任务</button></div></div></td></tr>';
      return;
    }
    if (!rows.length) {
      document.getElementById('rule-rows').innerHTML = '<tr><td colspan="6"><div class="empty">' + YF.icon('search', 28) +
        '<strong>没有匹配规则</strong><span>调整类型或关键词后重试</span></div></td></tr>';
      return;
    }
    document.getElementById('rule-rows').innerHTML = rows.map(function (rule) {
      const type = TYPE[rule.type] || { label: rule.type, tag: '' };
      return '<tr><td><span class="mono-id" style="font-size:10.5px">' + YF.esc(rule.id) + '</span></td>' +
        '<td><span class="tag ' + type.tag + '">' + type.label + '</span></td>' +
        '<td><span class="mono" style="font-size:11px">' + YF.esc(rule.value) + '</span></td>' +
        '<td style="max-width:360px">' + YF.esc(rule.statement) + '</td>' +
        '<td>' + rule.verifiedAt + '</td><td>v' + rule.version + '</td></tr>';
    }).join('');
  }

  function renderMapping() {
    document.getElementById('mapping').innerHTML = MAPPING.map(function (item) {
      return '<tr><td><span class="tag">' + YF.esc(item.types) + '</span></td>' +
        '<td>' + YF.esc(item.stage) + '</td>' +
        '<td><span class="mono" style="font-size:10.5px">' + YF.esc(item.skill) + '</span></td>' +
        '<td><span class="tag ' + (item.level.indexOf('ERROR') >= 0 ? 'red' : 'amber') + '">' + item.level + '</span></td></tr>';
    }).join('');
  }

  function renderHits() {
    document.getElementById('hit-rows').innerHTML = YF_DATA.ruleHits.map(function (hit) {
      return '<tr><td><strong style="font-size:12px">' + YF.esc(hit.product) + '</strong><div class="mono-id">' + hit.productId + '</div></td>' +
        '<td><div>' + YF.esc(hit.rule) + '</div><div class="mono-id">' + YF.esc(hit.ruleId) + '</div></td>' +
        '<td><span class="tag ' + (hit.result === 'PASS' ? 'jade' : 'red') + '">' + hit.result + '</span><div class="hint">' + YF.esc(hit.detail) + '</div></td>' +
        '<td>' + YF.esc(hit.stage) + '</td><td>' + hit.at + '</td>' +
        '<td><a class="link-btn" href="qualification.html?product=' + hit.productId + '">查看判定</a></td></tr>';
    }).join('');
  }

  function renderAll() {
    renderStats();
    renderPacks();
    renderTypeChips();
    renderRules();
  }

  function exportRules() {
    const pack = activePack();
    if (!pack.rules.length) {
      YF.toast('待接入规则包暂无可导出规则', 'warn');
      return;
    }
    const header = ['rule_id', 'type', 'value', 'statement', 'verified_at', 'version'];
    const lines = [header.join(',')].concat(pack.rules.map(function (rule) {
      return [rule.id, rule.type, '"' + rule.value.replace(/"/g, '""') + '"',
        '"' + rule.statement.replace(/"/g, '""') + '"', rule.verifiedAt, rule.version].join(',');
    }));
    const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = 'yf-rules-' + pack.key + '.csv';
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
    YF.toast('已导出 ' + pack.rules.length + ' 条规则');
  }

  // ---------- 事件 ----------
  document.getElementById('pack-grid').addEventListener('click', function (event) {
    const card = event.target.closest('[data-pack]');
    if (!card) return;
    state.activeKey = card.getAttribute('data-pack');
    state.type = 'ALL';
    state.keyword = '';
    document.getElementById('rule-search').value = '';
    renderAll();
  });

  document.getElementById('type-chips').addEventListener('click', function (event) {
    const chip = event.target.closest('[data-type]');
    if (!chip) return;
    state.type = chip.getAttribute('data-type');
    renderTypeChips();
    renderRules();
  });

  let searchTimer = null;
  document.getElementById('rule-search').addEventListener('input', function (event) {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () {
      state.keyword = event.target.value.trim();
      renderRules();
    }, 200);
  });

  document.getElementById('rule-rows').addEventListener('click', function (event) {
    if (event.target.closest('[data-action="import"]')) {
      YF.toast('已创建 Shopee SG 规则采集任务（演示）', 'warn');
    }
  });

  document.getElementById('export-btn').addEventListener('click', exportRules);
  document.getElementById('refresh-btn').addEventListener('click', function () {
    const button = this;
    button.disabled = true;
    const previous = button.innerHTML;
    button.innerHTML = YF.icon('refresh-cw', 15, 'spin') + '刷新中…';
    setTimeout(function () {
      renderAll();
      button.disabled = false;
      button.innerHTML = previous;
      YF.toast('规则包已刷新（演示）');
    }, 620);
  });

  renderAll();
  renderMapping();
  renderHits();
})();
