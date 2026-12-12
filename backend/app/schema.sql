-- YF-LISTING 核心数据模型
-- 约定：JSON 字段统一用 TEXT；时间统一用 ISO 字符串或 CURRENT_TIMESTAMP。

-- ============ 任务与运行时 ============

CREATE TABLE IF NOT EXISTS listing_task (
    id TEXT PRIMARY KEY,
    platform TEXT NOT NULL,
    site TEXT NOT NULL,
    locale TEXT NOT NULL,
    category TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'NEW_PRODUCT',
    data_source TEXT NOT NULL DEFAULT 'MANUAL',
    product_name TEXT,
    competitor_asins_json TEXT NOT NULL DEFAULT '[]',
    candidate_json TEXT,
    status TEXT NOT NULL DEFAULT 'CREATED',
    current_node TEXT NOT NULL DEFAULT 'CREATED',
    content_revision INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS task_gate (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    gate_code TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'WAITING',
    resume_payload_json TEXT NOT NULL DEFAULT '{}',
    approved_by TEXT,
    approved_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, gate_code),
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

-- 平台账号：管理端登录与 Gate 审批身份来源
CREATE TABLE IF NOT EXISTS app_user (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT,
    role TEXT NOT NULL DEFAULT 'OPERATOR',
    password_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_app_user_username ON app_user(username);

CREATE TABLE IF NOT EXISTS run_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    node TEXT NOT NULL,
    event_type TEXT NOT NULL,
    status TEXT NOT NULL,
    input_summary TEXT,
    output_summary TEXT,
    error TEXT,
    duration_ms INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE INDEX IF NOT EXISTS idx_run_event_task ON run_event(task_id, id);

CREATE TABLE IF NOT EXISTS idempotency_key (
    key TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    action TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS staged_change (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    change_type TEXT NOT NULL,
    target_id TEXT,
    payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'STAGED',
    created_by TEXT,
    approved_by TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    applied_at TEXT,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

-- ============ 商品与市场 ============

CREATE TABLE IF NOT EXISTS product (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT,
    brand TEXT,
    platform TEXT,
    attributes_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS product_fact (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    fact_type TEXT NOT NULL,
    name TEXT NOT NULL,
    value TEXT NOT NULL,
    unit TEXT,
    source TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES product(id)
);

CREATE TABLE IF NOT EXISTS market_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    site TEXT NOT NULL,
    category TEXT NOT NULL,
    snapshot_date TEXT NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    source TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS competitor (
    id TEXT PRIMARY KEY,
    product_id TEXT,
    platform TEXT NOT NULL,
    site TEXT NOT NULL,
    asin TEXT NOT NULL,
    brand TEXT,
    title TEXT,
    url TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS competitor_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor_id TEXT NOT NULL,
    snapshot_date TEXT NOT NULL,
    price REAL,
    rating REAL,
    review_count INTEGER,
    bsr INTEGER,
    bullets_json TEXT NOT NULL DEFAULT '[]',
    source TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (competitor_id) REFERENCES competitor(id)
);

CREATE TABLE IF NOT EXISTS review_sample (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor_id TEXT NOT NULL,
    rating INTEGER NOT NULL,
    title TEXT,
    body TEXT NOT NULL,
    review_date TEXT,
    verified INTEGER NOT NULL DEFAULT 0,
    source TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (competitor_id) REFERENCES competitor(id)
);

CREATE TABLE IF NOT EXISTS keyword_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT,
    platform TEXT NOT NULL,
    site TEXT NOT NULL,
    keyword TEXT NOT NULL,
    search_volume INTEGER,
    supply_demand REAL,
    growth REAL,
    source TEXT,
    snapshot_date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============ 证据与产品方案 ============

CREATE TABLE IF NOT EXISTS evidence_item (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_url TEXT,
    snapshot_date TEXT,
    locator TEXT,
    quote TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 1.0,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE INDEX IF NOT EXISTS idx_evidence_task ON evidence_item(task_id, evidence_type);

CREATE TABLE IF NOT EXISTS claim (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    field TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'UNVERIFIED',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS claim_evidence (
    claim_id TEXT NOT NULL,
    evidence_id TEXT NOT NULL,
    PRIMARY KEY (claim_id, evidence_id),
    FOREIGN KEY (claim_id) REFERENCES claim(id),
    FOREIGN KEY (evidence_id) REFERENCES evidence_item(id)
);

CREATE TABLE IF NOT EXISTS product_brief (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    brief_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'DRAFT',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, version),
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS product_brief_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    before_json TEXT NOT NULL,
    after_json TEXT NOT NULL,
    changed_fields_json TEXT NOT NULL DEFAULT '[]',
    operator TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS supplier (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    platform TEXT,
    location TEXT,
    verified INTEGER NOT NULL DEFAULT 0,
    trust_score REAL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS supplier_quote (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    price REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'CNY',
    moq INTEGER,
    lead_time_days INTEGER,
    shipping_cost REAL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES supplier(id)
);

CREATE TABLE IF NOT EXISTS sampling_task (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    sample_round INTEGER NOT NULL DEFAULT 1,
    due_date TEXT,
    result_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES listing_task(id),
    FOREIGN KEY (supplier_id) REFERENCES supplier(id)
);

-- ============ 内容与素材 ============

CREATE TABLE IF NOT EXISTS listing_draft (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    content_revision INTEGER NOT NULL,
    platform TEXT NOT NULL,
    locale TEXT NOT NULL,
    draft_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'DRAFT',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, content_revision, platform, locale),
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS compliance_rule (
    id TEXT PRIMARY KEY,
    platform TEXT NOT NULL,
    rule_type TEXT NOT NULL,
    value TEXT NOT NULL,
    statement TEXT NOT NULL,
    source TEXT,
    verified_at TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS material_asset (
    id TEXT PRIMARY KEY,
    product_id TEXT,
    asset_type TEXT NOT NULL,
    object_key TEXT NOT NULL,
    width INTEGER,
    height INTEGER,
    duration_ms INTEGER,
    tags_json TEXT NOT NULL DEFAULT '[]',
    index_status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS material_need (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    content_revision INTEGER NOT NULL,
    need_id TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    query TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, content_revision, need_id),
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS material_match (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    need_id TEXT NOT NULL,
    asset_type TEXT NOT NULL,
    material_id TEXT,
    rerank_score REAL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS material_review (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    need_id TEXT NOT NULL,
    material_id TEXT,
    status TEXT NOT NULL,
    reviewer TEXT NOT NULL DEFAULT 'operator',
    note TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (task_id, need_id),
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS media_process_task (
    id TEXT PRIMARY KEY,
    asset_id TEXT,
    status TEXT NOT NULL DEFAULT 'PENDING',
    current_step TEXT,
    input_mode TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS media_process_step (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    step_code TEXT NOT NULL,
    step_order INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    artifact_json TEXT NOT NULL DEFAULT '{}',
    error TEXT,
    started_at TEXT,
    finished_at TEXT,
    UNIQUE (task_id, step_code),
    FOREIGN KEY (task_id) REFERENCES media_process_task(id)
);

-- ============ 审核与运营 ============

CREATE TABLE IF NOT EXISTS review_run (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    content_revision INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS review_issue (
    id TEXT PRIMARY KEY,
    review_run_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    issue_type TEXT NOT NULL,
    level TEXT NOT NULL,
    target_field TEXT,
    target_need_id TEXT,
    responsible_node TEXT,
    message TEXT NOT NULL,
    suggestion TEXT,
    evidence_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'OPEN',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (review_run_id) REFERENCES review_run(id),
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS compliance_report (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    content_revision INTEGER NOT NULL,
    report_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS ad_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    snapshot_date TEXT NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    source TEXT,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS metric_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    snapshot_date TEXT NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    source TEXT,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

CREATE TABLE IF NOT EXISTS iteration_suggestion (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    type TEXT NOT NULL,
    suggestion TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'P2',
    status TEXT NOT NULL DEFAULT 'OPEN',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES listing_task(id)
);

-- ============ 评测 ============

CREATE TABLE IF NOT EXISTS eval_case (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    platform TEXT,
    category TEXT,
    input_json TEXT NOT NULL,
    expected_json TEXT NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS eval_result (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    passed INTEGER NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id) REFERENCES eval_case(id)
);

-- ============ 幂等 seed 用的自然键 ============

CREATE UNIQUE INDEX IF NOT EXISTS uk_product_fact
    ON product_fact(product_id, name, version);

CREATE UNIQUE INDEX IF NOT EXISTS uk_competitor_snapshot
    ON competitor_snapshot(competitor_id, snapshot_date);

CREATE UNIQUE INDEX IF NOT EXISTS uk_review_sample
    ON review_sample(competitor_id, review_date, title);

CREATE UNIQUE INDEX IF NOT EXISTS uk_supplier_quote
    ON supplier_quote(supplier_id, product_name, moq);

CREATE UNIQUE INDEX IF NOT EXISTS uk_keyword_snapshot
    ON keyword_snapshot(product_id, platform, site, keyword);

-- ============ 准入队列：选品提交准入 → 合格判定，跨端共享 ============

CREATE TABLE IF NOT EXISTS candidate_queue (
    candidate_id TEXT PRIMARY KEY,
    source TEXT NOT NULL DEFAULT '选品池',
    queued_by TEXT NOT NULL DEFAULT 'operator',
    queued_at TEXT NOT NULL
);

-- ============ 真实候选的合格判定结论（Priceza 候选池） ============

CREATE TABLE IF NOT EXISTS candidate_decision (
    candidate_id TEXT PRIMARY KEY,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    operator TEXT NOT NULL DEFAULT 'operator',
    decided_at TEXT NOT NULL
);

-- ============ Amazon 单品上架包运行记录 ============

CREATE TABLE IF NOT EXISTS amazon_run (
    id TEXT PRIMARY KEY,
    product_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    operator TEXT,
    created_at TEXT NOT NULL,
    reviewed_at TEXT,
    review_note TEXT,
    compliance_status TEXT,
    keyword_coverage REAL,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_amazon_run_created ON amazon_run(created_at DESC);

-- ============ Amazon 图片素材（来源 / 授权 / 合规） ============

CREATE TABLE IF NOT EXISTS amazon_image (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    object_key TEXT NOT NULL,
    source_url TEXT,
    source_site TEXT NOT NULL DEFAULT 'upload',
    license_status TEXT NOT NULL DEFAULT 'unknown',
    sha256 TEXT NOT NULL UNIQUE,
    width INTEGER,
    height INTEGER,
    check_status TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_amazon_image_created ON amazon_image(created_at DESC);
