/* 合格判定中心：队列 + 三关判定 + 检测/通过/驳回 + 跨页状态读取 */
(function () {
  const state = {
    queue: [],
    details: {},
    activeId: null,
    modalKind: null
  };

  const els = {
    queue: document.getElementById('queue-list'),
    detail: document.getElementById('qual-detail'),
    modal: document.getElementById('modal')
  };

  document.getElementById('export-icon').innerHTML = YF.icon('download', 15);
  document.getElementById('refresh-icon').innerHTML = YF.icon('refresh-cw', 15);
  document.getElementById('queue-icon').innerHTML = YF.icon('list-checks', 16);

  function stageLabel(status) {
    return status === 'pass' ? '通过' : status === 'fail' ? '阻断' : '待补';
  }

  function stageTagClass(status) {
    return status === 'pass' ? 'jade' : status === 'fail' ? 'red' : 'amber';
  }

  function overallLabel(detail) {
    if (detail.decision && detail.decision.status === 'approved') return '已通过';
    if (detail.decision && detail.decision.status === 'rejected') return '已驳回';
    if (detail.overall === 'pass') return '可上架';
    if (detail.overall === 'fail') return '不合格';
    return '待补';
  }

  function load() {
    const entries = YF_STORE.getQueue();
    state.queue = entries.map(function (entry) {
      const product = YF_STORE.getProduct(entry.productId);
      return product ? { entry: entry, product: product } : null;
    }).filter(Boolean);
    state.details = {};
    state.queue.forEach(function (item) {
      state.details[item.product.id] = YF_API.computeQualification(item.product.id);
    });

    const params = new URLSearchParams(window.location.search);
    const requested = params.get('product');
    if (requested && !state.details[requested]) {
      const product = YF_STORE.getProduct(requested);
      if (product) {
        state.queue.unshift({
          entry: { productId: requested, at: '从外部链接进入', source: '深链' },
          product: product
        });
        state.details[requested] = YF_API.computeQualification(requested);
      }
    }
    const preferred = requested || YF_STORE.getActiveProductId();
    if (!state.activeId || !state.details[state.activeId]) {
      state.activeId = state.details[preferred] ? preferred : (state.queue[0] ? state.queue[0].product.id : null);
    }
    renderQueue();
    renderDetail();
    updateStats();
  }

  function updateStats() {
    const total = state.queue.length;
    const pending = state.queue.filter(function (item) {
      return !state.details[item.product.id].decision;
    }).length;
    const fail = state.queue.filter(function (item) {
      const detail = state.details[item.product.id];
      if (detail.decision) return detail.decision.status === 'rejected';
      return detail.overall === 'fail';
    }).length;
    const pass = state.queue.filter(function (item) {
      const detail = state.details[item.product.id];
      return detail.decision && detail.decision.status === 'approved';
    }).length;
    document.getElementById('stat-total').innerHTML = total + '<small>个</small>';
    document.getElementById('stat-pending').innerHTML = pending + '<small>个</small>';
    document.getElementById('stat-fail').innerHTML = fail + '<small>个</small>';
    document.getElementById('stat-pass').innerHTML = pass + '<small>个</small>';
    document.getElementById('queue-count').textContent = total + ' 个';
  }

  function renderQueue() {
    if (!state.queue.length) {
      els.queue.innerHTML = '<div class="empty">' + YF.icon('list-checks', 28) +
        '<strong>队列为空</strong><span>从选品采集池发起准入后，商品会出现在这里</span></div>';
      return;
    }
    els.queue.innerHTML = state.queue.map(function (item) {
      const detail = state.details[item.product.id];
      const dots = detail.stages.map(function (stage) {
        return '<span class="dot ' + stage.status + '"></span>';
      }).join('');
      const passedStages = detail.stages.filter(function (s) { return s.status === 'pass'; }).length;
      return '<button class="queue-item ' + (item.product.id === state.activeId ? 'is-active' : '') + '" type="button" data-id="' + item.product.id + '">' +
        YF.productThumb(item.product) +
        '<span class="q-main"><strong>' + YF.esc(item.product.title) + '</strong>' +
        '<small>' + item.product.site + ' · ' + item.product.category + ' · ' + overallLabel(detail) + '</small></span>' +
        '<span class="q-stage"><span class="stage-dots">' + dots + '</span><span>' + passedStages + '/3</span></span>' +
        '</button>';
    }).join('');
  }

  function renderDetail() {
    const detail = state.details[state.activeId];
    if (!detail) {
      els.detail.innerHTML = '<div class="empty">' + YF.icon('shield-check', 32) +
        '<strong>选择一个商品查看判定</strong><span>左侧队列展示所有已提交准入的商品</span></div>';
      return;
    }
    const product = detail.product;
    const decision = detail.decision;
    const item = state.queue.find(function (q) { return q.product.id === product.id; });
    const canApprove = !decision && detail.overall === 'pass';

    let verdictClass = 'is-pending';
    let verdictTitle = '待补 ' + detail.pendingCount + ' 项';
    let verdictDesc = '完成素材或合规补充后重新检测';
    if (decision && decision.status === 'approved') {
      verdictClass = 'is-pass';
      verdictTitle = '已通过，可上架';
      verdictDesc = '人工确认：' + decision.reason;
    } else if (decision && decision.status === 'rejected') {
      verdictClass = 'is-fail';
      verdictTitle = '已驳回';
      verdictDesc = '驳回原因：' + decision.reason;
    } else if (detail.overall === 'pass') {
      verdictClass = 'is-pass';
      verdictTitle = '三关全部通过';
      verdictDesc = '可以确认合格并进入上架流程';
    } else if (detail.overall === 'fail') {
      verdictClass = 'is-fail';
      verdictTitle = '存在 ' + detail.failCount + ' 个阻断项';
      verdictDesc = '按检查项修改后重新检测';
    }

    const stagesHtml = detail.stages.map(function (stage) {
      const checks = stage.checks.map(function (check) {
        const iconName = check.status === 'pass' ? 'check' : check.status === 'fail' ? 'x' : 'clock';
        return '<li class="check-row">' +
          '<span class="check-icon ' + check.status + '">' + YF.icon(iconName, 10) + '</span>' +
          '<span class="check-name">' + check.name + '</span>' +
          '<span class="check-req">' + check.req + '</span>' +
          '<span class="check-actual">' + check.actual + '</span>' +
          '<span class="check-source"><span class="tag">' + check.source + '</span></span>' +
          '</li>';
      }).join('');
      const materialLink = stage.key === 'material'
        ? '<div class="stage-actions"><a class="link-btn" href="materials.html?product=' + product.id + '">去素材库补充 →</a></div>'
        : '';
      return '<section class="stage">' +
        '<div class="stage-head"><span class="stage-index">' + stage.index + '</span>' +
        '<div><h3>' + stage.name + '</h3><p>' + stage.desc + '</p></div>' +
        '<span class="tag ' + stageTagClass(stage.status) + '">' + stageLabel(stage.status) + '</span></div>' +
        '<ul class="check-list">' + checks + '</ul>' + materialLink + '</section>';
    }).join('');

    const decisionHtml = decision
      ? '<div class="timeline-item is-accent">' + (decision.status === 'approved' ? '人工确认通过' : '人工驳回') +
        '<span>' + decision.at + ' · ' + YF.esc(decision.reason) + '</span></div>'
      : '';

    els.detail.innerHTML = `
      <div class="qual-hero">
        <div class="left">
          ${YF.productThumb(product, true)}
          <div>
            <h2>${YF.esc(product.title)}</h2>
            <div class="meta">
              <span class="tag blue">${product.site} · ${YF.siteName(product.site)}</span>
              <span class="tag">${product.category}</span>
              <span>${YF.money(product.price)} · 月销 ${product.monthly_sales.toLocaleString()}</span>
              <span>·</span>
              <span>准入分 ${product.admission}</span>
            </div>
          </div>
        </div>
        <span class="tag ${YF.tagClass(overallLabel(detail))}">${overallLabel(detail)}</span>
      </div>

      <div class="verdict ${verdictClass}">
        <div class="v-main">
          <span class="check-icon ${verdictClass === 'is-pass' ? 'pass' : verdictClass === 'is-fail' ? 'fail' : 'pending'}">
            ${YF.icon(verdictClass === 'is-pass' ? 'check' : verdictClass === 'is-fail' ? 'x' : 'clock', 14)}
          </span>
          <div><strong>${verdictTitle}</strong><p>${YF.esc(verdictDesc)}</p></div>
        </div>
        <div style="text-align:right"><div class="v-score">${detail.score}<small> / 100</small></div><div class="hint">三关合规分</div></div>
      </div>

      ${stagesHtml}

      <div class="timeline">
        <div class="timeline-item is-accent">提交准入<span>${item ? item.entry.at + ' · ' + item.entry.source : '—'}</span></div>
        <div class="timeline-item">系统完成三关检测<span>刚刚 · 得分 ${detail.score}</span></div>
        ${decisionHtml}
      </div>

      <div class="qual-foot">
        <span class="hint">${decision ? '判定已完成，如需修改可撤销后重新检测' : '通过后写入判定记录，并解锁上架动作'}</span>
        <div class="panel-actions">
          <button class="btn btn-sm" type="button" data-action="run">重新检测</button>
          <a class="btn btn-sm" href="materials.html?product=${product.id}">查看素材</a>
          ${decision ? '<button class="btn btn-sm" type="button" data-action="reset">撤销判定</button>' : ''}
          <button class="btn btn-sm btn-danger" type="button" data-action="reject">驳回</button>
          <button class="btn btn-sm btn-accent" type="button" data-action="approve" ${canApprove ? '' : 'disabled'}>确认合格并上架</button>
        </div>
      </div>`;
  }

  async function runCheck() {
    const productId = state.activeId;
    const button = els.detail.querySelector('[data-action="run"]');
    if (button) {
      button.disabled = true;
      button.innerHTML = YF.icon('refresh-cw', 14, 'spin') + '检测中…';
    }
    const detail = await YF_API.runQualification(productId);
    state.details[productId] = detail;
    if (state.activeId === productId) renderDetail();
    updateStats();
    renderQueue();
    if (detail.overall === 'pass') YF.toast('三关检测通过，可以确认上架');
    else YF.toast('检测完成：' + detail.failCount + ' 个阻断，' + detail.pendingCount + ' 项待补', 'warn');
  }

  function openDecisionModal(kind) {
    const detail = state.details[state.activeId];
    if (!detail) return;
    state.modalKind = kind;
    const isApprove = kind === 'approve';
    els.modal.className = 'modal-backdrop is-open';
    els.modal.innerHTML = `
      <div class="modal" role="dialog" aria-modal="true">
        <div class="modal-head">
          <h2>${isApprove ? '确认合格并上架' : '驳回商品'}</h2>
          <button class="icon-btn" type="button" data-modal="close">${YF.icon('x', 16)}</button>
        </div>
        <div class="modal-body">
          <div class="product-hero">
            ${YF.productThumb(detail.product, true)}
            <div>
              <div class="title">${YF.esc(detail.product.title)}</div>
              <div class="product-meta" style="margin-top:6px">
                <span class="tag blue">${detail.product.site}</span>
                <span class="tag ${YF.tagClass(overallLabel(detail))}">${overallLabel(detail)}</span>
                <span class="tag">合规分 ${detail.score}</span>
              </div>
            </div>
          </div>
          <div class="field" style="margin-top:16px">
            <label>${isApprove ? '判定说明' : '驳回原因（必填）'}</label>
            <textarea class="textarea" id="decision-reason" placeholder="${isApprove ? '例如：三关全部通过，素材与合规无阻断项' : '例如：主图文字占比超标，需重新生成'}">${isApprove ? '三关全部通过，素材与合规无阻断项' : ''}</textarea>
          </div>
          <p class="hint" style="margin-top:8px">${isApprove ? '通过后会记录判定人、时间与合规分，并解锁上架。' : '驳回后会退回选品或素材环节，并保留本次判定记录。'}</p>
        </div>
        <div class="modal-foot">
          <button class="btn" type="button" data-modal="close">取消</button>
          <button class="btn ${isApprove ? 'btn-accent' : 'btn-danger'}" type="button" id="decision-submit">${isApprove ? '确认通过' : '确认驳回'}</button>
        </div>
      </div>`;
  }

  function openResetModal() {
    els.modal.className = 'modal-backdrop is-open';
    els.modal.innerHTML = `
      <div class="modal" role="dialog" aria-modal="true">
        <div class="modal-head"><h2>撤销判定</h2><button class="icon-btn" type="button" data-modal="close">${YF.icon('x', 16)}</button></div>
        <div class="modal-body">
          <p style="font-size:13px;color:var(--ink-2)">撤销后该商品会回到“待判定”状态，需要重新完成三关检测与人工确认。</p>
        </div>
        <div class="modal-foot">
          <button class="btn" type="button" data-modal="close">取消</button>
          <button class="btn btn-danger" type="button" id="reset-submit">确认撤销</button>
        </div>
      </div>`;
  }

  function closeModal() {
    state.modalKind = null;
    els.modal.className = 'modal-backdrop';
    els.modal.innerHTML = '';
  }

  async function submitDecision() {
    const kind = state.modalKind;
    if (!kind) return;
    const textarea = document.getElementById('decision-reason');
    const reason = textarea ? textarea.value.trim() : '';
    if (kind === 'reject' && !reason) {
      YF.toast('请填写驳回原因', 'warn');
      return;
    }
    const button = document.getElementById('decision-submit');
    if (button) {
      button.disabled = true;
      button.innerHTML = YF.icon('refresh-cw', 15, 'spin') + '提交中…';
    }
    await YF_API.submitDecision(state.activeId, kind === 'approve' ? 'approved' : 'rejected', reason);
    closeModal();
    load();
    YF.toast(kind === 'approve' ? '已确认合格，商品可上架' : '已驳回，商品退回修改', kind === 'approve' ? 'success' : 'warn');
  }

  async function submitReset() {
    await YF_API.resetDecision(state.activeId);
    closeModal();
    load();
    YF.toast('已撤销判定，商品回到待判定');
  }

  function reportCell(value) {
    return String(value == null ? '' : value).replace(/\|/g, '\\|').replace(/\n/g, ' ');
  }

  function exportReport() {
    const detail = state.details[state.activeId];
    if (!detail) return;
    const product = detail.product;
    const decision = detail.decision;
    const checkLabel = function (status) {
      return status === 'pass' ? '通过' : status === 'fail' ? '阻断' : '待补';
    };
    const lines = [];
    lines.push('# 合格判定报告 · ' + product.title);
    lines.push('');
    lines.push('> 导出时间：' + new Date().toLocaleString('zh-CN') + ' · 数据来源：YF-LISTING 演示 Mock');
    lines.push('');
    lines.push('## 一、商品信息');
    lines.push('');
    lines.push('| 项目 | 内容 |');
    lines.push('|---|---|');
    lines.push('| 商品 | ' + reportCell(product.title) + ' |');
    lines.push('| 商品 ID | ' + reportCell(product.id + ' / ' + product.itemid) + ' |');
    lines.push('| 站点 / 类目 | ' + reportCell(YF.siteName(product.site) + ' · ' + product.category) + ' |');
    lines.push('| 价格 / 月销 | ' + reportCell(YF.money(product.price) + ' / ' + product.monthly_sales.toLocaleString()) + ' |');
    lines.push('| 准入分 | ' + product.admission + ' |');
    lines.push('');
    lines.push('## 二、判定结论');
    lines.push('');
    lines.push('- **结论**：' + overallLabel(detail));
    lines.push('- **合规分**：' + detail.score + ' / 100');
    lines.push('- **待补项**：' + detail.pendingCount);
    lines.push('- **阻断项**：' + detail.failCount);
    if (decision) {
      lines.push('- **人工判定**：' + (decision.status === 'approved' ? '通过' : '驳回') + '（' + reportCell(decision.reason) + '）');
      lines.push('- **判定时间**：' + decision.at);
    } else {
      lines.push('- **人工判定**：尚未确认');
    }
    lines.push('');
    lines.push('## 三、三关明细');
    detail.stages.forEach(function (stage) {
      lines.push('');
      lines.push('### ' + stage.index + ' ' + stage.name + '（' + stageLabel(stage.status) + '）');
      lines.push('');
      lines.push('| 检查项 | 要求 | 实际 | 结果 | 证据来源 |');
      lines.push('|---|---|---|---|---|');
      stage.checks.forEach(function (check) {
        lines.push('| ' + reportCell(check.name) + ' | ' + reportCell(check.req) + ' | ' +
          reportCell(check.actual) + ' | ' + checkLabel(check.status) + ' | ' + reportCell(check.source) + ' |');
      });
    });
    lines.push('');
    lines.push('## 四、说明');
    lines.push('');
    lines.push('- 本报告由 YF-LISTING 合格判定原型生成，用于演示三关判定与证据链。');
    lines.push('- 三关顺序：选品准入 → 素材合格 → 上架合规；任何阻断项未修复不得上架。');
    lines.push('- 素材来源、授权与核验状态见素材库详情；AI 生成素材默认待人工核验。');
    lines.push('');

    const stamp = (function () {
      const now = new Date();
      const pad = function (value) { return String(value).padStart(2, '0'); };
      return now.getFullYear() + pad(now.getMonth() + 1) + pad(now.getDate()) + '-' + pad(now.getHours()) + pad(now.getMinutes());
    })();
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = 'yf-qualification-' + product.id + '-' + stamp + '.md';
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
    YF.toast('Markdown 判定报告已导出');
  }

  // ---------- 事件 ----------
  els.queue.addEventListener('click', function (event) {
    const item = event.target.closest('[data-id]');
    if (!item) return;
    state.activeId = item.getAttribute('data-id');
    YF_STORE.setActiveProductId(state.activeId);
    renderQueue();
    renderDetail();
  });

  els.detail.addEventListener('click', function (event) {
    const action = event.target.closest('[data-action]');
    if (!action) return;
    const name = action.getAttribute('data-action');
    if (name === 'run') runCheck();
    if (name === 'approve') openDecisionModal('approve');
    if (name === 'reject') openDecisionModal('reject');
    if (name === 'reset') openResetModal();
  });

  document.getElementById('refresh-btn').addEventListener('click', function () {
    const button = this;
    button.disabled = true;
    const previous = button.innerHTML;
    button.innerHTML = YF.icon('refresh-cw', 15, 'spin') + '刷新中…';
    setTimeout(function () {
      load();
      button.disabled = false;
      button.innerHTML = previous;
      YF.toast('队列已刷新');
    }, 420);
  });

  document.getElementById('export-btn').addEventListener('click', exportReport);

  els.modal.addEventListener('click', function (event) {
    if (event.target === els.modal) { closeModal(); return; }
    if (event.target.closest('[data-modal="close"]')) { closeModal(); return; }
    if (event.target.closest('#decision-submit')) submitDecision();
    if (event.target.closest('#reset-submit')) submitReset();
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') closeModal();
  });

  load();
})();
