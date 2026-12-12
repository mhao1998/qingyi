/* 素材库与匹配：素材网格、检测、审批、need 匹配，状态写入 localStorage 供合格判定读取 */
(function () {
  const params = new URLSearchParams(window.location.search);
  const state = {
    productId: params.get('product') || YF_STORE.getActiveProductId() || 'p1',
    type: 'ALL',
    status: 'ALL',
    materials: [],
    needs: [],
    extra: [],
    loading: false
  };

  const els = {
    grid: document.getElementById('asset-grid'),
    needList: document.getElementById('need-list'),
    productSelect: document.getElementById('product-select'),
    typeChips: document.getElementById('type-chips'),
    statusFilter: document.getElementById('status-filter'),
    assetCount: document.getElementById('asset-count'),
    matchSub: document.getElementById('match-sub'),
    drawer: document.getElementById('drawer'),
    drawerBackdrop: document.getElementById('drawer-backdrop'),
    modal: document.getElementById('modal')
  };

  document.getElementById('detect-icon').innerHTML = YF.icon('scan-line', 15);
  document.getElementById('upload-icon').innerHTML = YF.icon('upload', 15);
  document.getElementById('filter-icon').innerHTML = YF.icon('filter', 16);
  document.getElementById('grid-icon').innerHTML = YF.icon('image', 16);
  document.getElementById('match-icon').innerHTML = YF.icon('list-checks', 16);
  document.getElementById('subgraph-icon').innerHTML = YF.icon('route', 16);
  document.getElementById('rematch-icon').innerHTML = YF.icon('refresh-cw', 14);

  const TYPES = ['主图', '场景图', '细节图', '卖点图', 'A+图', '短视频'];
  const RATIO = { '主图': '1:1', '场景图': '3:4', '细节图': '1:1', '卖点图': '1:1', 'A+图': '2.44:1', '短视频': '9:16' };

  function productsWithMaterials() {
    const ids = [];
    YF_DATA.materials.concat(state.extra).forEach(function (m) {
      if (ids.indexOf(m.productId) < 0) ids.push(m.productId);
    });
    return ids.map(function (id) { return YF_STORE.getProduct(id); }).filter(Boolean);
  }

  function renderProductSelect() {
    els.productSelect.innerHTML = productsWithMaterials().map(function (product) {
      return '<option value="' + product.id + '" ' + (product.id === state.productId ? 'selected' : '') + '>' +
        product.title + '（' + product.site + '）</option>';
    }).join('');
  }

  function renderTypeChips() {
    const counts = { ALL: state.materials.length };
    state.materials.forEach(function (m) { counts[m.type] = (counts[m.type] || 0) + 1; });
    const types = ['ALL'].concat(TYPES.filter(function (type) { return counts[type]; }));
    els.typeChips.innerHTML = types.map(function (type) {
      const label = type === 'ALL' ? '全部素材' : type;
      return '<button class="chip ' + (state.type === type ? 'is-active' : '') + '" type="button" data-type="' + type + '">' +
        label + '<span class="count">' + (counts[type] || 0) + '</span></button>';
    }).join('');
  }

  function statusClass(status) {
    if (status === '合格') return 'pass';
    if (status === '不合格') return 'fail';
    return 'pending';
  }

  function skeletonGrid() {
    els.grid.innerHTML = new Array(8).fill(0).map(function () {
      return '<div class="asset-card"><div class="asset-thumb skeleton"></div><div class="asset-body">' +
        '<div class="skeleton" style="height:14px;width:80%;margin-bottom:8px"></div>' +
        '<div class="skeleton" style="height:11px;width:55%"></div></div></div>';
    }).join('');
  }

  async function load() {
    state.loading = true;
    skeletonGrid();
    YF_STORE.setActiveProductId(state.productId);
    renderProductSelect();
    const fetched = await YF_API.fetchMaterials({ productId: state.productId });
    const extras = state.extra.filter(function (m) { return m.productId === state.productId; }).map(function (m) {
      return Object.assign({}, m, { effectiveStatus: YF_STORE.effectiveStatus(m) });
    });
    state.materials = fetched.concat(extras);
    state.needs = YF_API.buildNeeds(state.productId);
    state.loading = false;
    renderTypeChips();
    renderSubgraph();
    renderGrid();
    renderNeeds();
    updateStats();
  }

  function renderSubgraph() {
    const needs = state.needs;
    const recallTotal = needs.reduce(function (sum, need) { return sum + (need.recallCount || 0); }, 0);
    const below = needs.filter(function (need) {
      const best = need.candidates.length ? Math.max.apply(null, need.candidates.map(function (c) { return c.score; })) : 0;
      return need.status !== 'pass' && best < need.threshold;
    }).length;
    const fallback = needs.filter(function (need) { return need.status === 'fallback'; }).length;
    const steps = [
      { label: 'NEED ANALYSIS', metric: needs.length + ' 个', desc: '来自 Listing + 图片计划' },
      { label: 'HYBRID RECALL', metric: 'Top 20', desc: recallTotal + ' 条候选 · Dense + BM25' },
      { label: 'RERANK', metric: 'Top 5', desc: 'Cross-encoder 精排' },
      { label: 'THRESHOLD', metric: '0.75', desc: below + ' 个 need 低于阈值' },
      { label: 'FALLBACK', metric: fallback + ' 个', desc: 'AI 生成 / 模板 / 人工' }
    ];
    document.getElementById('subgraph-flow').innerHTML = steps.map(function (step) {
      return '<div class="sg-step"><div class="sg-card"><div class="sg-label">' + step.label + '</div>' +
        '<div class="sg-metric">' + step.metric + '</div><div class="sg-desc">' + step.desc + '</div></div></div>';
    }).join('');
    const status = document.getElementById('subgraph-status');
    status.textContent = fallback ? '兜底 ' + fallback + ' 个' : '全部命中';
    status.className = 'tag ' + (fallback ? 'amber' : 'jade');
  }

  function filteredMaterials() {
    return state.materials.filter(function (m) {
      if (state.type !== 'ALL' && m.type !== state.type) return false;
      if (state.status !== 'ALL' && m.effectiveStatus !== state.status) return false;
      return true;
    });
  }

  function renderGrid() {
    const rows = filteredMaterials();
    els.assetCount.textContent = '显示 ' + rows.length + ' / ' + state.materials.length + ' 个素材';
    const pending = state.materials.filter(function (m) { return m.effectiveStatus === '待审'; }).length;
    document.getElementById('grid-pending').textContent = '待审 ' + pending;
    if (!rows.length) {
      els.grid.innerHTML = '<div class="empty" style="grid-column:1/-1">' + YF.icon('image', 30) +
        '<strong>当前筛选下没有素材</strong><span>切换类型或状态后重试</span></div>';
      return;
    }
    els.grid.innerHTML = rows.map(function (material) {
      const cls = statusClass(material.effectiveStatus);
      const typeIcon = YF.MATERIAL_ICON[material.type] || 'image';
      const prov = material.provenance || {};
      const sourceLabel = YF.sourceLabel(prov.sourceType);
      return '<article class="asset-card" data-asset="' + material.id + '">' +
        '<div class="asset-thumb tone-' + material.tone + '">' +
          '<span class="type-tag">' + material.type + '</span>' +
          '<span class="spec-tag">' + material.spec + ' · ' + material.ratio + '</span>' +
          YF.icon(typeIcon, 42) +
        '</div>' +
        '<div class="asset-body">' +
          '<div class="asset-title">' + YF.esc(material.title) + '</div>' +
          '<div class="asset-meta"><span class="asset-status ' + cls + '"><span class="status-dot"></span>' + material.effectiveStatus + '</span>' +
          '<span class="source-badge ' + (prov.verified ? 'verified' : 'unverified') + '">' +
          YF.icon(prov.verified ? 'check' : 'alert-triangle', 10) + YF.esc(sourceLabel) + (prov.verified ? ' · 已核验' : ' · 待核验') +
          '</span></div>' +
        '</div></article>';
    }).join('');
  }

  function needStatusLabel(status) {
    if (status === 'pass') return '合格';
    if (status === 'fallback') return '兜底待审';
    if (status === 'fail') return '不合格';
    return '待确认';
  }

  function needStatusClass(status) {
    if (status === 'pass') return 'jade';
    if (status === 'fallback') return 'orange';
    if (status === 'fail') return 'red';
    return 'amber';
  }

  function renderNeeds() {
    const product = YF_STORE.getProduct(state.productId);
    els.matchSub.textContent = (product ? product.title : '') + ' · Top20 召回 · Top5 精排 · 0.75 阈值 · 兜底';
    if (!state.needs.length) {
      els.needList.innerHTML = '<div class="empty">' + YF.icon('list-checks', 30) +
        '<strong>还没有匹配任务</strong><span>先上传素材或从选品池发起准入</span></div>';
      return;
    }
    els.needList.innerHTML = state.needs.map(function (need) {
      const best = need.candidates.length
        ? Math.max.apply(null, need.candidates.map(function (c) { return c.score; }))
        : 0;
      const assets = need.assets.length
        ? need.assets.map(function (asset) {
          const cls = statusClass(asset.effectiveStatus);
          return '<span class="mini-asset" data-mini="' + asset.id + '">' +
            YF.materialThumb(asset) + '<span>' + YF.esc(asset.title) + '</span>' +
            '<span class="asset-status ' + cls + '"><span class="status-dot"></span></span></span>';
        }).join('')
        : '<span class="hint">暂无匹配素材，需要补拍或生成</span>';

      const candidates = need.candidates.length
        ? '<div class="candidate-list hidden" data-candidates="' + need.id + '">' +
          need.candidates.map(function (candidate) {
            return '<div class="candidate-row ' + (candidate.score < need.threshold ? 'is-below' : '') + '">' +
              '<span class="candidate-name">' + YF.esc(candidate.title) + '</span>' +
              '<span class="candidate-score">' + candidate.score.toFixed(2) + '</span>' +
              '<span class="candidate-bar"><span style="width:' + Math.round(candidate.score * 100) + '%"></span></span>' +
              '<span class="kw-meta">D ' + candidate.dense.toFixed(2) + ' · S ' + candidate.sparse.toFixed(2) + '</span>' +
              '</div>';
          }).join('') + '</div>'
        : '';

      const fallback = need.status === 'fallback'
        ? '<div class="fallback-box"><span style="color:var(--amber);margin-top:1px">' + YF.icon('alert-triangle', 16) + '</span>' +
          '<div class="fb-main"><strong>最佳候选低于 0.75，已走兜底</strong>' +
          '<p>' + YF.esc(need.fallbackReason || '已生成兜底素材，需人工核验') + '</p>' +
          '<div class="row-actions"><button class="link-btn" type="button" data-need-retry="' + need.id + '">重新匹配</button>' +
          '<button class="link-btn" type="button" data-need-manual="' + need.id + '">转人工拍摄</button></div></div></div>'
        : '';

      return '<div class="need-card">' +
        '<div class="need-head"><div><div class="need-title">' + YF.esc(need.label) + '</div>' +
          '<div class="need-spec">' + YF.esc(need.spec) + ' · 召回 ' + need.recallCount + ' → Top ' + need.candidates.length + '</div></div>' +
          '<div style="text-align:right"><span class="tag ' + needStatusClass(need.status) + '">' + needStatusLabel(need.status) + '</span>' +
          '<div class="hint" style="margin-top:4px">Top1 <span class="match-score">' + best.toFixed(2) + '</span> · 阈值 ' + need.threshold + '</div>' +
          (need.retryAt ? '<div class="hint">重试于 ' + need.retryAt + '</div>' : '') + '</div></div>' +
        '<div class="need-assets">' + assets + '</div>' + candidates + fallback +
        '<div class="row-actions" style="margin-top:8px;flex-wrap:wrap;gap:6px">' +
          (need.candidates.length ? '<button class="link-btn" type="button" data-need-candidates="' + need.id + '">候选 Top' + need.candidates.length + '</button>' : '') +
          '<button class="link-btn" type="button" data-need-retry="' + need.id + '">重做该 need</button>' +
          (need.status !== 'pass' ? '<button class="link-btn" type="button" data-need-approve="' + need.id + '">确认该组合格</button>' : '') +
          '<button class="link-btn" type="button" data-need-view="' + need.id + '">查看素材</button>' +
        '</div></div>';
    }).join('');
  }

  function updateStats() {
    const total = state.materials.length;
    const pending = state.materials.filter(function (m) { return m.effectiveStatus === '待审'; }).length;
    const passed = state.materials.filter(function (m) { return m.effectiveStatus === '合格'; }).length;
    const needsPassed = state.needs.filter(function (n) { return n.status === 'pass'; }).length;
    const product = YF_STORE.getProduct(state.productId);
    document.getElementById('stat-total').innerHTML = total + '<small>个</small>';
    document.getElementById('stat-product').textContent = product ? product.title : '—';
    document.getElementById('stat-pending').innerHTML = pending + '<small>个</small>';
    document.getElementById('stat-rate').innerHTML = (total ? Math.round((passed / total) * 100) : 0) + '<small>%</small>';
    const fallbackCount = state.needs.filter(function (n) { return n.status === 'fallback'; }).length;
    document.getElementById('stat-needs').innerHTML = needsPassed + '/' + state.needs.length + '<small>组</small>';
    document.getElementById('stat-needs-meta').textContent = needsPassed === state.needs.length
      ? '全部 need 已满足，可进入合格判定'
      : (state.needs.length - needsPassed) + ' 组待补' + (fallbackCount ? ' · ' + fallbackCount + ' 组兜底' : '');
  }

  function openAssetDrawer(assetId) {
    const material = state.materials.find(function (m) { return m.id === assetId; });
    if (!material) return;
    const expected = RATIO[material.type];
    const dims = material.spec.split('×').map(Number);
    const sizePass = material.type === 'A+图'
      ? (dims[0] || 0) >= 1464
      : material.type === '短视频'
        ? (dims[1] || 0) >= 1920
        : (dims[0] || 0) >= 1000 && (dims[1] || 0) >= 1000;
    const checks = [
      ['尺寸符合平台规范', sizePass, material.spec],
      ['比例符合 ' + expected, material.ratio === expected, material.ratio],
      ['文字占比 ≤ 20%', material.textRatio <= 20, material.textRatio + '%'],
      ['来源可追溯', true, material.source]
    ];
    const cls = statusClass(material.effectiveStatus);
    const prov = material.provenance || {
      sourceType: 'LOCAL_UPLOAD', sourceRef: 'local://materials/' + material.id,
      license: '待补充授权', hash: '—', capturedAt: material.updated, verified: false
    };
    els.drawer.innerHTML = `
      <div class="drawer-head">
        <div><h2>${YF.esc(material.title)}</h2><div class="sub">${material.type} · ${material.spec} · 更新于 ${material.updated}</div></div>
        <button class="icon-btn" type="button" data-drawer="close">${YF.icon('x', 16)}</button>
      </div>
      <div class="drawer-body">
        <div class="asset-preview tone-${material.tone}">${YF.icon(YF.MATERIAL_ICON[material.type] || 'image', 74)}</div>
        <div class="drawer-section">
          <h3>素材信息</h3>
          <div class="kv-grid">
            <div class="kv"><small>类型</small><strong>${material.type}</strong></div>
            <div class="kv"><small>尺寸 / 比例</small><strong>${material.spec} · ${material.ratio}</strong></div>
            <div class="kv"><small>文字占比</small><strong>${material.textRatio}%</strong></div>
            <div class="kv"><small>来源</small><strong>${YF.esc(YF.sourceLabel(prov.sourceType))}</strong></div>
            <div class="kv"><small>检测分</small><strong>${material.score}</strong></div>
            <div class="kv"><small>当前状态</small><strong><span class="tag ${YF.tagClass(material.effectiveStatus)}">${material.effectiveStatus}</span></strong></div>
          </div>
        </div>
        <div class="drawer-section">
          <h3>来源与凭证</h3>
          <div class="provenance-row"><span class="p-label">来源类型</span><span class="p-value">${YF.esc(YF.sourceLabel(prov.sourceType))}</span></div>
          <div class="provenance-row"><span class="p-label">来源引用</span><span class="p-value">${YF.esc(prov.sourceRef)}</span></div>
          <div class="provenance-row"><span class="p-label">授权 / 许可</span><span class="p-value">${YF.esc(prov.license)}</span></div>
          <div class="provenance-row"><span class="p-label">内容哈希</span><span class="p-value">${YF.esc(prov.hash)}</span></div>
          <div class="provenance-row"><span class="p-label">登记时间</span><span class="p-value">${YF.esc(prov.capturedAt)}</span></div>
          <div class="provenance-row"><span class="p-label">人工核验</span><span class="p-value"><span class="tag ${prov.verified ? 'jade' : 'amber'}">${prov.verified ? '已核验' : '待核验'}</span></span></div>
          ${prov.verified ? '' : '<p class="hint" style="margin-top:8px">未核验素材（尤其是 AI 生成）不能进入最终内容包，需人工确认来源与授权。</p>'}
        </div>
        <div class="drawer-section">
          <h3>检测项</h3>
          ${checks.map(function (check) {
            return '<div class="rule-row"><span class="left"><span class="check-icon ' + (check[1] ? 'pass' : 'fail') + '">' +
              YF.icon(check[1] ? 'check' : 'x', 11) + '</span>' + check[0] + '</span>' +
              '<span class="mono" style="font-size:11px">' + check[2] + '</span></div>';
          }).join('')}
        </div>
        <div class="drawer-section">
          <h3>说明</h3>
          <p class="hint">演示环境只做静态规则检测。正式版将接入图像质检、版权库与 AI 生成溯源；审核结果会实时影响合格判定第二关。</p>
        </div>
      </div>
      <div class="drawer-foot">
        <button class="btn btn-danger" type="button" data-drawer="reject" data-id="${material.id}">标记不合格</button>
        <button class="btn btn-primary" type="button" data-drawer="approve" data-id="${material.id}">确认合格</button>
      </div>`;
    els.drawer.classList.add('is-open');
    els.drawerBackdrop.classList.add('is-open');
  }

  function closeDrawer() {
    els.drawer.classList.remove('is-open');
    els.drawerBackdrop.classList.remove('is-open');
  }

  function setStatus(materialId, status) {
    YF_STORE.setAssetStatus(materialId, status);
    closeDrawer();
    load();
    YF.toast(status === '合格' ? '素材已确认合格，已同步到合格判定' : '素材已标记不合格，需重新补素材');
  }

  function approveNeed(needId) {
    const need = state.needs.find(function (n) { return n.id === needId; });
    if (!need) return;
    const candidates = need.assets.filter(function (asset) { return asset.effectiveStatus !== '合格'; });
    const passable = candidates.filter(function (asset) { return asset.textRatio <= 20; })
      .sort(function (a, b) { return b.score - a.score; })[0];
    if (!passable) {
      YF.toast('该 need 没有可确认的素材，请先补拍或重新生成', 'warn');
      return;
    }
    YF_STORE.setAssetStatus(passable.id, '合格');
    load();
    YF.toast('已确认「' + passable.title + '」合格');
  }

  async function retryNeed(needId) {
    const button = els.needList.querySelector('[data-need-retry="' + needId + '"]');
    if (button) {
      button.disabled = true;
      button.textContent = '重跑中…';
    }
    const updated = await YF_API.regenerateNeed(state.productId, needId);
    const index = state.needs.findIndex(function (need) { return need.id === needId; });
    if (index >= 0) state.needs[index] = updated;
    renderSubgraph();
    renderNeeds();
    updateStats();
    YF.toast(updated.status === 'fallback'
      ? '重试完成：仍低于 0.75，继续使用兜底图'
      : '已重跑该 need，其他 need 不受影响', updated.status === 'fallback' ? 'warn' : 'success');
  }

  function batchDetect() {
    const button = document.getElementById('detect-btn');
    const pending = state.materials.filter(function (m) { return m.effectiveStatus === '待审'; });
    if (!pending.length) {
      YF.toast('当前没有待审素材', 'warn');
      return;
    }
    button.disabled = true;
    const previous = button.innerHTML;
    button.innerHTML = YF.icon('refresh-cw', 15, 'spin') + '检测中…';
    setTimeout(function () {
      let passed = 0;
      let hold = 0;
      pending.forEach(function (material) {
        if (material.textRatio <= 20 && material.score >= 80) {
          YF_STORE.setAssetStatus(material.id, '合格');
          passed += 1;
        } else {
          hold += 1;
        }
      });
      button.disabled = false;
      button.innerHTML = previous;
      load();
      YF.toast('检测完成：' + passed + ' 个合格' + (hold ? '，' + hold + ' 个需人工修改' : ''), hold ? 'warn' : 'success');
    }, 800);
  }

  function approveAllNeeds() {
    const pending = state.materials.filter(function (m) { return m.effectiveStatus !== '合格'; });
    if (!pending.length) {
      YF.toast('当前素材已全部合格');
      return;
    }
    let approved = 0;
    let blocked = 0;
    pending.forEach(function (material) {
      if (material.textRatio <= 20) {
        YF_STORE.setAssetStatus(material.id, '合格');
        approved += 1;
      } else {
        blocked += 1;
      }
    });
    load();
    YF.toast('已确认 ' + approved + ' 个素材合格' + (blocked ? '，' + blocked + ' 个文字占比超标未通过' : ''), blocked ? 'warn' : 'success');
  }

  function openUploadModal() {
    els.modal.className = 'modal-backdrop is-open';
    els.modal.innerHTML = `
      <div class="modal" role="dialog" aria-modal="true">
        <div class="modal-head"><h2>上传素材</h2><button class="icon-btn" type="button" data-modal="close">${YF.icon('x', 16)}</button></div>
        <div class="modal-body">
          <div class="form-grid">
            <div class="field"><label>素材类型</label>
              <select class="select" id="upload-type">${TYPES.map(function (t) { return '<option value="' + t + '">' + t + '</option>'; }).join('')}</select>
            </div>
            <div class="field"><label>来源</label>
              <select class="select" id="upload-source"><option>供应商提供</option><option>AI 生成</option><option>知虾采集</option></select>
            </div>
            <div class="field full"><label>素材名称</label>
              <input class="input" id="upload-name" placeholder="例如 收纳箱客厅场景图" />
            </div>
            <div class="field full"><label>选择文件</label>
              <input class="input" id="upload-file" type="file" accept="image/*,video/*" />
              <span class="hint">演示模式不会真正上传文件，仅生成一条待审素材记录。</span>
            </div>
          </div>
        </div>
        <div class="modal-foot">
          <button class="btn" type="button" data-modal="close">取消</button>
          <button class="btn btn-accent" type="button" id="upload-submit">${YF.icon('upload', 15)}提交待审</button>
        </div>
      </div>`;
  }

  function closeModal() {
    els.modal.className = 'modal-backdrop';
    els.modal.innerHTML = '';
  }

  function submitUpload() {
    const type = document.getElementById('upload-type').value;
    const source = document.getElementById('upload-source').value;
    const name = document.getElementById('upload-name').value.trim();
    const fileInput = document.getElementById('upload-file');
    const fileName = fileInput && fileInput.files && fileInput.files[0] ? fileInput.files[0].name : (name || type) + '.jpg';
    const material = {
      id: 'mx' + Date.now(),
      productId: state.productId,
      type: type,
      title: name || ('本地上传 · ' + type),
      spec: type === '短视频' ? '1080×1920' : type === 'A+图' ? '1464×600' : '1200×1200',
      ratio: RATIO[type],
      textRatio: type === '卖点图' ? 15 : 0,
      source: source,
      status: '待审',
      score: 72,
      tone: 'paper',
      updated: '刚刚',
      provenance: {
        sourceType: source === 'AI 生成' ? 'AI_GENERATED' : source === '知虾采集' ? 'SHOPEE_LISTING' : 'LOCAL_UPLOAD',
        sourceRef: 'local://uploads/' + fileName,
        license: source === 'AI 生成' ? '内部生成，需人工核验' : '内部上传，待补充授权凭证',
        hash: 'sha256:pending…' + String(Date.now()).slice(-6),
        capturedAt: '刚刚',
        verified: source !== 'AI 生成'
      }
    };
    state.extra.push(material);
    closeModal();
    load();
    YF.toast('素材已上传，进入待审队列');
  }

  async function rematch() {
    const button = document.getElementById('rematch-btn');
    button.disabled = true;
    const previous = button.innerHTML;
    button.innerHTML = YF.icon('refresh-cw', 14, 'spin') + '匹配中…';
    state.needs = await YF_API.matchMaterials(state.productId);
    button.disabled = false;
    button.innerHTML = previous;
    renderNeeds();
    updateStats();
    const passed = state.needs.filter(function (n) { return n.status === 'pass'; }).length;
    YF.toast('匹配完成：' + passed + '/' + state.needs.length + ' 组 need 已通过');
  }

  // ---------- 事件 ----------
  els.productSelect.addEventListener('change', function () {
    state.productId = els.productSelect.value;
    state.type = 'ALL';
    state.status = 'ALL';
    els.statusFilter.value = 'ALL';
    load();
  });

  els.typeChips.addEventListener('click', function (event) {
    const chip = event.target.closest('[data-type]');
    if (!chip) return;
    state.type = chip.getAttribute('data-type');
    renderTypeChips();
    renderGrid();
  });

  els.statusFilter.addEventListener('change', function () {
    state.status = els.statusFilter.value;
    renderGrid();
  });

  els.grid.addEventListener('click', function (event) {
    const card = event.target.closest('[data-asset]');
    if (card) openAssetDrawer(card.getAttribute('data-asset'));
  });

  els.needList.addEventListener('click', function (event) {
    const candidates = event.target.closest('[data-need-candidates]');
    if (candidates) {
      const needId = candidates.getAttribute('data-need-candidates');
      const list = els.needList.querySelector('[data-candidates="' + needId + '"]');
      if (list) {
        list.classList.toggle('hidden');
        candidates.textContent = list.classList.contains('hidden') ? '候选 Top' + list.children.length : '收起候选';
      }
      return;
    }
    const retry = event.target.closest('[data-need-retry]');
    if (retry) { retryNeed(retry.getAttribute('data-need-retry')); return; }
    const manual = event.target.closest('[data-need-manual]');
    if (manual) {
      YF.toast('已创建人工拍摄任务（演示）：need ' + manual.getAttribute('data-need-manual'));
      return;
    }
    const approve = event.target.closest('[data-need-approve]');
    if (approve) { approveNeed(approve.getAttribute('data-need-approve')); return; }
    const view = event.target.closest('[data-need-view]');
    if (view) {
      const need = state.needs.find(function (n) { return n.id === view.getAttribute('data-need-view'); });
      if (need && need.assets.length) openAssetDrawer(need.assets[0].id);
      else YF.toast('该 need 暂无素材', 'warn');
      return;
    }
    const mini = event.target.closest('[data-mini]');
    if (mini) openAssetDrawer(mini.getAttribute('data-mini'));
  });

  els.drawerBackdrop.addEventListener('click', closeDrawer);
  els.drawer.addEventListener('click', function (event) {
    if (event.target.closest('[data-drawer="close"]')) { closeDrawer(); return; }
    const approve = event.target.closest('[data-drawer="approve"]');
    if (approve) { setStatus(approve.getAttribute('data-id'), '合格'); return; }
    const reject = event.target.closest('[data-drawer="reject"]');
    if (reject) setStatus(reject.getAttribute('data-id'), '不合格');
  });

  document.getElementById('detect-btn').addEventListener('click', batchDetect);
  document.getElementById('need-approve-all').addEventListener('click', approveAllNeeds);
  document.getElementById('rematch-btn').addEventListener('click', rematch);
  document.getElementById('upload-btn').addEventListener('click', openUploadModal);

  els.modal.addEventListener('click', function (event) {
    if (event.target === els.modal) { closeModal(); return; }
    if (event.target.closest('[data-modal="close"]')) { closeModal(); return; }
    if (event.target.closest('#upload-submit')) submitUpload();
  });

  document.addEventListener('keydown', function (event) {
    if (event.key !== 'Escape') return;
    closeDrawer();
    closeModal();
  });

  const hasMaterials = function (productId) {
    return YF_DATA.materials.some(function (m) { return m.productId === productId; }) ||
      state.extra.some(function (m) { return m.productId === productId; });
  };
  if (!YF_STORE.getProduct(state.productId) || !hasMaterials(state.productId)) {
    const first = productsWithMaterials()[0];
    state.productId = first ? first.id : 'p1';
    setTimeout(function () { YF.toast('该商品还没有素材，已切换到有素材的商品', 'warn'); }, 240);
  }
  load();
})();
