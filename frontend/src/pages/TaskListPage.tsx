import { DeleteOutlined, PlusOutlined, PlayCircleOutlined, ReloadOutlined, StopOutlined } from '@ant-design/icons';
import {
  Alert,
  Button,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { taskStatusColor, taskStatusLabel } from '../status';
import type { Task } from '../types';

const { Text } = Typography;

const GATE_NAMES: Record<string, string> = {
  G1: '选题确认',
  G2: '方案确认',
  G3: '素材任务',
  G4: '内容审核',
};

function gateProgress(task: Task): string {
  if (task.status === 'COMPLETED') return '4/4 · 已完成';
  if (task.status === 'REVIEW_STALE') return '4/4 · 待复审';
  if (task.status === 'CANCELLED') return '—';
  const gateMatch = /^gate_g([1-4])$/.exec(task.current_node || '');
  if (gateMatch) return `${gateMatch[1]}/4 · ${GATE_NAMES[`G${gateMatch[1]}`]}`;
  const byNode: Record<string, string> = {
    selection_insight: '0/4 · 选品洞察',
    product_brief: '1/4 · 产品方案',
    listing_creation: '2/4 · Listing 创作',
    material_matching: '3/4 · 素材匹配',
    compliance_review: '3/4 · 合规审核',
    finalize: '4/4 · 完成',
  };
  return byNode[task.current_node] || (task.status === 'CREATED' ? '0/4 · 未开始' : '—');
}

function gateNumber(task: Task): number {
  if (task.status === 'COMPLETED') return 4;
  if (task.status === 'CANCELLED') return 0;
  const gateMatch = /^gate_g([1-4])$/.exec(task.current_node || '');
  if (gateMatch) return Number(gateMatch[1]);
  const byNode: Record<string, number> = {
    selection_insight: 0,
    product_brief: 1,
    listing_creation: 2,
    material_matching: 3,
    compliance_review: 3,
    finalize: 4,
  };
  return byNode[task.current_node] ?? 0;
}

function currentAgent(task: Task): string {
  if (task.status === 'CANCELLED') return '—';
  if (task.status === 'REVIEW_STALE') return '审核已过期';
  if (task.status === 'COMPLETED') return '已完成';
  const node = task.current_node || '';
  if (node.startsWith('gate_')) return '等待人工';
  if (node === 'selection_insight' || node === 'product_brief') return '选品洞察';
  if (node === 'listing_creation') return 'Listing 创作';
  if (node.startsWith('material_')) return '素材匹配（RAG）';
  if (node === 'compliance_review') return '合规审核';
  if (node === 'finalize') return '系统';
  return node || '—';
}

const sourceLabel = (task: Task) => (task.candidate_id ? '选品采集' : '手工创建');

export default function TaskListPage() {
  const navigate = useNavigate();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm();

  const load = async () => {
    setLoading(true);
    try {
      setTasks(await api.listTasks());
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '加载任务失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const createTask = async () => {
    try {
      const values = await form.validateFields();
      const asins = String(values.competitor_asins || '')
        .split(',')
        .map((item: string) => item.trim())
        .filter(Boolean);
      const task = await api.createTask({ ...values, competitor_asins: asins });
      message.success('任务已创建');
      setOpen(false);
      form.resetFields();
      navigate(`/tasks/${task.id}`);
    } catch (error: any) {
      if (error?.errorFields) return;
      message.error(error?.response?.data?.detail || '创建任务失败');
    }
  };

  const runTask = async (id: string) => {
    try {
      await api.runTask(id);
      message.success('已启动，进入当前 Gate');
      navigate(`/tasks/${id}`);
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '启动失败');
    }
  };

  const cancelTask = async (id: string) => {
    try {
      await api.cancelTask(id);
      message.success('任务已取消');
      load();
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '取消失败');
    }
  };

  const removeTask = async (id: string) => {
    try {
      await api.deleteTask(id);
      message.success('任务已删除');
      setTasks((current) => current.filter((task) => task.id !== id));
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '删除失败');
    }
  };

  const columns: ColumnsType<Task> = [
    {
      title: '任务',
      dataIndex: 'id',
      width: 200,
      render: (value: string, record) => (
        <Space direction="vertical" size={0}>
          <Text strong>{record.product_name || '未命名商品'}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {value}
          </Text>
        </Space>
      ),
    },
    {
      title: '平台/站点',
      width: 110,
      render: (_, record) => `${record.platform} / ${record.site}`,
    },
    {
      title: '来源',
      width: 90,
      render: (_, record) => (
        <Tag color={record.candidate_id ? 'blue' : 'default'}>{sourceLabel(record)}</Tag>
      ),
    },
    { title: '类目', dataIndex: 'category', width: 80 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (value: string) => (
        <Tag color={taskStatusColor(value)}>{taskStatusLabel(value)}</Tag>
      ),
    },
    {
      title: 'Gate 进度',
      width: 170,
      render: (_, record) => {
        const done = gateNumber(record);
        return (
          <Space size={6}>
            <Text type="secondary">{gateProgress(record)}</Text>
            <span style={{ display: 'inline-flex', gap: 3 }}>
              {[1, 2, 3, 4].map((index) => (
                <i
                  key={index}
                  style={{
                    width: 6,
                    height: 6,
                    borderRadius: 3,
                    background: index <= done ? 'var(--jade)' : 'var(--line-strong)',
                  }}
                />
              ))}
            </span>
          </Space>
        );
      },
    },
    {
      title: '当前 Agent',
      width: 130,
      render: (_, record) => currentAgent(record),
    },
    {
      title: '返工轮次',
      dataIndex: 'content_revision',
      width: 80,
      render: (value: number) => `r${value}`,
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      width: 140,
      render: (value: string) => value?.replace('T', ' ').slice(0, 19),
    },
    {
      title: '操作',
      width: 270,
      fixed: 'right',
      onCell: () => ({
        onClick: (event: any) => event.stopPropagation(),
      }),
      render: (_, record) => {
        const locked = record.status === 'RUNNING';
        const cancelled = record.status === 'CANCELLED';
        const completed = record.status === 'COMPLETED';
        return (
          <Space size={4}>
            <Button size="small" onClick={() => navigate(`/tasks/${record.id}`)}>
              查看
            </Button>
            <Button
              size="small"
              type="primary"
              icon={<PlayCircleOutlined />}
              disabled={cancelled}
              onClick={() => runTask(record.id)}
            >
              运行
            </Button>
            {!cancelled && !completed ? (
              <Popconfirm
                title="取消这个任务？"
                description="取消后不能再运行或恢复 Gate，记录会保留。"
                okText="确认取消"
                cancelText="再想想"
                onConfirm={() => cancelTask(record.id)}
              >
                <Button size="small" icon={<StopOutlined />} disabled={locked}>
                  取消
                </Button>
              </Popconfirm>
            ) : null}
            <Popconfirm
              title="删除这个任务？"
              description="任务、事件、证据和 Checkpoint 都会删除，不可恢复。"
              okText="删除"
              okButtonProps={{ danger: true }}
              cancelText="取消"
              onConfirm={() => removeTask(record.id)}
            >
              <Button
                size="small"
                danger
                type="text"
                title="删除任务"
                icon={<DeleteOutlined />}
                disabled={locked}
              />
            </Popconfirm>
          </Space>
        );
      },
    },
  ];

  const waiting = tasks.filter((task) => task.status === 'WAITING_GATE');

  return (
    <div>
      <div className="page-head">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-dot" />
            TASKS
          </div>
          <h1>商品任务</h1>
          <p className="page-sub">选品候选进入后，4 个 Agent 逐个产出；人工只在 G1-G4 确认，不填价格/文案</p>
        </div>
        <div className="page-actions">
          <Space>
            <Button icon={<ReloadOutlined />} onClick={load}>
              刷新
            </Button>
            <Button onClick={() => setOpen(true)}>
              调试 fixture
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/selection')}>
              从选品创建
            </Button>
          </Space>
        </div>
      </div>

      {waiting.length ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message={`有 ${waiting.length} 个任务在等你确认`}
          description={
            <Space wrap>
              {waiting.map((task) => (
                <Button
                  key={task.id}
                  size="small"
                  type="link"
                  onClick={() => navigate(`/tasks/${task.id}`)}
                >
                  {task.product_name || task.id} · {String(task.current_node || '').replace('gate_', '').toUpperCase()}
                </Button>
              ))}
            </Space>
          }
        />
      ) : null}

      <Table
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={tasks}
        scroll={{ x: 1380 }}
        pagination={{ pageSize: 10 }}
        onRow={(record) => ({
          onClick: () => navigate(`/tasks/${record.id}`),
          style: { cursor: 'pointer' },
        })}
      />

      <Modal
        title="新建商品任务（Amazon 演示链路）"
        open={open}
        onCancel={() => setOpen(false)}
        onOk={createTask}
        okText="创建并运行"
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="这条任务读取内置 fixtures，不读取下面的商品名/ASIN"
          description="数据来自 backend/app/fixtures：2 个商品、6 个竞品、60 条评论、3 个供应商。平台/站点只做任务标签，不会切换数据源。真实泰国候选请从「选品采集」发起。"
          action={
            <Button size="small" onClick={() => { setOpen(false); navigate('/selection'); }}>
              去选品采集
            </Button>
          }
        />
        <Form
          form={form}
          layout="vertical"
          initialValues={{
            platform: 'amazon',
            site: 'US',
            locale: 'en-US',
            category: 'home',
            product_name: 'Foldable Storage Box 60L',
            competitor_asins: 'B0DEMO1001,B0DEMO1002',
          }}
        >
          <Form.Item name="platform" label="平台" rules={[{ required: true }]}>
            <Select
              options={[
                { value: 'amazon', label: 'Amazon' },
                { value: 'tiktok_shop', label: 'TikTok Shop' },
                { value: 'shopee', label: 'Shopee' },
                { value: 'shopify', label: 'Shopify' },
              ]}
            />
          </Form.Item>
          <Space style={{ display: 'flex' }} align="start">
            <Form.Item name="site" label="站点" rules={[{ required: true }]}>
              <Input style={{ width: 120 }} />
            </Form.Item>
            <Form.Item name="locale" label="语言" rules={[{ required: true }]}>
              <Input style={{ width: 120 }} />
            </Form.Item>
            <Form.Item name="category" label="类目" rules={[{ required: true }]}>
              <Input style={{ width: 160 }} />
            </Form.Item>
          </Space>
          <Form.Item name="product_name" label="商品名称（仅记录）">
            <Input />
          </Form.Item>
          <Form.Item name="competitor_asins" label="竞品 ASIN（仅记录，不参与取数）">
            <Input />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
