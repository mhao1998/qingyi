/** 详情页 Suspense 区：当前 Gate 的确认卡片（G1-G4）。 */
import { CheckCircleOutlined, StopOutlined } from '@ant-design/icons';
import { Alert, Button, Card, Space, Tag, Typography } from 'antd';
import { GATE_NAMES } from '../../task-progress';
import type { OpportunityCard, ProductBrief } from '../../types';

const { Text } = Typography;

interface GateCardProps {
  status?: string;
  gate?: string;
  candidates: OpportunityCard[];
  selectedOpportunity?: string;
  brief?: ProductBrief;
  materialTaskId?: string;
  report: Record<string, any>;
  onSelect: (opportunityId: string) => void;
  onApprove: () => void;
  onIgnore: () => void;
  onRun: () => void;
  onEdit?: () => void;
}

export default function GateCard({
  status,
  gate,
  candidates,
  selectedOpportunity,
  brief,
  materialTaskId,
  report,
  onSelect,
  onApprove,
  onIgnore,
  onRun,
  onEdit,
}: GateCardProps) {
  if (!status) return null;
  if (status === 'COMPLETED') {
    return <Alert type="success" showIcon message="任务已完成，可导出内容包。" />;
  }
  if (!gate) {
    return (
      <Alert
        type="info"
        showIcon
        message="当前没有等待中的 Gate，点击运行推进流程。"
        action={
          <Button size="small" onClick={onRun}>
            运行
          </Button>
        }
      />
    );
  }
  return (
    <Card
      title={`当前 Gate：${gate} ${GATE_NAMES[gate] || ''}`}
      extra={<Tag color="gold">WAITING</Tag>}
    >
      {gate === 'G1' && (
        <Space direction="vertical" style={{ width: '100%' }}>
          <Text type="secondary">选择一个机会卡，G1 会校验 opportunity_id 属于本轮候选。</Text>
          <Space wrap>
            {candidates.map((item) => (
              <Button
                key={item.opportunity_id}
                type={selectedOpportunity === item.opportunity_id ? 'primary' : 'default'}
                onClick={() => onSelect(item.opportunity_id)}
              >
                {item.product_name}（{item.score?.overall} 分）
              </Button>
            ))}
          </Space>
          <Button type="primary" icon={<CheckCircleOutlined />} onClick={onApprove}>
            确认选题
          </Button>
        </Space>
      )}
      {gate === 'G2' && brief && (
        <Space direction="vertical" style={{ width: '100%' }}>
          <Text>方案：{brief.product_name}</Text>
          <Text>目标价：{brief.target_price} / 目标毛利：{brief.target_margin}</Text>
          <Space>
            <Button type="primary" icon={<CheckCircleOutlined />} onClick={onApprove}>
              确认方案
            </Button>
            {onEdit ? <Button onClick={() => onEdit()}>编辑方案</Button> : null}
          </Space>
        </Space>
      )}
      {gate === 'G3' && (
        <Space direction="vertical" style={{ width: '100%' }}>
          <Text>素材任务：{materialTaskId || '-'}</Text>
          <Text type="secondary">可先在素材页重做单个 need，再确认。</Text>
          <Button type="primary" icon={<CheckCircleOutlined />} onClick={onApprove}>
            确认素材任务
          </Button>
        </Space>
      )}
      {gate === 'G4' && (
        <Space direction="vertical" style={{ width: '100%' }}>
          <Text>审核结论：{report.summary || '-'}</Text>
          <Space>
            <Button type="primary" icon={<CheckCircleOutlined />} onClick={onApprove}>
              通过内容审核
            </Button>
            <Button danger icon={<StopOutlined />} onClick={onIgnore}>
              知情忽略
            </Button>
          </Space>
        </Space>
      )}
    </Card>
  );
}
