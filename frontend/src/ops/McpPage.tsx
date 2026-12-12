import { ApiOutlined, SafetyCertificateOutlined, ToolOutlined } from '@ant-design/icons';
import { Alert, Button, Card, Input, Space, Switch, Table, Tag, Typography } from 'antd';
import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';
import { PageHead, StatGrid } from './ui';
import './ops.css';

const RISK_COLOR: Record<string, string> = {
  LOW: 'green',
  MEDIUM: 'gold',
  HIGH: 'red',
};

export default function McpPage() {
  const [data, setData] = useState<any>({ tools: [] });
  const [keyword, setKeyword] = useState('');
  const [businessOnly, setBusinessOnly] = useState(false);

  useEffect(() => {
    api.getPlatformTools().then(setData).catch(() => setData({ tools: [] }));
  }, []);

  const tools = useMemo(() => {
    const key = keyword.trim().toLowerCase();
    return (data.tools || []).filter((tool: any) => {
      if (businessOnly && !tool.business) return false;
      if (!key) return true;
      return `${tool.name} ${tool.description} ${(tool.tags || []).join(' ')} ${tool.domain}`
        .toLowerCase()
        .includes(key);
    });
  }, [data, keyword, businessOnly]);

  const businessCount = (data.tools || []).filter((tool: any) => tool.business).length;

  return (
    <div>
      <PageHead
        eyebrow="MCP GOVERNANCE"
        title="MCP 工具目录"
        sub="FastAPI 暴露的工具清单：业务域、Scope、风险级别和入参 Schema。"
        actions={
          <Button type="primary" href="http://127.0.0.1:5174" target="_blank" rel="noreferrer">
            打开 MCP 中台
          </Button>
        }
      />

      <StatGrid
        items={[
          { label: '工具总数', value: (data.tools || []).length, suffix: '个', meta: '来自 FastAPI 工具目录' },
          { label: '业务工具', value: businessCount, suffix: '个', meta: '选品/竞品/评论/供应商/规则/Listing' },
          { label: '平台工具', value: (data.tools || []).length - businessCount, suffix: '个', meta: 'hello / calculate / search_tools 等' },
          { label: '业务域', value: new Set((data.tools || []).map((tool: any) => tool.domain)).size, suffix: '个', meta: 'catalog / sourcing / compliance / platform' },
        ]}
      />

      <Card
        title="工具列表"
        style={{ marginBottom: 16 }}
        extra={
          <Space>
            <Input.Search
              allowClear
              placeholder="搜索工具名 / 描述 / 标签"
              style={{ width: 260 }}
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
            <Space size={4}>
              <Switch size="small" checked={businessOnly} onChange={setBusinessOnly} />
              <Typography.Text type="secondary">只看业务工具</Typography.Text>
            </Space>
          </Space>
        }
      >
        <Table
          size="small"
          rowKey="name"
          pagination={false}
          dataSource={tools}
          columns={[
            {
              title: '工具',
              dataIndex: 'name',
              width: 230,
              render: (value: string, record: any) => (
                <Space direction="vertical" size={0}>
                  <Space>
                    <ToolOutlined />
                    <Typography.Text strong className="ops-mono">{value}</Typography.Text>
                    {record.business ? <Tag color="blue">业务</Tag> : <Tag>平台</Tag>}
                  </Space>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {record.description}
                  </Typography.Text>
                </Space>
              ),
            },
            { title: '业务域', dataIndex: 'domain', width: 110 },
            {
              title: 'Scope',
              dataIndex: 'scopes',
              width: 180,
              render: (value: string[]) => (
                <Space wrap size={4}>
                  {(value || []).map((scope) => <Tag key={scope}>{scope}</Tag>)}
                </Space>
              ),
            },
            {
              title: '风险',
              dataIndex: 'risk_level',
              width: 90,
              render: (value: string) => <Tag color={RISK_COLOR[value] || 'default'}>{value || '—'}</Tag>,
            },
            {
              title: '标签',
              dataIndex: 'tags',
              render: (value: string[]) => (
                <Space wrap size={4}>
                  {(value || []).slice(0, 6).map((tag) => <Tag key={tag}>{tag}</Tag>)}
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Alert
        type="info"
        showIcon
        icon={<ApiOutlined />}
        message="这里展示的是当前实际执行的工具目录"
        description="工具在 FastAPI 侧可直接使用，Agent 通过这些工具读取商品、竞品、评论、供应商、规则和 Listing 校验。"
      />

      <Card size="small" style={{ marginTop: 16 }} title="治理要点">
        <Space direction="vertical" size={6}>
          <Space><SafetyCertificateOutlined /><Typography.Text>每个工具都有 Scope 和风险级别，Agent 调用时按 Token 授权。</Typography.Text></Space>
          <Space><ApiOutlined /><Typography.Text>MCP 平台是工具治理层；FastAPI 工具目录是当前实际执行的工具清单。</Typography.Text></Space>
        </Space>
      </Card>
    </div>
  );
}
