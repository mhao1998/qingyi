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
import { useEffect, useState } from 'react';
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

  const load = async (window = days) => {
    setLoading(true);
    try {
      const [onlineData, caseData] = await Promise.all([
        api.getEvalOnline(window),
        api.getEvalBadCases(20),
      ]);
      setOnline(onlineData);
      setCases(caseData.items || []);
    } catch (error: any) {
      message.error(errorText(error, '加载线上指标失败'));
    } finally {
      setLoading(false);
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
  const daily: Array<{ date: string; count: number }> = mcp.daily_calls || tasks.daily_created || [];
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
    <Spin spinning={loading}>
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

      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="MCP 调用量"
              value={mcp.total_calls ?? 0}
              prefix={<ThunderboltOutlined />}
            />
            <Text type="secondary">
              {mcp.available === false ? '中台不可用，仅展示任务侧' : `近 ${days} 天累计`}
            </Text>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="调用错误率"
              value={((mcp.error_rate ?? 0) * 100).toFixed(2)}
              suffix="%"
              prefix={<AlertOutlined />}
              valueStyle={{ color: (mcp.error_rate ?? 0) > 0.05 ? '#cf1322' : undefined }}
            />
            <Text type="secondary">成功 {mcp.success_calls ?? 0} 次</Text>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="调用延迟 P95"
              value={mcp.p95_ms ?? 0}
              suffix="ms"
              prefix={<ClockCircleOutlined />}
            />
            <Text type="secondary">
              P50 {mcp.p50_ms ?? 0}ms · P99 {mcp.p99_ms ?? 0}ms
            </Text>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="任务完成率"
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
          <Card title="每日调用量" extra={<Text type="secondary">{days} 天窗口</Text>}>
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
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="窗口内暂无调用" />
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
              locale={{ emptyText: '暂无调用记录' }}
              columns={[
                { title: '工具', dataIndex: 'name' },
                { title: '调用次数', dataIndex: 'count', width: 110 },
              ]}
            />
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card title="任务与 Gate">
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
  );
}
