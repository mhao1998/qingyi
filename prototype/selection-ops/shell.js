/* 共享壳层：侧栏 + 顶栏 + 图标 + Toast。三页唯一差异是 body[data-page]。 */
(function () {
  const ICONS = {
    search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    image: '<rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>',
    'shield-check': '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
    workflow: '<rect width="8" height="8" x="3" y="3" rx="2"/><path d="M7 11v4a2 2 0 0 0 2 2h4"/><rect width="8" height="8" x="13" y="13" rx="2"/>',
    'bar-chart-3': '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    'refresh-cw': '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
    plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
    download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    'alert-triangle': '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    clock: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    'external-link': '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    'arrow-right': '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    'chevron-right': '<path d="m9 18 6-6-6-6"/>',
    filter: '<line x1="21" x2="14" y1="4" y2="4"/><line x1="10" x2="3" y1="4" y2="4"/><line x1="21" x2="12" y1="12" y2="12"/><line x1="8" x2="3" y1="12" y2="12"/><line x1="21" x2="16" y1="20" y2="20"/><line x1="12" x2="3" y1="20" y2="20"/><line x1="14" x2="14" y1="2" y2="6"/><line x1="8" x2="8" y1="10" y2="14"/><line x1="16" x2="16" y1="18" y2="22"/>',
    box: '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
    wind: '<path d="M12.8 19.6A2 2 0 1 0 14 16H2"/><path d="M17.5 8a2.5 2.5 0 1 1 2 4H2"/><path d="M9.8 4.4A2 2 0 1 1 11 8H2"/>',
    utensils: '<path d="M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2"/><path d="M7 2v20"/><path d="M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3Zm0 0v7"/>',
    'paw-print': '<circle cx="11" cy="4" r="2"/><circle cx="18" cy="8" r="2"/><circle cx="20" cy="16" r="2"/><path d="M9 10a5 5 0 0 1 5 5v3.5a3.5 3.5 0 0 1-6.84 1.045Q6.52 17.48 4.46 16.84A3.5 3.5 0 0 1 5.5 10Z"/>',
    'cooking-pot': '<path d="M2 12h20"/><path d="M20 12v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8"/><path d="m4 8 16-4"/><path d="m8.86 6.78-.45-1.81a2 2 0 0 1 1.45-2.43l1.94-.48a2 2 0 0 1 2.43 1.46l.45 1.8"/>',
    gem: '<path d="M6 3h12l4 6-10 13L2 9Z"/><path d="M11 3 8 9l4 13 4-13-3-6"/><path d="M2 9h20"/>',
    cable: '<path d="M17 21v-2a1 1 0 0 1-1-1v-1a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1a1 1 0 0 1-1 1h-1"/><path d="M19 15V6.5a1 1 0 0 0-7 0v11a1 1 0 0 1-7 0V9"/><path d="M21 21v-2h-4"/><path d="M3 5h4V3"/><path d="M7 5a1 1 0 0 1 1 1v1a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a1 1 0 0 1 1-1V3"/>',
    layers: '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
    'shopping-basket': '<path d="m15 11-1 9"/><path d="m19 11-4-7"/><path d="M2 11h20"/><path d="m3.5 11 1.6 7.4a2 2 0 0 0 2 1.6h9.8a2 2 0 0 0 2-1.6l1.7-7.4"/><path d="M4.5 15.5h15"/><path d="m5 11 4-7"/><path d="m9 11 1 9"/>',
    briefcase: '<path d="M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/><rect width="20" height="14" x="2" y="6" rx="2"/>',
    'check-circle': '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    circle: '<circle cx="12" cy="12" r="10"/>',
    database: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5V19A9 3 0 0 0 21 19V5"/><path d="M3 12A9 3 0 0 0 21 12"/>',
    upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" x2="12" y1="3" y2="15"/>',
    play: '<polygon points="6 3 20 12 6 21 6 3"/>',
    film: '<path d="m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.87a.5.5 0 0 0-.752-.432L16 10.5"/><rect x="2" y="6" width="14" height="12" rx="2"/>',
    'file-text': '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
    'scan-line': '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M7 12h10"/>',
    info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    'list-checks': '<path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/><path d="M13 6h8"/><path d="M13 12h8"/><path d="M13 18h8"/>',
    'image-plus': '<path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7"/><path d="M16 5h6"/><path d="M19 2v6"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>',
    'more-horizontal': '<circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/><circle cx="5" cy="12" r="1"/>',
    'shield-alert': '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
    plug: '<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>',
    route: '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>'
  };

  const ART = {
    box: 'box', fan: 'wind', bag: 'briefcase', roller: 'paw-print', cooker: 'cooking-pot',
    jewelry: 'gem', clip: 'cable', lid: 'layers', basket: 'shopping-basket', lunch: 'briefcase'
  };
  const MATERIAL_ICON = { '主图': 'image', '场景图': 'image', '细节图': 'scan-line', 'A+图': 'layers', '短视频': 'film' };
  const SITE = { SG: '新加坡', MY: '马来西亚', TH: '泰国', ID: '印尼', VN: '越南', PH: '菲律宾' };
  const PAGE = { selection: '选品采集', content: '内容创作', materials: '素材库', qualification: '合格判定', rules: '规则库', agents: 'Agent 编排' };
  const SOURCE_LABEL = {
    SHOPEE_LISTING: '知虾商品图',
    SUPPLIER_DELIVERY: '供应商实拍',
    AI_GENERATED: 'AI 生成',
    LOCAL_UPLOAD: '本地上传'
  };

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function icon(name, size, cls) {
    const body = ICONS[name] || ICONS.circle;
    const sizeAttr = size || 18;
    return `<svg class="${cls || ''}" width="${sizeAttr}" height="${sizeAttr}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  }

  function productThumb(product, large) {
    const art = ART[product.art] || 'box';
    return `<span class="thumb ${large ? 'thumb-lg' : ''} tone-${product.tone}">${icon(art, large ? 34 : 22)}</span>`;
  }

  function materialThumb(material, cls) {
    return `<span class="${cls || 'mini-thumb'} tone-${material.tone}">${icon(MATERIAL_ICON[material.type] || 'image', cls === 'asset-preview' ? 74 : 13)}</span>`;
  }

  function siteName(code) { return SITE[code] || code; }

  function money(value) { return '$' + Number(value || 0).toFixed(2); }

  function tagClass(status) {
    if (['合格', '通过', '已通过', '可上架'].includes(status)) return 'jade';
    if (['不合格', '驳回', '已驳回', '失败'].includes(status)) return 'red';
    if (['待审', '待确认', '待补', '待判定', '观察'].includes(status)) return 'amber';
    if (['准入中', '已入队', '待准入', '检测中'].includes(status)) return 'blue';
    return '';
  }

  function toast(message, type) {
    let root = document.getElementById('toast-root');
    if (!root) {
      root = document.createElement('div');
      root.id = 'toast-root';
      root.className = 'toast-root';
      document.body.appendChild(root);
    }
    const node = document.createElement('div');
    node.className = 'toast' + (type === 'error' ? ' is-error' : type === 'warn' ? ' is-warn' : '');
    const iconName = type === 'error' ? 'alert-triangle' : type === 'warn' ? 'info' : 'check-circle';
    node.innerHTML = icon(iconName, 17) + '<span>' + esc(message) + '</span>';
    root.appendChild(node);
    setTimeout(function () {
      node.classList.add('is-leaving');
      setTimeout(function () { node.remove(); }, 180);
    }, 2800);
  }

  function renderShell() {
    const page = document.body.dataset.page || 'selection';
    const nav = [
      { key: 'selection', label: '选品采集', hint: 'Shopee 候选池', icon: 'search', href: 'index.html' },
      { key: 'content', label: '内容创作', hint: '关键词与 Listing', icon: 'file-text', href: 'content.html' },
      { key: 'materials', label: '素材库', hint: '子图匹配与兜底', icon: 'image', href: 'materials.html' },
      { key: 'qualification', label: '合格判定', hint: '三关校验', icon: 'shield-check', href: 'qualification.html' }
    ];

    const sidebar = document.getElementById('sidebar');
    if (sidebar) {
      sidebar.innerHTML = `
        <div class="brand">
          <span class="brand-mark">Y</span>
          <span class="brand-text"><strong>YF-LISTING</strong><span>CROSS-BORDER OPS</span></span>
        </div>
        <nav class="nav-group">
          <div class="nav-label">WORKBENCH</div>
          ${nav.map(function (item) {
            return `<a class="nav-item ${item.key === page ? 'is-active' : ''}" data-nav="${item.key}" href="${item.href}">
              <span class="nav-icon">${icon(item.icon, 19)}</span>
              <span class="nav-text"><strong>${item.label}</strong><small>${item.hint}</small></span>
            </a>`;
          }).join('')}
        </nav>
        <div class="nav-group">
          <div class="nav-label">SYSTEM</div>
          <a class="nav-item ${page === 'rules' ? 'is-active' : ''}" data-nav="rules" href="rules.html">
            <span class="nav-icon">${icon('shield-alert', 19)}</span>
            <span class="nav-text"><strong>规则库</strong><small>平台规则与版本</small></span>
          </a>
          <a class="nav-item ${page === 'agents' ? 'is-active' : ''}" data-nav="agents" href="agents.html">
            <span class="nav-icon">${icon('workflow', 19)}</span>
            <span class="nav-text"><strong>Agent 编排</strong><small>Skill 路由（调试）</small></span>
          </a>
          <a class="nav-item" href="/admin/" target="_blank" rel="noreferrer">
            <span class="nav-icon">${icon('plug', 19)}</span>
            <span class="nav-text"><strong>MCP 管理台</strong><small>工具授权与审计</small></span>
            <span class="nav-badge">5180</span>
          </a>
        </div>
        <div class="sidebar-foot">
          <div class="source-card">
            <div class="source-top"><span class="source-dot"></span>知虾 · Shopee MCP</div>
            <small>最近同步 2 分钟前 · 6 个站点</small>
            <button type="button" data-shell="rules">查看采集规则 ${icon('arrow-right', 12)}</button>
          </div>
          <div class="sidebar-version">YF-LISTING · PROTOTYPE v0.4</div>
        </div>`;
    }

    const topbar = document.getElementById('topbar');
    if (topbar) {
      topbar.innerHTML = `
        <div class="crumb">YF-LISTING <span class="crumb-sep">/</span> 工作台 <span class="crumb-sep">/</span> <strong>${PAGE[page] || '选品采集'}</strong></div>
        <div class="topbar-right">
          <span class="status-pill"><span class="dot"></span>知虾 MCP 已连接</span>
          <button class="icon-btn" type="button" data-shell="bell" title="通知">${icon('bell', 17)}</button>
          <span class="avatar" title="苗昊 · 运营负责人">苗</span>
        </div>`;
    }

    document.addEventListener('click', function (event) {
      const trigger = event.target.closest('[data-shell]');
      if (!trigger) return;
      const action = trigger.getAttribute('data-shell');
      if (action === 'rules') toast('采集规则：站点 / 类目 / 价格带 / 月销阈值，可在正式版配置', 'warn');
      if (action === 'bell') toast('暂无新通知；3 个素材待审、2 个准入待处理');
    });
  }

  window.YF = {
    icon: icon,
    esc: esc,
    toast: toast,
    productThumb: productThumb,
    materialThumb: materialThumb,
    siteName: siteName,
    money: money,
    tagClass: tagClass,
    sourceLabel: function (type) { return SOURCE_LABEL[type] || type || '未登记'; },
    ART: ART,
    MATERIAL_ICON: MATERIAL_ICON
  };

  renderShell();
})();
