import {
  AlertOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  CloudDownloadOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import {
  App,
  Button,
  Card,
  Col,
  Empty,
  Progress,
  Row,
  Segmented,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import { errorText } from '../error-text';
import { taskStatusLabel } from '../status';

const { Text, Title } = Typography;

const WINDOWS = [
  { label: '近 7 天', value: 7 },
  { label: '近 14 天', value: 14 },
  { label: '近 30 天', value: 30 },
];

type BadCase = {
  candidate_type: string;
  task_id: string;
  product_name: string;
  reason: string;
  detail: string;
  occurred_at: string;
};

const CANDIDATE_LABEL: Record<string, { color: string; label: string }> = {
  REVISION: { color: 'blue', label: '人工改写' },
  FAILED_TASK: { color: 'red', label: '任务失败' },
  OPEN_ISSUE: { color: 'orange', label: '未处理问题' },
};

export default function OnlinePage() {
  const { message } = App.useApp();
  const [days, setDays] = useState(7);
  const [online, setOnline] = useState<Record<string, any>>();
  const [cases, setCases] = useState<BadCase[]>([]);
  const [loading, setLoading] = useState(false);
  const latestRequest = useRef(0);

  const load = async (windowDays = days) => {
    const request = ++latestRequest.current;
    setLoading(true);
    try {
      const [onlineData, caseData] = await Promise.all([
        api.getEvalOnline(windowDays),
        api.getEvalBadCases(20),
      ]);
      if (request !== latestRequest.current) return;
      setOnline(onlineData);
      setCases(caseData.items || []);
    } catch (error: any) {
      if (request === latestRequest.current) message.error(errorText(error, '加载线上指标失败'));
    } finally {
      if (request === latestRequest.current) setLoading(false);
    }
  };

  useEffect(() => {
    void load(days);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days]);

  const mcp = online?.mcp || {};
  const tasks = online?.tasks || {};
  const gates = online?.gates?.by_status || {};
  const review = online?.review || {};
  const loadedDays = online?.window_days ?? days;
  const mcpAvailable = mcp.available === true;
  const daily: Array<{ date: string; count: number }> =
    (mcpAvailable ? mcp.daily_calls : tasks.daily_created) || [];
  const maxDaily = Math.max(1, ...daily.map((item) => item.count));

  const caseColumns: ColumnsType<BadCase> = [
    {
      title: '类型',
      dataIndex: 'candidate_type',
      width: 110,
      render: (value: string) => {
        const meta = CANDIDATE_LABEL[value] || { color: 'default', label: value };
        return <Tag color={meta.color}>{meta.label}</Tag>;
      },
    },
    { title: '任务', dataIndex: 'product_name', ellipsis: true },
    { title: '原因', dataIndex: 'reason', ellipsis: true },
    {
      title: '时间',
      dataIndex: 'occurred_at',
      width: 150,
      render: (value: string) => (value ? value.slice(0, 16).replace('T', ' ') : '—'),
    },
  ];

  return (
    <>
      <div className="page-toolbar">
        <div>
          <Title level={4} style={{ margin: 0 }}>
            线上监控
          </Title>
          <Text type="secondary">任务健康度、MCP 调用延迟与错误率、bad case 回流</Text>
        </div>
        <Space>
          <Segmented
            value={days}
            options={WINDOWS}
            onChange={(value) => setDays(Number(value))}
          />
          <Button icon={<ReloadOutlined />} onClick={() => load(days)}>
            刷新
          </Button>
        </Space>
      </div>

      <Spin spinning={loading}>
      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="MCP 调用量"
              value={mcpAvailable ? mcp.total_calls ?? 0 : '—'}
              prefix={<ThunderboltOutlined />}
            />
            <Text type="secondary">
              {mcpAvailable ? `近 ${loadedDays} 天累计` : '中台数据不可用'}
            </Text>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="调用错误率"
              value={mcpAvailable ? ((mcp.error_rate ?? 0) * 100).toFixed(2) : '—'}
              suffix={mcpAvailable ? '%' : undefined}
              prefix={<AlertOutlined />}
              valueStyle={{ color: (mcp.error_rate ?? 0) > 0.05 ? '#cf1322' : undefined }}
            />
            {mcpAvailable && <Text type="secondary">成功 {mcp.success_calls ?? 0} 次</Text>}
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="调用延迟 P95"
              value={mcpAvailable ? mcp.p95_ms ?? 0 : '—'}
              suffix={mcpAvailable ? 'ms' : undefined}
              prefix={<ClockCircleOutlined />}
            />
            {mcpAvailable && (
              <Text type="secondary">P50 {mcp.p50_ms ?? 0}ms · P99 {mcp.p99_ms ?? 0}ms</Text>
            )}
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="全量任务完成率"
              value={((tasks.completion_rate ?? 0) * 100).toFixed(2)}
              suffix="%"
              prefix={<CheckCircleOutlined />}
            />
            <Text type="secondary">
              共 {tasks.total ?? 0} 个 · 失败率 {((tasks.failure_rate ?? 0) * 100).toFixed(2)}%
            </Text>
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card title={mcpAvailable ? '每日调用量' : '每日新增任务'} extra={<Text type="secondary">{loadedDays} 天窗口</Text>}>
            {daily.length ? (
              <div style={{ display: 'grid', gap: 8 }}>
                {daily.map((item) => (
                  <div key={item.date} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <Text style={{ width: 92, fontSize: 12 }} type="secondary">
                      {item.date}
                    </Text>
                    <Progress
                      percent={Math.round((item.count / maxDaily) * 100)}
                      showInfo={false}
                      size="small"
                      strokeColor="#2f6f4f"
                      style={{ flex: 1, margin: 0 }}
                    />
                    <Text style={{ width: 40, textAlign: 'right', fontSize: 12 }}>{item.count}</Text>
                  </div>
                ))}
              </div>
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description={mcpAvailable ? '窗口内暂无调用' : '窗口内暂无新增任务'}
              />
            )}
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card title="高频工具" extra={<Text type="secondary">Top 5</Text>}>
            <Table
              size="small"
              rowKey="name"
              pagination={false}
              dataSource={mcp.top_tools || []}
              locale={{ emptyText: mcpAvailable ? '暂无调用记录' : '中台数据不可用' }}
              columns={[
                { title: '工具', dataIndex: 'name' },
                { title: '调用次数', dataIndex: 'count', width: 110 },
              ]}
            />
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card title="全量任务与 Gate">
            <Space direction="vertical" size={10} style={{ width: '100%' }}>
              <div>
                <Text type="secondary">任务状态</Text>
                <div style={{ marginTop: 6 }}>
                  <Space wrap>
                    {Object.entries(tasks.by_status || {}).map(([status, count]) => (
                      <Tag key={status} color={status === 'FAILED' ? 'red' : status === 'COMPLETED' ? 'green' : 'default'}>
                        {taskStatusLabel(status)} · {count as number}
                      </Tag>
                    ))}
                    {!Object.keys(tasks.by_status || {}).length ? <Text type="secondary">暂无任务</Text> : null}
                  </Space>
                </div>
              </div>
              <div>
                <Text type="secondary">Gate 状态</Text>
                <div style={{ marginTop: 6 }}>
                  <Space wrap>
                    {Object.entries(gates).map(([status, count]) => (
                      <Tag key={status} color={status === 'APPROVED' ? 'green' : 'gold'}>
                        {status} · {count as number}
                      </Tag>
                    ))}
                  </Space>
                </div>
              </div>
              <div>
                <Text type="secondary">未处理审核问题</Text>
                <div style={{ marginTop: 6 }}>
                  <Tag color={review.open_issues ? 'orange' : 'green'}>{review.open_issues ?? 0} 条</Tag>
                </div>
              </div>
            </Space>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card
            title="bad case 回流"
            extra={
              <Button
                type="link"
                icon={<CloudDownloadOutlined />}
                href="/api/eval/bad-cases/export?limit=200"
                target="_blank"
              >
                导出 CSV
              </Button>
            }
          >
            <Table
              size="small"
              rowKey={(row) => `${row.candidate_type}-${row.task_id}-${row.reason}`}
              pagination={false}
              dataSource={cases}
              columns={caseColumns}
              locale={{ emptyText: '暂无候选样本' }}
            />
            <Text type="secondary" style={{ display: 'block', marginTop: 8, fontSize: 12 }}>
              人工改写、失败任务、未处理问题会进入候选池，确认后再合并进评测集。
            </Text>
          </Card>
        </Col>
      </Row>
      </Spin>
    </>
  );
}
