/** Agent 轨迹：把 run_event 按节点渲染成时间线，展示每个 Agent 做了什么。 */
import { useState } from 'react';
import { Card, Checkbox, Select, Space, Tag, Timeline, Typography } from 'antd';
import { buildTrace, traceAgentStats } from '../../agent-trace';
import type { RunEvent } from '../../types';

const { Text } = Typography;

const STATUS_COLOR: Record<string, string> = {
  完成: 'green',
  失败: 'red',
  等待人工: 'gold',
  已恢复: 'blue',
  进行中: 'blue',
};

export default function TracePanel({ events }: { events: RunEvent[] }) {
  const groups = buildTrace(events);
  const [agent, setAgent] = useState('ALL');
  const [gateOnly, setGateOnly] = useState(false);
  if (!groups.length) {
    return (
      <Card>
        <Text type="secondary">还没有运行事件，启动任务后这里会显示 Agent 轨迹。</Text>
      </Card>
    );
  }
  const agents = Array.from(new Set(groups.map((group) => group.agent)));
  const stats = traceAgentStats(events);
  const shown = groups.filter(
    (group) =>
      (agent === 'ALL' || group.agent === agent) &&
      (!gateOnly || group.agent === '人工 Gate'),
  );
  return (
    <Card
      size="small"
      title={`Agent 轨迹（${shown.length}/${groups.length} 个节点）`}
      extra={
        <Space size={8}>
          <Select
            size="small"
            value={agent}
            style={{ width: 160 }}
            onChange={setAgent}
            options={[
              { value: 'ALL', label: '全部 Agent' },
              ...agents.map((item) => ({ value: item, label: item })),
            ]}
          />
          <Checkbox checked={gateOnly} onChange={(event) => setGateOnly(event.target.checked)}>
            只看人工 Gate
          </Checkbox>
        </Space>
      }
    >
      <Space size={6} wrap style={{ marginBottom: 12 }}>
        {stats.map((row) => (
          <Tag key={row.agent} color={row.failed ? 'red' : 'default'}>
            {row.agent} · {row.nodes} 节点 / {row.events} 事件
            {row.failed ? ` / ${row.failed} 失败` : ''}
          </Tag>
        ))}
      </Space>
      <Timeline
        items={shown.map((group) => ({
          color: STATUS_COLOR[group.status] || 'gray',
          children: (
            <div>
              <Space size={6} wrap>
                <Text strong>{group.agent}</Text>
                <Tag>{group.node}</Tag>
                <Tag color={STATUS_COLOR[group.status]}>{group.status}</Tag>
                {group.skills ? <Text type="secondary">{group.skills}</Text> : null}
                {group.durationMs ? <Text type="secondary">{group.durationMs} ms</Text> : null}
                <Text type="secondary">
                  {String(group.startedAt).replace('T', ' ').slice(0, 19)}
                </Text>
              </Space>
              <div style={{ marginTop: 4 }}>
                {group.events.map((event) => (
                  <div key={event.id}>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {event.event_type}
                      {event.input_summary ? ` · 入参 ${String(event.input_summary).slice(0, 80)}` : ''}
                      {event.output_summary ? ` · ${String(event.output_summary).slice(0, 120)}` : ''}
                      {event.error ? ` · ${String(event.error).slice(0, 120)}` : ''}
                    </Text>
                  </div>
                ))}
              </div>
            </div>
          ),
        }))}
      />
    </Card>
  );
}
