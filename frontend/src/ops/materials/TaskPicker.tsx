import { App, Table, Tag } from 'antd';
import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import { PageHead } from '../ui';

export default function TaskPicker() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [tasks, setTasks] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listTasks()
      .then((rows) => setTasks(rows))
      .catch(() => message.error('任务列表加载失败'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="materials-page">
      <PageHead
        eyebrow="TASK MATERIALS"
        title="任务素材"
        sub="选择一个任务，查看它的素材 need、匹配结果与人工确认"
        actions={
          <Link className="btn" to="/tasks">
            商品任务
          </Link>
        }
      />
      <section className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">选择任务（{tasks.length}）</div>
            <div className="panel-sub">也可以先在顶部选定商品，再回到本页会自动带入</div>
          </div>
        </div>
        <div className="panel-body">
          <Table
            rowKey="id"
            loading={loading}
            dataSource={tasks}
            pagination={{ pageSize: 8, showSizeChanger: false }}
            onRow={(record: any) => ({
              onClick: () => navigate(`/materials/task?task=${record.id}`),
              style: { cursor: 'pointer' },
            })}
            columns={[
              {
                title: '任务',
                dataIndex: 'product_name',
                render: (value: string, record: any) => (
                  <div>
                    <strong>{value || record.id}</strong>
                    <div className="ops-mono">{record.id}</div>
                  </div>
                ),
              },
              {
                title: '平台/站点',
                width: 130,
                render: (_: any, record: any) => `${record.platform} / ${record.site}`,
              },
              {
                title: '状态',
                dataIndex: 'status',
                width: 120,
                render: (value: string) => (
                  <Tag color={value === 'COMPLETED' ? 'green' : value === 'FAILED' ? 'red' : 'gold'}>
                    {value}
                  </Tag>
                ),
              },
              {
                title: '当前节点',
                dataIndex: 'current_node',
                width: 160,
                render: (value: string) => <span className="ops-mono">{value || '—'}</span>,
              },
              {
                title: '版本',
                dataIndex: 'content_revision',
                width: 80,
                render: (value: number) => `r${value}`,
              },
              {
                title: '操作',
                width: 100,
                render: (_: any, record: any) => (
                  <Link to={`/materials/task?task=${record.id}`}>打开素材</Link>
                ),
              },
            ]}
          />
        </div>
      </section>
    </div>
  );
}
