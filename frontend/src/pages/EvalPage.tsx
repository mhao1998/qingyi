import {
  AlertOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  FileSearchOutlined,
  ReloadOutlined,
} from '@ant-design/icons';
import {
  App,
  Button,
  Card,
  Col,
  Descriptions,
  Empty,
  List,
  Row,
  Select,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { complianceStatusLabel, taskStatusLabel } from '../status';
import { errorText } from '../error-text';

const { Text, Title } = Typography;

export default function EvalPage() {
  const { message } = App.useApp();
  const [params] = useSearchParams();
  const [summary, setSummary] = useState<Record<string, any>>();
  const [overview, setOverview] = useState<Record<string, any>>();
  const [history, setHistory] = useState<any[]>([]);
  const [review, setReview] = useState<Record<string, any>>();
  const [ad, setAd] = useState<Record<string, any>>();
  const [tasks, setTasks] = useState<any[]>([]);
  const [selectedTask, setSelectedTask] = useState<string | undefined>(params.get('task') || undefined);
  const [taskEval, setTaskEval] = useState<Record<string, any>>();
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [summaryData, taskRows, overviewData, historyData] = await Promise.all([
        api.getEvalSummary(),
        api.listTasks(),
        api.getEvalTasksOverview(20),
        api.getEvalHistory(10),
      ]);
      setSummary(summaryData);
      setOverview(overviewData);
      setHistory(historyData.runs || []);
      setTasks(taskRows);
      setSelectedTask((current) =>
        current && taskRows.some((row) => row.id === current) ? current : taskRows[0]?.id,
      );
    } catch (error: any) {
      message.error(errorText(error, '加载评测数据失败'));
    } finally {
      setLoading(false);
    }
  };

  const loadTaskEval = async (taskId: string, notify = false) => {
    setRunning(true);
    try {
      setTaskEval(await api.getEvalTask(taskId));
      if (notify) message.success('评测完成');
    } catch (error: any) {
      setTaskEval(undefined);
      message.error(errorText(error, '评测失败'));
    } finally {
      setRunning(false);
    }
  };

  const runEvaluation = () => {
    if (!selectedTask) {
      message.warning('先选择一个任务');
      return;
    }
    void loadTaskEval(selectedTask, true);
  };

  useEffect(() => {
    if (!selectedTask) return;
    void loadTaskEval(selectedTask);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedTask]);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const productId = taskEval?.scope?.product_id as string | undefined;
  const productName = taskEval?.scope?.name as string | undefined;

  useEffect(() => {
    if (!productId) return;
    let cancelled = false;
    Promise.allSettled([
      api.getReviewAnalysis(productId),
      api.getAdDiagnosis(productId),
    ]).then(([reviewResult, adResult]) => {
      if (cancelled) return;
      setReview(reviewResult.status === 'fulfilled' ? reviewResult.value : undefined);
      setAd(adResult.status === 'fulfilled' ? adResult.value : undefined);
    });
    return () => {
      cancelled = true;
    };
  }, [productId]);

  const retrievalRows = useMemo(
    () =>
      Object.entries(summary?.retrieval || {}).map(([fusion, metrics]: any) => ({
        fusion,
        ...metrics,
      })),
    [summary],
  );

  const painRows = useMemo(
    () =>
      Object.entries(review?.pain_counts || {}).map(([pain, count]) => ({
        pain,
        count,
      })),
    [review],
  );

  const retrievalColumns: ColumnsType<any> = [
    { title: 'Fusion', dataIndex: 'fusion', width: 140 },
    { title: 'Recall@5', dataIndex: 'recall@5', width: 120 },
    { title: 'Precision@5', dataIndex: 'precision@5', width: 120 },
    { title: 'NDCG@5', dataIndex: 'ndcg@5', width: 120 },
    { title: 'MRR', dataIndex: 'mrr', width: 120 },
    { title: 'HitRate@5', dataIndex: 'hit_rate@5', width: 120 },
  ];

  const painColumns: ColumnsType<any> = [
    { title: '痛点', dataIndex: 'pain' },
    { title: '次数', dataIndex: 'count', width: 100 },
  ];

  const checkColumns: ColumnsType<any> = [
    { title: '检查项', dataIndex: 'name', width: 120 },
    { title: '实际值', dataIndex: 'value', width: 220 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 90,
      render: (value: string) => {
        const meta: Record<string, { color: string; label: string }> = {
          pass: { color: 'green', label: '通过' },
          warn: { color: 'orange', label: '有警告' },
          fail: { color: 'red', label: '不通过' },
          pending: { color: 'gold', label: '待补' },
        };
        const current = meta[value] || { color: 'default', label: value || '—' };
        return <Tag color={current.color}>{current.label}</Tag>;
      },
    },
    { title: '口径', dataIndex: 'hint' },
  ];

  const actionColor: Record<string, string> = {
    P0: 'red',
    P1: 'orange',
    P2: 'green',
  };

  return (
    <Spin spinning={loading}>
      <div className="page-toolbar">
        <div>
          <Title level={4} style={{ margin: 0 }}>
            评测与运营诊断
          </Title>
          <Text type="secondary">检索质量、证据链、评论归因、广告诊断</Text>
        </div>
        <Button icon={<ReloadOutlined />} onClick={load}>
          刷新
        </Button>
      </div>

      <Card
        title="① 选择评测对象"
        style={{ marginBottom: 16 }}
        extra={
          <Button type="primary" icon={<ExperimentOutlined />} loading={running} onClick={runEvaluation}>
            运行评测
          </Button>
        }
      >
        <Space wrap>
          <Select
            style={{ width: 420 }}
            value={selectedTask}
            onChange={(value) => {
              setSelectedTask(value);
              setTaskEval(undefined);
            }}
            placeholder="选择一个任务"
            options={tasks.map((task) => ({
              value: task.id,
              label: `${task.product_name || task.id} · ${taskStatusLabel(task.status)}`,
            }))}
          />
          <Text type="secondary">评测口径：证据链、Listing 结构、Lint、合规报告、人工 Gate</Text>
        </Space>
        {taskEval ? (
          <div style={{ marginTop: 14 }}>
            <Space wrap style={{ marginBottom: 8 }}>
              <Tag color="blue">任务</Tag>
              <Text strong>{taskEval.scope.name}</Text>
              <Text type="secondary">评测时间：{taskEval.evaluated_at}</Text>
            </Space>
            <Descriptions
              size="small"
              column={3}
              items={[
                { key: 'evidence', label: '证据条数', children: taskEval.metrics.evidence_count },
                {
                  key: 'listing',
                  label: 'Listing',
                  children: `${taskEval.metrics.listing_bullet_count} 条五点 / ${taskEval.metrics.listing_title_length} 字符`,
                },
                { key: 'lint', label: 'Lint 问题', children: taskEval.metrics.listing_lint_issues },
                {
                  key: 'compliance',
                  label: '合规',
                  children: complianceStatusLabel(taskEval.metrics.compliance_status),
                },
                { key: 'errors', label: '合规 ERROR', children: taskEval.metrics.compliance_errors },
                {
                  key: 'rules',
                  label: '审核规则',
                  children: `${taskEval.metrics.rule_count || 0} 条 · 命中 ${taskEval.metrics.hit_rule_count || 0}`,
                },
                {
                  key: 'images',
                  label: 'Listing 图片',
                  children: `${taskEval.metrics.image_count || 0} 张`,
                },
                {
                  key: 'gates',
                  label: 'Gate',
                  children: `${taskEval.metrics.gate_approved}/${taskEval.metrics.gate_total} 通过`,
                },
              ]}
            />
            <Table
              size="small"
              rowKey="name"
              pagination={false}
              style={{ marginTop: 8 }}
              dataSource={taskEval.checks}
              columns={checkColumns}
            />
          </div>
        ) : null}
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="任务总数"
              value={summary?.tasks?.total || 0}
              prefix={<ExperimentOutlined />}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="证据条数"
              value={summary?.quality?.evidence_count || 0}
              prefix={<FileSearchOutlined />}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="OPEN ERROR"
              value={summary?.review?.open_errors || 0}
              prefix={<AlertOutlined />}
              valueStyle={{ color: '#cf1322' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="数据规模（商品/竞品/评论）"
              value={`${summary?.data?.products || 0}/${summary?.data?.competitors || 0}/${summary?.data?.reviews || 0}`}
              prefix={<DatabaseOutlined />}
            />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={12}>
          <Card title="任务通过率与失败分布" extra={<Text type="secondary">近 {overview?.scope?.evaluated || 0} 个已完成任务</Text>}>
            <Space size={24} wrap>
              <Statistic title="通过率" value={((overview?.pass_rate || 0) * 100).toFixed(1)} suffix="%" />
              <Statistic title="通过 / 失败" value={`${overview?.passed || 0} / ${overview?.failed || 0}`} />
            </Space>
            <div style={{ marginTop: 12 }}>
              <Text type="secondary">失败类型：</Text>
              {(overview?.failure_distribution || []).length ? (
                (overview?.failure_distribution || []).map((item: any) => (
                  <Tag color="red" key={item.type}>
                    {item.type} · {item.count}
                  </Tag>
                ))
              ) : (
                <Tag color="green">无失败</Tag>
              )}
            </div>
            <div style={{ marginTop: 8 }}>
              <Text type="secondary">警告类型：</Text>
              {(overview?.warning_distribution || []).length ? (
                (overview?.warning_distribution || []).map((item: any) => (
                  <Tag color="gold" key={item.type}>
                    {item.type} · {item.count}
                  </Tag>
                ))
              ) : (
                <Tag>无警告</Tag>
              )}
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="最近评测运行" extra={<Text type="secondary">eval_result 落库</Text>}>
            <Table
              size="small"
              rowKey="run_id"
              pagination={false}
              dataSource={history || []}
              locale={{ emptyText: '暂无落库记录，用 --persist 跑一次评测' }}
              columns={[
                { title: '数据集', dataIndex: 'dataset', ellipsis: true },
                { title: '配置', dataIndex: 'variant', width: 130 },
                { title: '样本', dataIndex: 'cases', width: 80 },
                {
                  title: '通过率',
                  dataIndex: 'pass_rate',
                  width: 100,
                  render: (value: number) => `${(value * 100).toFixed(1)}%`,
                },
              ]}
            />
          </Card>
        </Col>
      </Row>

      <Card title="检索评测（全局，20 条 query）" style={{ marginTop: 16 }}>
        {retrievalRows.length ? (
          <Table
            size="small"
            rowKey="fusion"
            pagination={false}
            dataSource={retrievalRows}
            columns={retrievalColumns}
          />
        ) : (
          <Empty description="暂无检索评测数据" />
        )}
        <Text type="secondary">
          20 条 query / qrels；weighted 与 wrrf 排序质量最好，默认使用 weighted。
        </Text>
      </Card>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={12}>
          <Card
            title={`评论归因（${review?.product_name || productName || '当前任务商品'}）`}
            extra={
              review ? (
                <Tag color={review.source === 'fixture_reviews' ? 'green' : 'blue'}>
                  {review.source === 'fixture_reviews' ? '样例评论' : `候选推算 · ${review.confidence} 级`}
                </Tag>
              ) : null
            }
          >
            {review ? (
              <Space direction="vertical" style={{ width: '100%' }}>
                <Descriptions
                  size="small"
                  column={2}
                  items={[
                    { key: 'total', label: '评论数', children: review.total_reviews },
                    { key: 'negative', label: '差评率', children: `${(review.negative_rate * 100).toFixed(1)}%` },
                    { key: 'pain', label: '最大痛点', children: review.top_pain },
                    { key: 'praise', label: '最大赞美点', children: review.top_praise },
                  ]}
                />
                <Table
                  size="small"
                  rowKey="pain"
                  pagination={false}
                  dataSource={painRows}
                  columns={painColumns}
                />
                <List
                  size="small"
                  header={<Text strong>修补建议</Text>}
                  dataSource={review.recommendations || []}
                  renderItem={(item: string) => <List.Item>{item}</List.Item>}
                />
                {review.data_note ? (
                  <Text type="secondary" style={{ fontSize: 11 }}>{review.data_note}</Text>
                ) : null}
              </Space>
            ) : (
              <Empty description="暂无评论分析" />
            )}
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card
            title={`广告诊断（${productName || '当前任务商品'}）`}
            extra={
              ad ? (
                <Space>
                  <Tag color={ad.source === 'fixture_ad_report' ? 'green' : 'blue'}>
                    {ad.source === 'fixture_ad_report' ? '样例报表' : '候选推算 · C 级'}
                  </Tag>
                  <Tag>{ad.snapshot_date}</Tag>
                </Space>
              ) : null
            }
          >
            {ad ? (
              <Space direction="vertical" style={{ width: '100%' }}>
                <Descriptions
                  size="small"
                  column={2}
                  items={[
                    { key: 'ctr', label: 'CTR', children: `${(ad.metrics.ctr * 100).toFixed(2)}%` },
                    { key: 'cvr', label: 'CVR', children: `${(ad.metrics.cvr * 100).toFixed(1)}%` },
                    { key: 'acos', label: 'ACoS', children: `${(ad.metrics.acos * 100).toFixed(1)}%` },
                    { key: 'roas', label: 'ROAS', children: ad.metrics.roas },
                    { key: 'cpc', label: 'CPC', children: ad.metrics.cpc },
                    { key: 'cpa', label: 'CPA', children: ad.metrics.cpa },
                  ]}
                />
                <List
                  size="small"
                  header={<Text strong>动作建议</Text>}
                  dataSource={ad.actions || []}
                  renderItem={(item: any) => (
                    <List.Item>
                      <Space direction="vertical" size={0}>
                        <Space>
                          <Tag color={actionColor[item.priority] || 'blue'}>{item.priority}</Tag>
                          <Text strong>{item.action}</Text>
                        </Space>
                        <Text type="secondary">{item.reason}</Text>
                      </Space>
                    </List.Item>
                  )}
                />
                {ad.data_note ? (
                  <Text type="secondary" style={{ fontSize: 11 }}>{ad.data_note}</Text>
                ) : null}
              </Space>
            ) : (
              <Empty description="暂无广告诊断" />
            )}
          </Card>
        </Col>
      </Row>
    </Spin>
  );
}
