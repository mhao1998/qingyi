import { DeleteOutlined, PlusOutlined, PlayCircleOutlined, ReloadOutlined, StopOutlined } from '@ant-design/icons';
import {
  Alert,
  App,
  Button,
  Form,
  Input,
  Modal,
  Popconfirm,
  Radio,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { taskStatusColor, taskStatusLabel } from '../status';
import { currentAgent, gateNumber, gateProgress, gateShort } from '../task-progress';
import type { Task } from '../types';
import { errorText } from '../error-text';

const { Text } = Typography;

function sourceLabel(task: Task) {
  if (task.candidate_id) return '选品采集';
  return task.data_source === 'FIXTURE' ? '演示 fixtures' : '手工创建';
}

const PAGE_SIZE = 10;

export default function TaskListPage() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState('');
  const [revision, setRevision] = useState(0);
  const reload = () => setRevision((value) => value + 1);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [form] = Form.useForm();
  const dataSource = Form.useWatch('data_source', form);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setFailed(false);
    api.listTasksPage(PAGE_SIZE, (page - 1) * PAGE_SIZE, keyword).then((result) => {
      if (!active) return;
      setTasks(result.items);
      setTotal(result.total);
      // 删掉最后一条后当前页会空，自动回退一页
      if (!result.items.length && page > 1) setPage(page - 1);
    }).catch((error) => {
      if (!active) return;
      setTasks([]);
      setFailed(true);
      setTotal(0);
      message.error(errorText(error, '加载任务失败'));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [page, keyword, revision]);

  const createTask = async () => {
    setCreating(true);
    try {
      const values = await form.validateFields();
      const asins = String(values.competitor_asins || '')
        .split(',')
        .map((item: string) => item.trim())
        .filter(Boolean);
      const task = await api.createTask({ ...values, competitor_asins: asins });
      setOpen(false);
      form.resetFields();
      try {
        await api.runTask(task.id);
        message.success('任务已创建并启动');
      } catch (error: any) {
        message.warning(`任务已创建，可在详情页重试启动。原因：${errorText(error, '启动失败')}`);
      } finally {
        navigate(`/tasks/${task.id}`);
      }
    } catch (error: any) {
      if (error?.errorFields) return;
      message.error(errorText(error, '创建任务失败'));
    } finally {
      setCreating(false);
    }
  };

  const runTask = async (id: string) => {
    try {
      await api.runTask(id);
      message.success('已启动，进入当前 Gate');
      navigate(`/tasks/${id}`);
    } catch (error: any) {
      message.error(errorText(error, '启动失败'));
    }
  };

  const cancelTask = async (id: string) => {
    try {
      await api.cancelTask(id);
      message.success('任务已取消');
      reload();
    } catch (error: any) {
      message.error(errorText(error, '取消失败'));
    }
  };

  const removeTask = async (id: string) => {
    try {
      await api.deleteTask(id);
      message.success('任务已删除');
      reload();
    } catch (error: any) {
      message.error(errorText(error, '删除失败'));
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
        <Tag color={record.candidate_id ? 'blue' : record.data_source === 'FIXTURE' ? 'purple' : 'default'}>
          {sourceLabel(record)}
        </Tag>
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
          <Space wrap>
            <Input.Search
              aria-label="搜索任务名称"
              placeholder="搜索任务名称"
              allowClear
              style={{ width: 240 }}
              onSearch={(value) => {
                setKeyword(value.trim());
                setPage(1);
                reload();
              }}
              onChange={(event) => {
                if (keyword && !event.target.value.trim()) {
                  setKeyword('');
                  setPage(1);
                }
              }}
            />
            <Button icon={<ReloadOutlined />} onClick={reload}>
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
                  {task.product_name || task.id} · {gateShort(task.current_node)}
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
        locale={{ emptyText: failed ? '加载失败，请刷新重试' : keyword ? '未找到匹配的任务' : '暂无任务' }}
        scroll={{ x: 1380 }}
        pagination={{
          current: page,
          pageSize: PAGE_SIZE,
          total,
          showSizeChanger: false,
          showTotal: (count) => `共 ${count} 个任务`,
          onChange: (next) => setPage(next),
        }}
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
        confirmLoading={creating}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="数据来源决定这条任务读什么：内置 fixtures 走完整演示链路，手工创建只记录你填的商品名"
          description="fixtures 来自 backend/app/fixtures：2 个商品、6 个竞品、60 条评论、3 个供应商。平台/站点只做任务标签，不会切换数据源。真实泰国候选请从「选品采集」发起。"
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
            data_source: 'FIXTURE',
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
          <Space style={{ display: 'flex' }} align="start" wrap>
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
          <Form.Item name="data_source" label="数据来源" rules={[{ required: true }]}>
            <Radio.Group
              options={[
                { value: 'FIXTURE', label: '读取内置 fixtures（演示数据）' },
                { value: 'MANUAL', label: '手工创建（用下面的商品名）' },
              ]}
            />
          </Form.Item>
          <Form.Item
            name="product_name"
            label="商品名称"
            rules={
              dataSource === 'MANUAL'
                ? [{ required: true, message: '手工创建需要商品名' }]
                : []
            }
          >
            <Input
              disabled={dataSource === 'FIXTURE'}
              placeholder={dataSource === 'FIXTURE' ? 'fixtures 模式下不使用此字段' : ''}
            />
          </Form.Item>
          <Form.Item name="competitor_asins" label="竞品 ASIN（仅记录，不参与取数）">
            <Input />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
