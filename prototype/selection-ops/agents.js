/* Agent 编排：主链路、Skill 注册表、路由判定、MCP 工具层 */
(function () {
  const AGENTS = [
    {
      key: 'selection_insight', name: '选品洞察', icon: 'search',
      desc: '市场容量、竞品、评论与机会评分', output: 'OpportunityCard[]',
      skills: ['market_research', 'competitor_analysis', 'review_insight', 'product_strategy', 'sourcing_research']
    },
    {
      key: 'listing_creation', name: 'Listing 创作', icon: 'file-text',
      desc: '关键词、文案、Lint 与图片计划', output: 'ListingDraft',
      skills: ['keyword_research', 'listing_creative', 'listing_lint', 'spec_consistency', 'image_plan']
    },
    {
      key: 'material_matching', name: '素材匹配（子图）', icon: 'image',
      desc: 'need 分析、混合召回、精排与兜底', output: 'MaterialMatch[]',
      skills: ['material_need_analysis', 'hybrid_recall', 'rerank', 'image_fallback', 'rrf_fusion', 'mmr_dedup', 'retrieval_eval', 'media_assetization']
    },
    {
      key: 'compliance_launch', name: '合规与上市', icon: 'shield-check',
      desc: '规则、IP、语义审核与内容包', output: 'ComplianceReport + Package',
      skills: ['ip_screening', 'platform_compliance', 'claim_grounding', 'semantic_review', 'local_rewrite', 'package_export']
    }
  ];

  const SKILLS = [
    { name: 'market_research', agent: 'selection_insight', status: 'ready', input: '类目数据 / 平台 / 站点', output: '市场容量、CR3/HHI、价格带' },
    { name: 'competitor_analysis', agent: 'selection_insight', status: 'ready', input: '竞品快照', output: '价格、评分、卖点、弱点' },
    { name: 'review_insight', agent: 'selection_insight', status: 'ready', input: '评论样本', output: '痛点、赞美、功能请求' },
    { name: 'product_strategy', agent: 'selection_insight', status: 'ready', input: '市场 + 自有能力', output: '人群、卖点、SKU、定价' },
    { name: 'sourcing_research', agent: 'selection_insight', status: 'planned', input: '品类 / 目标价 / MOQ', output: '供应商候选、报价、交期' },

    { name: 'keyword_research', agent: 'listing_creation', status: 'ready', input: '产品 / 类目 / 竞品', output: '关键词三榜、搜索量、供需比' },
    { name: 'listing_creative', agent: 'listing_creation', status: 'ready', input: 'Brief + 关键词 + 规则', output: '标题、五点、描述、Search Terms' },
    { name: 'listing_lint', agent: 'listing_creation', status: 'ready', input: 'Listing 草稿', output: '字符、禁词、堆砌、覆盖' },
    { name: 'spec_consistency', agent: 'listing_creation', status: 'ready', input: '草稿 + spec_table', output: '参数漂移、漏讲' },
    { name: 'image_plan', agent: 'listing_creation', status: 'ready', input: 'Listing + 素材库', output: '9 图规划、Prompt、规格' },

    { name: 'material_need_analysis', agent: 'material_matching', status: 'ready', input: 'Listing + Brief', output: 'material_needs[]' },
    { name: 'hybrid_recall', agent: 'material_matching', status: 'ready', input: 'need.query', output: 'Dense + BM25 Top20' },
    { name: 'rerank', agent: 'material_matching', status: 'ready', input: 'Top20 候选', output: 'Top5 + 精排分数' },
    { name: 'image_fallback', agent: 'material_matching', status: 'ready', input: '低于 0.75 的 need', output: '兜底图 / 模板 / 人工任务' },
    { name: 'rrf_fusion', agent: 'material_matching', status: 'ready', input: 'Dense + Sparse 排名', output: '融合排序' },
    { name: 'mmr_dedup', agent: 'material_matching', status: 'ready', input: '候选集', output: '去重与多样性选择' },
    { name: 'retrieval_eval', agent: 'material_matching', status: 'ready', input: '20 条评测集', output: 'Recall@5、NDCG@5、MRR' },
    { name: 'media_assetization', agent: 'material_matching', status: 'ready', input: '素材原文件', output: '8 步资产化产物' },

    { name: 'ip_screening', agent: 'compliance_launch', status: 'ready', input: '品牌 / 图案 / 专利', output: 'IP 风险与建议' },
    { name: 'platform_compliance', agent: 'compliance_launch', status: 'ready', input: 'Listing + 平台规则', output: '规则命中与级别' },
    { name: 'claim_grounding', agent: 'compliance_launch', status: 'ready', input: 'Claims + 证据', output: '证据绑定、未证实标记' },
    { name: 'semantic_review', agent: 'compliance_launch', status: 'ready', input: 'Listing 文案', output: '夸大、功效、对比问题' },
    { name: 'local_rewrite', agent: 'compliance_launch', status: 'ready', input: '问题清单 + 字段白名单', output: '局部重写（≤3 轮）' },
    { name: 'package_export', agent: 'compliance_launch', status: 'ready', input: '审核结果 + 素材清单', output: 'JSON / Markdown / CSV 内容包' },

    { name: 'ad_diagnosis', agent: 'ops_diagnosis', status: 'ready', input: '广告快照', output: 'ACoS / ROAS / 动作建议' },
    { name: 'review_analysis', agent: 'ops_diagnosis', status: 'ready', input: '评论样本', output: '差评归因、修补建议' },
    { name: 'performance_review', agent: 'ops_diagnosis', status: 'planned', input: '销量 / 退货 / 利润', output: '复盘结论与标准迭代' },
    { name: 'eval_summary', agent: 'ops_diagnosis', status: 'ready', input: '评测与运行数据', output: '评测看板指标' }
  ];

  const AGENT_LABEL = {
    selection_insight: '选品洞察',
    listing_creation: 'Listing 创作',
    material_matching: '素材匹配',
    compliance_launch: '合规与上市',
    ops_diagnosis: '运营诊断（P1）'
  };

  const INTENTS = {
    selection: {
      label: '选品分析', agent: 'selection_insight',
      required: ['product'], optional: [],
      skills: ['market_research', 'competitor_analysis', 'review_insight', 'product_strategy'],
      hard: [],
      fallback: { product: '商品数据缺失：使用 fixture 候选并把来源标记为 MARKET_DATA，G1 前需人工确认' }
    },
    content: {
      label: 'Listing 创作', agent: 'listing_creation',
      required: ['product', 'keywords'], optional: ['rules'],
      skills: ['keyword_research', 'listing_creative', 'listing_lint', 'spec_consistency', 'image_plan'],
      hard: ['product'],
      fallback: {
        keywords: '关键词缺失：回退类目词库，关键词来源标记为推断，G4 前复核',
        rules: '规则包缺失：使用默认规则包 v1，上架前必须复核'
      }
    },
    material: {
      label: '素材匹配', agent: 'material_matching',
      required: ['draft'], optional: ['materials'],
      skills: ['material_need_analysis', 'hybrid_recall', 'rerank', 'image_fallback'],
      hard: ['draft'],
      fallback: {
        materials: '素材库为空：全部 need 走兜底生成 / 人工拍摄任务',
        draft: 'Listing 草稿缺失：G2 未通过，硬阻断'
      }
    },
    compliance: {
      label: '合规审核', agent: 'compliance_launch',
      required: ['draft'], optional: ['rules'],
      skills: ['platform_compliance', 'ip_screening', 'claim_grounding', 'semantic_review', 'local_rewrite'],
      hard: ['draft'],
      fallback: {
        rules: '规则包缺失：使用默认规则包并标记待复核',
        draft: 'Listing 草稿缺失：硬阻断'
      }
    }
  };

  const MCP_TOOLS = [
    { name: 'product_search', desc: '按关键词搜索跨境商品' },
    { name: 'competitor_snapshot', desc: '竞品价格 / 评分 / 卖点快照' },
    { name: 'review_sample', desc: '评论样本，用于差评归因' },
    { name: 'supplier_quote', desc: '供应商报价 / MOQ / 交期' },
    { name: 'platform_rule_search', desc: '平台规则查询' },
    { name: 'listing_validate', desc: '标题 / 五点 / Search Terms 校验' }
  ];

  const state = { agentFilter: 'ALL', running: false };

  document.getElementById('why-1').innerHTML = YF.icon('workflow', 17);
  document.getElementById('why-2').innerHTML = YF.icon('shield-check', 17);
  document.getElementById('why-3').innerHTML = YF.icon('refresh-cw', 17);
  document.getElementById('why-4').innerHTML = YF.icon('file-text', 17);

  function skillByName(name) {
    return SKILLS.find(function (skill) { return skill.name === name; });
  }

  function renderFlowMap() {
    const nodes = [
      { type: 'agent', name: '选品洞察', sub: 'OpportunityCard' },
      { type: 'gate', name: 'G1', sub: '立项' },
      { type: 'agent', name: '产品方案', sub: 'ProductBrief' },
      { type: 'gate', name: 'G2', sub: '成本确认' },
      { type: 'agent', name: 'Listing 创作', sub: 'ListingDraft' },
      { type: 'subgraph', name: '素材匹配 RAG 子图', sub: 'Top20 → Top5 → 0.75 → 兜底' },
      { type: 'gate', name: 'G3', sub: '素材任务' },
      { type: 'agent', name: '合规与上市', sub: '审核 + 内容包' },
      { type: 'gate', name: 'G4', sub: '上架终审' },
      { type: 'agent', name: '内容包', sub: 'JSON / MD / CSV' }
    ];
    document.getElementById('flow-map').innerHTML = nodes.map(function (node, index) {
      const cls = node.type === 'gate' ? 'is-gate' : node.type === 'subgraph' ? 'is-subgraph' : 'is-agent';
      const html = '<div class="flow-node ' + cls + '"><strong>' + node.name + '</strong><small>' + node.sub + '</small></div>';
      const arrow = index < nodes.length - 1 ? '<span class="flow-arrow">' + YF.icon('chevron-right', 14) + '</span>' : '';
      return html + arrow;
    }).join('');
  }

  function renderAgentCards() {
    document.getElementById('agent-grid').innerHTML = AGENTS.map(function (agent) {
      const ready = agent.skills.filter(function (name) {
        const skill = skillByName(name);
        return skill && skill.status === 'ready';
      }).length;
      return '<button class="agent-card ' + (state.agentFilter === agent.key ? 'is-active' : '') + '" type="button" data-agent="' + agent.key + '">' +
        '<span class="agent-icon">' + YF.icon(agent.icon, 17) + '</span>' +
        '<strong>' + agent.name + '</strong><small>' + agent.desc + '</small>' +
        '<span class="agent-count">' + ready + '/' + agent.skills.length + ' skills ready · ' + agent.output + '</span></button>';
    }).join('');
  }

  function renderSkillRows() {
    const rows = SKILLS.filter(function (skill) {
      return state.agentFilter === 'ALL' || skill.agent === state.agentFilter;
    });
    document.getElementById('skill-rows').innerHTML = rows.map(function (skill) {
      return '<tr><td><strong class="mono" style="font-size:11px">' + skill.name + '</strong></td>' +
        '<td>' + (AGENT_LABEL[skill.agent] || skill.agent) + '</td>' +
        '<td><span class="tag ' + (skill.status === 'ready' ? 'jade' : 'amber') + '">' + skill.status + '</span></td>' +
        '<td>' + YF.esc(skill.input) + '</td><td>' + YF.esc(skill.output) + '</td></tr>';
    }).join('');
  }

  function renderMcpTools() {
    document.getElementById('mcp-tools').innerHTML = MCP_TOOLS.map(function (tool) {
      return '<div class="mcp-tool"><strong>' + tool.name + '</strong><small>' + tool.desc + '</small>' +
        '<div style="margin-top:6px"><span class="tag jade">已授权</span></div></div>';
    }).join('');
  }

  function runRoute() {
    const intentKey = document.getElementById('route-intent').value;
    const config = INTENTS[intentKey];
    const platform = document.getElementById('route-platform').value;
    const platformLabel = { amazon: 'Amazon US', shopee: 'Shopee SG', tiktok_shop: 'TikTok Shop MY' }[platform] || platform;
    const checks = {};
    document.querySelectorAll('[data-input]').forEach(function (input) {
      checks[input.getAttribute('data-input')] = input.checked;
    });
    const missingHard = config.hard.filter(function (key) { return !checks[key]; });
    const missingSoft = config.required.concat(config.optional).filter(function (key) {
      return !checks[key] && config.hard.indexOf(key) < 0;
    });
    const availableSkills = config.skills.filter(function (name) {
      const skill = skillByName(name);
      return skill && skill.status === 'ready';
    });
    const plannedSkills = config.skills.filter(function (name) {
      const skill = skillByName(name);
      return !skill || skill.status !== 'ready';
    });
    const confidence = Math.max(0.2, 0.94 - missingSoft.length * 0.09 - (missingHard.length ? 0.45 : 0));
    const blocked = missingHard.length > 0;
    const fallbackNotes = missingHard.concat(missingSoft).map(function (key) {
      return config.fallback[key];
    }).filter(Boolean);

    const steps = [
      { title: '意图识别', text: '「' + config.label + '」 · ' + platformLabel + ' → ' + AGENT_LABEL[config.agent] },
      { title: 'Agent 归属硬约束', text: '通过：该意图只允许 ' + AGENT_LABEL[config.agent] + ' 执行' },
      {
        title: '输入完整性',
        text: blocked
          ? '缺少关键输入：' + missingHard.join('、') + '，直接阻断'
          : missingSoft.length
            ? '缺少 ' + missingSoft.join('、') + '，进入回退策略'
            : '全部输入齐备（商品 / 关键词 / 素材 / 规则 / 草稿按需）'
      },
      {
        title: 'Skill 可用性',
        text: availableSkills.length + '/' + config.skills.length + ' ready' +
          (plannedSkills.length ? '，计划中已排除：' + plannedSkills.join('、') : '')
      },
      {
        title: '置信度判定',
        text: confidence.toFixed(2) + ' / 阈值 0.75 → ' +
          (confidence >= 0.75 ? '允许自动执行' : '低于阈值，转人工确认')
      },
      {
        title: '回退与审计',
        text: blocked ? '阻断并提示补输入' : (fallbackNotes.length ? fallbackNotes.join('；') : '无需回退，按标准链路执行')
      }
    ];

    const noteClass = blocked ? 'is-block' : missingSoft.length || confidence < 0.75 ? '' : 'is-pass';
    const noteText = blocked
      ? '硬阻断：补齐 ' + missingHard.join('、') + ' 后才能运行。'
      : missingSoft.length
        ? '可执行，但已启用回退：' + fallbackNotes.join('；')
        : '可直接执行：' + availableSkills.join(' → ');

    document.getElementById('route-result').innerHTML =
      '<div class="route-steps">' + steps.map(function (step, index) {
        return '<div class="route-step"><span class="rs-index">' + (index + 1) + '</span>' +
          '<div class="rs-body"><strong>' + step.title + '</strong><p>' + YF.esc(step.text) + '</p></div></div>';
      }).join('') + '</div>' +
      (blocked ? '' : '<div class="route-chain">' + availableSkills.map(function (skill, index) {
        return (index ? '<span class="route-arrow">' + YF.icon('chevron-right', 12) + '</span>' : '') +
          '<span class="route-skill">' + skill + '</span>';
      }).join('') + '</div>') +
      '<div class="route-note ' + noteClass + '">' + YF.esc(noteText) + '</div>' +
      '<p class="hint" style="margin-top:10px">route_id: route_' + Date.now().toString(36) + ' · 已写入路由审计（演示）</p>';
  }

  // ---------- 事件 ----------
  document.getElementById('agent-grid').addEventListener('click', function (event) {
    const card = event.target.closest('[data-agent]');
    if (!card) return;
    const key = card.getAttribute('data-agent');
    state.agentFilter = state.agentFilter === key ? 'ALL' : key;
    renderAgentCards();
    renderSkillRows();
  });

  document.getElementById('agent-reset').addEventListener('click', function () {
    state.agentFilter = 'ALL';
    renderAgentCards();
    renderSkillRows();
  });

  document.getElementById('route-run').addEventListener('click', function () {
    const button = this;
    button.disabled = true;
    button.innerHTML = YF.icon('refresh-cw', 15, 'spin') + '路由中…';
    setTimeout(function () {
      runRoute();
      button.disabled = false;
      button.textContent = '运行路由';
      YF.toast('路由完成，决策已记录');
    }, 520);
  });

  document.getElementById('route-intent').addEventListener('change', function () {
    document.getElementById('route-result').innerHTML = '<div class="empty">点击「运行路由」查看 Skill 选择过程</div>';
  });

  renderFlowMap();
  renderAgentCards();
  renderSkillRows();
  renderMcpTools();
})();
