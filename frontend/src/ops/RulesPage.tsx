import { DownloadOutlined, ReloadOutlined } from '@ant-design/icons';
import {
  Alert,
  Button,
  Card,
  Input,
  Segmented,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from 'antd';
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { PageHead, StatGrid } from './ui';
import './ops.css';

const DATA = window.YF_DATA;

const TYPE: Record<string, { label: string; color: string }> = {
  max_length: { label: '字符上限', color: 'blue' },
  max_bytes: { label: '字节上限', color: 'blue' },
  count: { label: '数量', color: 'green' },
  forbidden: { label: '禁用词', color: 'red' },
  image: { label: '图片规范', color: 'blue' },
  video: { label: '视频规范', color: 'purple' },
  gating: { label: '类目门槛', color: 'gold' },
  disclosure: { label: '披露要求', color: 'default' },
};

// listing_lint 目前真正自动执行的规则类型；其余类型登记后由人工确认
const AUTO_TYPES = new Set(['max_length', 'max_bytes', 'forbidden']);

const PLATFORM_LABEL: Record<string, { label: string; site: string }> = {
  amazon: { label: 'Amazon US', site: 'US' },
  tiktok_shop: { label: 'TikTok Shop', site: 'US / TH' },
  shopee: { label: 'Shopee', site: 'TH / CN' },
};

const MAPPING = [
  ['max_length / max_bytes / count', '上架合规 · 第 3 关', 'listing_lint', 'ERROR'],
  ['forbidden', '上架合规 · 第 3 关', 'listing_lint / platform_compliance', 'ERROR'],
  ['image', '素材合格 · 第 2 关', 'image_plan / 素材检测', 'ERROR'],
  ['gating / 认证', '选品准入 + 上架合规', 'product_strategy / platform_compliance', 'ERROR'],
  ['disclosure', 'G4 人工终审', 'platform_compliance', 'WARNING'],
  ['IP / 商标 / 专利', '合规 · IP 初筛', 'ip_screening', 'ERROR / WARNING'],
];

export default function RulesPage() {
  const [params] = useSearchParams();
  const taskId = params.get('task') || '';
  const [activeKey, setActiveKey] = useState('amazon');
  const [type, setType] = useState('ALL');
  const [keyword, setKeyword] = useState('');
  const [rules, setRules] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [fallback, setFallback] = useState(false);
  const [task, setTask] = useState<any>(null);
  const [revision, setRevision] = useState(0);
  const [lintIssues, setLintIssues] = useState<any[]>([]);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    const run = async () => {
      setLoading(true);
      try {
        let platform = '';
        let taskData: any = null;
        let issues: any[] = [];
        let rev = 0;
        if (taskId) {
          const [stateData, taskRow] = await Promise.all([api.getState(taskId), api.getTask(taskId)]);
          taskData = taskRow;
          platform = taskRow.platform || '';
          issues = (stateData.state?.listing_draft?.lint_issues as any[]) || [];
          rev = stateData.state?.listing_draft?.content_revision || stateData.state?.content_revision || 0;
        }
        const data = await api.listRules(platform);
        if (cancelled) return;
        setTask(taskData);
        setLintIssues(issues);
        setRevision(rev);
        if (data?.rules?.length) {
          setRules(data.rules);
          setFallback(false);
          setActiveKey(platform || data.platforms?.[0] || 'amazon');
        } else {
          setRules([]);
          setFallback(true);
        }
      } catch {
        if (cancelled) return;
        setRules([]);
        setFallback(true);
        message.warning('规则接口不可用，展示内置示例规则包');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void run();
    return () => {
      cancelled = true;
    };
  }, [taskId, reloadKey]);

  const packs = useMemo(() => {
    if (!rules.length) return DATA.rulePacks;
    const groups = new Map<string, any[]>();
    rules.forEach((rule) => {
      const list = groups.get(rule.platform) || [];
      list.push(rule);
      groups.set(rule.platform, list);
    });
    return Array.from(groups.entries()).map(([platform, items]) => ({
      key: platform,
      label: PLATFORM_LABEL[platform]?.label || platform,
      platform,
      site: PLATFORM_LABEL[platform]?.site || '—',
      status: 'active',
      version: Math.max(...items.map((item) => Number(item.version) || 1)),
      verifiedAt: items.map((item) => item.verified_at).filter(Boolean).sort().pop() || '—',
      source: items[0]?.source || 'backend',
      rules: items.map((item) => ({
        id: item.id,
        type: item.type,
        value: item.value,
        statement: item.statement,
        verifiedAt: item.verified_at,
        version: item.version,
      })),
    }));
  }, [rules]);

  const activePack = packs.find((pack: any) => pack.key === activeKey) || packs[0];
  const activePacks = packs.filter((pack: any) => pack.status === 'active');
  const pendingPacks = packs.filter((pack: any) => pack.status !== 'active');
  const activeRules = activePack?.rules || [];

  const filtered = useMemo(
    () =>
      activeRules.filter((rule: any) => {
        if (type !== 'ALL' && rule.type !== type) return false;
        if (!keyword) return true;
        return `${rule.id} ${rule.statement} ${rule.value}`.toLowerCase().includes(keyword.toLowerCase());
      }),
    [activeRules, type, keyword],
  );

  const typeOptions = useMemo(() => {
    const counts: Record<string, number> = { ALL: activeRules.length };
    activeRules.forEach((rule: any) => {
      counts[rule.type] = (counts[rule.type] || 0) + 1;
    });
    return Object.keys(counts).map((key) => ({
      value: key,
      label: `${key === 'ALL' ? '全部规则' : TYPE[key]?.label || key} ${counts[key]}`,
    }));
  }, [activeRules]);

  const hits = useMemo(() => {
    if (taskId) {
      return lintIssues.map((issue, index) => ({
        id: `${issue.code || 'issue'}-${index}`,
        product: task?.product_name || taskId,
        productId: taskId,
        rule: issue.message,
        ruleId: issue.rule_id || issue.code || issue.field,
        result: issue.level === 'ERROR' ? 'FAIL' : 'WARN',
        stage: issue.field,
        at: `r${revision}`,
      }));
    }
    return DATA.ruleHits;
  }, [taskId, lintIssues, task, revision]);

  const hitCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    lintIssues.forEach((issue: any) => {
      const ruleId = issue.rule_id;
      if (ruleId) counts[ruleId] = (counts[ruleId] || 0) + 1;
    });
    return counts;
  }, [lintIssues]);

  const exportRules = () => {
    if (!activeRules.length) {
      message.warning('待接入规则包暂无可导出规则');
      return;
    }
    const lines = ['rule_id,type,value,statement,verified_at,version'].concat(
      activeRules.map(
        (rule: any) =>
          [rule.id, rule.type, `"${rule.value}"`, `"${rule.statement}"`, rule.verifiedAt, rule.version].join(','),
      ),
    );
    const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `yf-rules-${activePack.key}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
    message.success(`已导出 ${activeRules.length} 条规则`);
  };

  return (
    <div className="ops-page">
      <PageHead
        eyebrow="RULE PACKS"
        title="平台规则库"
        sub={
          fallback
            ? '规则接口不可用，当前展示内置示例；后端恢复后自动切换为 compliance_rule 真实规则。'
            : `规则来自 compliance_rule 表（${rules.length} 条），按平台版本化管理。`
        }
        actions={
          <>
            <Button icon={<DownloadOutlined />} onClick={exportRules}>
              导出规则包
            </Button>
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => setReloadKey((key) => key + 1)}>
              刷新规则
            </Button>
          </>
        }
      />

      {taskId ? (
        <Alert
          type={lintIssues.some((issue) => issue.level === 'ERROR') ? 'warning' : 'success'}
          showIcon
          style={{ marginBottom: 14 }}
          message={`任务 ${taskId} · ${task?.platform || 'amazon'}/${task?.site || 'US'} · Listing r${revision}`}
          description={`当前 Listing 命中 ${lintIssues.length} 条 lint 问题（${
            lintIssues.filter((issue) => issue.level === 'ERROR').length
          } ERROR），明细见下方「最近命中记录」。`}
          action={
            <Link className="btn" to={`/tasks/${taskId}`}>
              返回任务
            </Link>
          }
        />
      ) : null}

      <StatGrid
        items={[
          {
            label: '生效规则包',
            value: activePacks.length,
            suffix: '个',
            meta: `共 ${packs.length} 个平台/站点`,
          },
          {
            label: '规则条目',
            value: activePacks.reduce((sum: number, pack: any) => sum + pack.rules.length, 0),
            suffix: '条',
            meta: '字符 / 禁词 / 图片 / 类目 / 披露',
          },
          {
            label: '最近校验',
            value: activePacks.map((pack: any) => pack.verifiedAt).sort().pop() || '—',
            meta: '规则带 verified_at 与 version',
          },
          {
            label: '待接入站点',
            value: pendingPacks.length,
            suffix: '个',
            meta: '规则包未覆盖的站点会列在这里',
          },
        ]}
      />

      <Card title="规则包" style={{ marginBottom: 14 }}>
        <div className="ops-pack-grid">
          {packs.map((pack: any) => (
            <div
              key={pack.key}
              className={`ops-pack-card ${pack.key === activeKey ? 'is-active' : ''} ${
                pack.status !== 'active' ? 'is-pending' : ''
              }`}
              onClick={() => {
                setActiveKey(pack.key);
                setType('ALL');
                setKeyword('');
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                <strong>{pack.label}</strong>
                <Tag color={pack.status === 'active' ? 'green' : 'gold'}>
                  {pack.status === 'active' ? `v${pack.version}` : '待接入'}
                </Tag>
              </div>
              <div style={{ marginTop: 4, fontSize: 11, color: '#5c6862' }}>
                {pack.platform} · {pack.site} · {pack.rules.length} 条规则
              </div>
              <div style={{ marginTop: 5, fontSize: 10, color: '#8a948e' }}>
                校验 {pack.verifiedAt} · {pack.source}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card
        title={`${activePack?.label || '规则包'} · 规则明细`}
        extra={
          <Tag color={activePack?.status === 'active' ? 'green' : 'gold'}>
            {activePack?.status === 'active' ? `v${activePack?.version}` : '待接入'}
          </Tag>
        }
        style={{ marginBottom: 14 }}
      >
        {activePack?.status !== 'active' ? (
          <Alert
            type="warning"
            showIcon
            message={`${activePack?.label || '规则包'} 待接入`}
            description="需要从官方文档 / 知虾整理标题、禁词、图片、类目门槛后导入。"
            action={
              <Button size="small" onClick={() => message.info('已创建规则采集任务（演示）')}>
                登记采集任务
              </Button>
            }
          />
        ) : (
          <>
            <Space wrap style={{ marginBottom: 12 }}>
              <Segmented value={type} onChange={(value) => setType(String(value))} options={typeOptions} />
              <Input.Search
                allowClear
                placeholder="搜索规则 ID / 说明 / 值"
                style={{ width: 260 }}
                value={keyword}
                onChange={(event) => setKeyword(event.target.value)}
              />
              <Typography.Text type="secondary">
                显示 {filtered.length} / {activeRules.length} 条
              </Typography.Text>
            </Space>
            <Table
              rowKey="id"
              size="small"
              loading={loading}
              pagination={{ pageSize: 8, showSizeChanger: false }}
              dataSource={filtered}
              columns={[
                {
                  title: '规则 ID',
                  dataIndex: 'id',
                  width: 300,
                  render: (value: string) => <span className="ops-mono">{value}</span>,
                },
                {
                  title: '类型',
                  dataIndex: 'type',
                  width: 110,
                  render: (value: string) => <Tag color={TYPE[value]?.color}>{TYPE[value]?.label || value}</Tag>,
                },
                {
                  title: '要求值',
                  dataIndex: 'value',
                  width: 180,
                  render: (value: string) => (
                    <span className="ops-mono" style={{ fontSize: 11 }}>
                      {value}
                    </span>
                  ),
                },
                { title: '说明', dataIndex: 'statement' },
                { title: '校验', dataIndex: 'verifiedAt', width: 90 },
                { title: '版本', dataIndex: 'version', width: 70, render: (value: number) => `v${value}` },
                {
                  key: 'enforced',
                  title: '执行方式',
                  width: 110,
                  render: (_: any, rule: any) =>
                    AUTO_TYPES.has(rule.type) ? (
                      <Tag color="green">自动校验</Tag>
                    ) : (
                      <Tag color="blue">人工确认</Tag>
                    ),
                },
                {
                  key: 'hits',
                  title: taskId ? '本任务命中' : '命中',
                  width: 100,
                  render: (_: any, rule: any) =>
                    taskId ? (
                      hitCounts[rule.id] ? (
                        <Tag color="red">{hitCounts[rule.id]} 次</Tag>
                      ) : (
                        <Tag color="green">通过</Tag>
                      )
                    ) : (
                      <Typography.Text type="secondary">—</Typography.Text>
                    ),
                },
              ]}
            />
          </>
        )}
      </Card>

      <Card title="规则 → 判定位置" style={{ marginBottom: 14 }}>
        <Table
          rowKey={(row: any) => row[0]}
          size="small"
          pagination={false}
          dataSource={MAPPING}
          columns={[
            { title: '规则类型', dataIndex: 0, render: (value: string) => <Tag>{value}</Tag> },
            { title: '判定关卡', dataIndex: 1 },
            { title: '执行 Skill / 模块', dataIndex: 2, render: (value: string) => <span className="ops-mono">{value}</span> },
            {
              title: '级别',
              dataIndex: 3,
              render: (value: string) => <Tag color={value.includes('ERROR') ? 'red' : 'gold'}>{value}</Tag>,
            },
          ]}
        />
      </Card>

      <Card
        title="最近命中记录"
        extra={taskId ? <Tag color="green">任务真实命中</Tag> : <Tag color="blue">演示数据</Tag>}
      >
        <Table
          rowKey="id"
          size="small"
          pagination={false}
          dataSource={hits}
          columns={[
            {
              title: '商品',
              dataIndex: 'product',
              render: (value: string, record: any) => (
                <div>
                  <strong style={{ fontSize: 12 }}>{value}</strong>
                  <div className="ops-mono">{record.productId}</div>
                </div>
              ),
            },
            {
              title: '规则',
              dataIndex: 'rule',
              render: (value: string, record: any) => (
                <div>
                  {value}
                  <div className="ops-mono">{record.ruleId}</div>
                </div>
              ),
            },
            {
              title: '结果',
              dataIndex: 'result',
              width: 90,
              render: (value: string) => (
                <Tag color={value === 'PASS' ? 'green' : value === 'FAIL' ? 'red' : 'gold'}>{value}</Tag>
              ),
            },
            { title: '关卡', dataIndex: 'stage', width: 110 },
            { title: '时间', dataIndex: 'at', width: 110 },
            {
              title: '操作',
              width: 90,
              render: (_: any, record: any) =>
                taskId ? (
                  <Link to={`/tasks/${taskId}`}>查看任务</Link>
                ) : (
                  <Link to={`/qualification?product=${record.productId}`}>查看判定</Link>
                ),
            },
          ]}
        />
      </Card>
    </div>
  );
}
