/* API 桩：签名按未来真实接口设计，内部返回 mock，并注入延迟以展示 loading。
   正式接入时只替换 TODO 标记处的 fetch，不改页面调用方式。 */
const YF_API = (function () {
  function delay(ms) { return new Promise(function (resolve) { setTimeout(resolve, ms); }); }

  function clone(value) { return JSON.parse(JSON.stringify(value)); }

  function isRealProduct(productId) {
    return (YF_DATA.realProducts || []).some(function (p) { return p.id === productId; });
  }

  // TODO: GET /api/shopee/items?site=&category=&keyword=...
  async function fetchProducts(filters) {
    await delay(320);
    const f = filters || {};
    let rows = clone(YF_DATA.products);
    if (f.site && f.site !== 'ALL') rows = rows.filter(function (p) { return p.site === f.site; });
    if (f.category && f.category !== 'ALL') rows = rows.filter(function (p) { return p.category === f.category; });
    if (f.keyword) {
      const key = f.keyword.toLowerCase();
      rows = rows.filter(function (p) {
        return (p.title + ' ' + p.shop + ' ' + p.keywords.join(' ')).toLowerCase().indexOf(key) >= 0;
      });
    }
    if (f.price && f.price !== 'ALL') {
      const range = f.price.split('-').map(Number);
      rows = rows.filter(function (p) { return p.price >= range[0] && p.price <= range[1]; });
    }
    if (f.sales && f.sales !== 'ALL') {
      rows = rows.filter(function (p) { return p.monthly_sales >= Number(f.sales); });
    }
    if (f.minScore && f.minScore !== 'ALL') {
      rows = rows.filter(function (p) { return p.admission >= Number(f.minScore); });
    }
    const sort = f.sort || 'score';
    rows.sort(function (a, b) {
      if (sort === 'sales') return b.monthly_sales - a.monthly_sales;
      if (sort === 'rating') return b.rating - a.rating;
      if (sort === 'price') return a.price - b.price;
      return b.admission - a.admission;
    });
    return rows;
  }

  // TODO: POST /api/mcp/shopee/search_items { site, keyword, category, limit }
  async function collectProducts(params) {
    if ((YF_DATA.realProducts || []).length) {
      const site = params && params.site && params.site !== 'ALL' ? params.site : 'TH';
      const keyword = (params && params.keyword) || '';
      const url = '/api/candidates?site=' + encodeURIComponent(site)
        + '&q=' + encodeURIComponent(keyword) + '&limit=100';
      const response = await fetch(url);
      if (!response.ok) throw new Error('collect_failed');
      const data = await response.json();
      return data.products || [];
    }
    await delay(900);
    const site = params && params.site && params.site !== 'ALL' ? params.site : 'SG';
    return clone(YF_DATA.incoming).map(function (item) {
      return Object.assign({}, item, { site: site, updated: '刚刚' });
    });
  }

  // TODO: GET /api/materials?productId=&type=&status=
  async function fetchMaterials(filters) {
    await delay(280);
    const f = filters || {};
    let rows = YF_DATA.materials.filter(function (m) { return m.productId === f.productId; });
    rows = rows.map(function (m) {
      return Object.assign(clone(m), { effectiveStatus: YF_STORE.effectiveStatus(m) });
    });
    if (f.type && f.type !== 'ALL') rows = rows.filter(function (m) { return m.type === f.type; });
    if (f.status && f.status !== 'ALL') rows = rows.filter(function (m) { return m.effectiveStatus === f.status; });
    return rows;
  }

  const NEED_SPEC = {
    '主图': ['主图 · 1:1 白底', '≥1200×1200，白底占比 ≥90%'],
    '场景图': ['场景图 · 3:4', '生活场景，无水印，文字 ≤20%'],
    '卖点图': ['卖点图 · 1:1', '3 个核心卖点，文字 ≤20%'],
    '细节图': ['细节图 · 1:1', '材质/工艺细节，≥1200×1200'],
    'A+图': ['A+ 模块 · 1464×600', '≥3 个模块，品牌故事 + 参数'],
    '短视频': ['短视频 · 15-30s', '1080×1920，有字幕，无水印']
  };

  function evaluateNeed(need) {
    const assets = (need.assetIds || []).map(function (id) {
      return YF_DATA.materials.find(function (m) { return m.id === id; });
    }).filter(Boolean).map(function (m) {
      return Object.assign(clone(m), { effectiveStatus: YF_STORE.effectiveStatus(m) });
    });
    let status = 'pending';
    if (assets.some(function (m) { return m.effectiveStatus === '合格'; })) status = 'pass';
    else if (assets.length && assets.every(function (m) { return m.effectiveStatus === '不合格'; })) status = 'fail';
    else if (need.fallback) status = 'fallback';
    const score = assets.length ? Math.max.apply(null, assets.map(function (m) { return m.score; })) : 0;
    const candidates = (need.candidates || []).map(function (candidate) {
      const material = YF_DATA.materials.find(function (m) { return m.id === candidate.materialId; });
      return Object.assign({}, candidate, {
        title: material ? material.title : candidate.materialId,
        type: material ? material.type : ''
      });
    });
    return Object.assign({}, need, {
      assets: assets,
      status: status,
      score: score,
      candidates: candidates,
      threshold: need.threshold || 0.75,
      recallCount: need.recallCount || 20
    });
  }

  function buildNeeds(productId) {
    const fixed = YF_DATA.needs.filter(function (n) { return n.productId === productId; });
    if (fixed.length) return fixed.map(evaluateNeed);
    const types = [];
    YF_DATA.materials.filter(function (m) { return m.productId === productId; }).forEach(function (m) {
      if (types.indexOf(m.type) < 0) types.push(m.type);
    });
    return types.map(function (type, index) {
      const spec = NEED_SPEC[type] || [type, '按平台素材规范'];
      const assetIds = YF_DATA.materials.filter(function (m) {
        return m.productId === productId && m.type === type;
      }).map(function (m) { return m.id; });
      return evaluateNeed({
        id: 'auto_' + productId + '_' + index,
        productId: productId,
        type: type,
        label: spec[0],
        spec: spec[1],
        assetIds: assetIds,
        recallCount: 12 + index * 3,
        threshold: 0.75,
        candidates: assetIds.map(function (id, assetIndex) {
          const material = YF_DATA.materials.find(function (m) { return m.id === id; });
          return {
            materialId: id,
            score: Math.min(0.98, (material ? material.score : 70) / 100),
            dense: Math.min(0.97, (material ? material.score : 70) / 100 - 0.02 - assetIndex * 0.01),
            sparse: Math.min(0.98, (material ? material.score : 70) / 100 + 0.01),
            reason: material ? material.title : ''
          };
        })
      });
    });
  }

  // TODO: POST /api/materials/match { productId }
  async function matchMaterials(productId) {
    await delay(750);
    return buildNeeds(productId);
  }

  function stageStatus(checks) {
    if (checks.some(function (c) { return c.status === 'fail'; })) return 'fail';
    if (checks.some(function (c) { return c.status === 'pending'; })) return 'pending';
    return 'pass';
  }

  function check(name, req, actual, pass, source) {
    return {
      name: name,
      req: req,
      actual: String(actual),
      status: pass ? 'pass' : 'fail',
      source: source
    };
  }

  function computeQualificationLocal(productId) {
    const product = YF_STORE.getProduct(productId);
    if (!product) return null;
    const materials = YF_DATA.materials.filter(function (m) { return m.productId === productId; });
    const byType = {};
    materials.forEach(function (m) {
      const status = YF_STORE.effectiveStatus(m);
      if (!byType[m.type]) byType[m.type] = [];
      byType[m.type].push(status);
    });
    const required = ['主图', '场景图', '卖点图', 'A+图', '短视频'];

    const selectionChecks = [
      check('月销', '≥ 300 件', product.monthly_sales.toLocaleString() + ' 件', product.monthly_sales >= 300, '知虾'),
      check('评分', '≥ 4.5', product.rating.toFixed(1), product.rating >= 4.5, '知虾'),
      check('准入分', '≥ 75', product.admission, product.admission >= 75, '机会卡'),
      check('价格带', '落在主流价格带', product.price_band, product.price_band === '合适', '竞品快照'),
      check('IP 风险', '无商标/外观专利风险', product.ip_risk ? '高风险' : '低风险', !product.ip_risk, 'IP 初筛')
    ];

    const materialChecks = required.map(function (type) {
      const list = byType[type] || [];
      const passed = list.filter(function (s) { return s === '合格'; }).length;
      let status = 'pending';
      if (passed > 0) status = 'pass';
      else if (list.length && list.every(function (s) { return s === '不合格'; })) status = 'fail';
      const actual = list.length ? passed + '/' + list.length + ' 个合格' : '未上传';
      return {
        name: type,
        req: NEED_SPEC[type] ? NEED_SPEC[type][1] : '按平台素材规范',
        actual: actual,
        status: status,
        source: '素材检测'
      };
    });

    const listingChecks = [
      check('标题长度', '≤ 200 字符', product.title_len + ' 字符', product.title_len <= 200, '规则库'),
      check('五点数量', '固定 5 条', product.bullets + ' 条', product.bullets === 5, '规则库'),
      check('Search Terms', '≤ 250 字节', product.search_bytes + ' 字节', product.search_bytes <= 250, '规则库'),
      check('禁用词', '0 命中', product.forbidden_hits ? '命中 ' + product.forbidden_hits + ' 个' : '未命中', product.forbidden_hits === 0, '规则库'),
      check('类目认证', '必需认证已提交', product.certification ? '已提交' : '缺失', !!product.certification, '认证清单')
    ];

    const stages = [
      { key: 'selection', index: '01', name: '选品准入', desc: '市场表现、机会分与 IP 初筛', checks: selectionChecks },
      { key: 'material', index: '02', name: '素材合格', desc: 'Listing 素材完整度与规范', checks: materialChecks },
      { key: 'listing', index: '03', name: '上架合规', desc: '标题、五点、Search Terms 与平台规则', checks: listingChecks }
    ].map(function (stage) {
      return Object.assign({}, stage, { status: stageStatus(stage.checks) });
    });

    let overall = 'pass';
    if (stages.some(function (s) { return s.status === 'fail'; })) overall = 'fail';
    else if (stages.some(function (s) { return s.status === 'pending'; })) overall = 'pending';

    const totalChecks = stages.reduce(function (sum, s) { return sum + s.checks.length; }, 0);
    const passedChecks = stages.reduce(function (sum, s) {
      return sum + s.checks.filter(function (c) { return c.status === 'pass'; }).length;
    }, 0);

    return {
      product: product,
      stages: stages,
      overall: overall,
      score: Math.round((passedChecks / totalChecks) * 100),
      decision: YF_STORE.getDecisions()[productId] || null,
      pendingCount: stages.reduce(function (sum, s) {
        return sum + s.checks.filter(function (c) { return c.status === 'pending'; }).length;
      }, 0),
      failCount: stages.reduce(function (sum, s) {
        return sum + s.checks.filter(function (c) { return c.status === 'fail'; }).length;
      }, 0)
    };
  }

  // TODO: POST /api/qualification/run { productId }
  async function runQualification(productId) {
    if (isRealProduct(productId)) {
      const response = await fetch('/api/qualification/' + encodeURIComponent(productId) + '/run', {
        method: 'POST'
      });
      if (!response.ok) throw new Error('qualification_failed');
      return response.json();
    }
    await delay(900);
    return computeQualificationLocal(productId);
  }

  async function computeQualification(productId) {
    if (isRealProduct(productId)) {
      const response = await fetch('/api/qualification/' + encodeURIComponent(productId));
      if (!response.ok) throw new Error('qualification_failed');
      return response.json();
    }
    return computeQualificationLocal(productId);
  }

  // TODO: POST /api/qualification/decision { productId, decision, reason }
  async function submitDecision(productId, decision, reason) {
    if (isRealProduct(productId)) {
      const response = await fetch('/api/qualification/' + encodeURIComponent(productId) + '/decision', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision: decision, reason: reason || '', operator: 'operator' })
      });
      if (!response.ok) throw new Error('decision_failed');
      const payload = await response.json();
      YF_STORE.setDecision(productId, {
        status: decision,
        reason: reason || (decision === 'approved' ? '三关全部通过' : '人工驳回'),
        at: '刚刚'
      });
      return { code: 0, data: payload };
    }
    await delay(480);
    YF_STORE.setDecision(productId, {
      status: decision,
      reason: reason || (decision === 'approved' ? '三关全部通过' : '人工驳回'),
      at: '刚刚'
    });
    return { code: 0, data: { productId: productId, decision: decision } };
  }

  // TODO: DELETE /api/qualification/decision/{productId}
  async function resetDecision(productId) {
    if (isRealProduct(productId)) {
      await fetch('/api/qualification/' + encodeURIComponent(productId) + '/decision', {
        method: 'DELETE'
      });
    }
    await delay(320);
    YF_STORE.setDecision(productId, null);
    return { code: 0, data: { productId: productId } };
  }

  // TODO: POST /api/material/needs/{needId}/retry { productId }
  async function regenerateNeed(productId, needId) {
    await delay(850);
    const needs = buildNeeds(productId);
    const need = needs.find(function (item) { return item.id === needId; });
    if (!need) throw new Error('need_not_found');
    need.retryAt = '刚刚';
    if (need.status === 'fallback') {
      need.fallbackReason = '重试后最佳候选仍低于 0.75，继续使用兜底图（演示）';
    }
    return need;
  }

  // TODO: POST /api/listing/lint { draft, claims, coreKeyword }
  async function lintListing(draft, claims, coreKeyword) {
    await delay(520);
    const issues = [];
    const title = draft.title || '';
    const bullets = (draft.bullets || []).map(function (item) {
      return typeof item === 'string' ? item : item.text;
    });
    const body = [title, draft.description || '', draft.searchTerms || ''].concat(bullets).join(' ');
    const forbiddenRules = [
      { word: 'best', pattern: /\bbest\b/i },
      { word: '100%', pattern: /100\s*%/i },
      { word: 'free', pattern: /(^|[^a-z-])free([^a-z-]|$)/i },
      { word: 'waterproof', pattern: /\bwaterproof\b/i },
      { word: 'cure', pattern: /\bcure\b/i },
      { word: 'fda', pattern: /\bfda\b/i }
    ];
    const hits = forbiddenRules.filter(function (rule) { return rule.pattern.test(body); })
      .map(function (rule) { return rule.word; });

    if (hits.length) {
      issues.push({ level: 'ERROR', code: 'FORBIDDEN_WORD', field: 'title/bullets/description', message: '命中禁用词：' + hits.join(', ') });
    }
    if (title.length > 200) {
      issues.push({ level: 'ERROR', code: 'TITLE_LENGTH', field: 'title', message: '标题 ' + title.length + ' 字符，超过 200 上限' });
    } else if (title.length > 150) {
      issues.push({ level: 'WARNING', code: 'TITLE_LENGTH', field: 'title', message: '标题 ' + title.length + ' 字符，建议控制在 150 以内' });
    }
    if (bullets.filter(function (item) { return item && item.trim(); }).length !== 5) {
      issues.push({ level: 'ERROR', code: 'BULLET_COUNT', field: 'bullet_points', message: '五点描述必须为 5 条' });
    }
    const bytes = typeof TextEncoder !== 'undefined'
      ? new TextEncoder().encode(draft.searchTerms || '').length
      : (draft.searchTerms || '').length;
    if (bytes > 250) {
      issues.push({ level: 'ERROR', code: 'SEARCH_TERMS_BYTES', field: 'search_terms', message: 'Search Terms ' + bytes + ' 字节，超过 250' });
    } else if (bytes > 220) {
      issues.push({ level: 'WARNING', code: 'SEARCH_TERMS_BYTES', field: 'search_terms', message: 'Search Terms ' + bytes + ' 字节，接近 250 上限' });
    }
    const unverified = (claims || []).filter(function (claim) { return claim.status === 'UNVERIFIED'; });
    if (unverified.length) {
      issues.push({ level: 'WARNING', code: 'UNVERIFIED_CLAIM', field: 'claims', message: '存在 ' + unverified.length + ' 条未证实声明，不得进入最终包' });
    }
    if (coreKeyword) {
      const count = bullets.join(' ').toLowerCase().split(coreKeyword.toLowerCase()).length - 1;
      if (count >= 3) {
        issues.push({ level: 'WARNING', code: 'KEYWORD_STUFFING', field: 'bullet_points', message: '核心词 ' + coreKeyword + ' 在五点中出现 ' + count + ' 次，建议 ≤2 次' });
      }
    }
    if (!issues.length) {
      issues.push({ level: 'PASS', code: 'LINT_PASS', field: 'all', message: '结构、字符与禁词检查通过' });
    }
    return issues;
  }

  return {
    fetchProducts: fetchProducts,
    collectProducts: collectProducts,
    fetchMaterials: fetchMaterials,
    matchMaterials: matchMaterials,
    buildNeeds: buildNeeds,
    evaluateNeed: evaluateNeed,
    computeQualification: computeQualification,
    runQualification: runQualification,
    submitDecision: submitDecision,
    resetDecision: resetDecision,
    regenerateNeed: regenerateNeed,
    lintListing: lintListing
  };
})();

window.YF_API = YF_API;
