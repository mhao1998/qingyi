import {
  CheckCircleOutlined,
  EditOutlined,
  ExperimentOutlined,
  FileTextOutlined,
  LineChartOutlined,
  PictureOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import { Tag } from 'antd';
import type { ReactNode } from 'react';
import './AgentPipeline.css';

type Item = {
  kind: 'agent' | 'gate' | 'sub' | 'manual';
  key: string;
  title: string;
  subtitle?: string;
  icon?: ReactNode;
  activeFrom: number;
  activeTo: number;
  gateIndex?: number;
};

const ITEMS: Item[] = [
  {
    kind: 'agent',
    key: 'selection',
    title: '选品洞察 Agent',
    subtitle: '竞品 / 评论 / 机会卡',
    icon: <SearchOutlined />,
    activeFrom: 0,
    activeTo: 0,
  },
  { kind: 'gate', key: 'G1', title: '选题确认', activeFrom: 1, activeTo: 1, gateIndex: 1 },
  {
    kind: 'sub',
    key: 'brief',
    title: '产品方案',
    subtitle: '成本 / 定价 / 卖点',
    icon: <FileTextOutlined />,
    activeFrom: 2,
    activeTo: 2,
  },  { kind: 'gate', key: 'G2', title: '方案确认', activeFrom: 3, activeTo: 3, gateIndex: 3 },
  {
    kind: 'manual',
    key: 'sampling',
    title: '供应商打样',
    subtitle: '询价 / 打样 / 验样',
    icon: <ExperimentOutlined />,
    activeFrom: 4,
    activeTo: 4,
  },
  {
    kind: 'agent',
    key: 'listing',
    title: 'Listing 创作 Agent',
    subtitle: '关键词 / 文案 / lint',
    icon: <EditOutlined />,
    activeFrom: 4,
    activeTo: 4,
  },  {
    kind: 'agent',
    key: 'material',
    title: '素材匹配 Agent',
    subtitle: 'RAG 子图 · Top20→Top5',
    icon: <PictureOutlined />,
    activeFrom: 5,
    activeTo: 5,
  },
  { kind: 'gate', key: 'G3', title: '素材任务', activeFrom: 6, activeTo: 6, gateIndex: 6 },
  {
    kind: 'agent',
    key: 'compliance',
    title: '合规审核 Agent',
    subtitle: '规则 / IP / 证据 / 重写',
    icon: <SafetyCertificateOutlined />,
    activeFrom: 7,
    activeTo: 7,
  },
  { kind: 'gate', key: 'G4', title: '内容审核', activeFrom: 8, activeTo: 8, gateIndex: 8 },
  {
    kind: 'agent',
    key: 'done',
    title: '内容包',
    subtitle: '导出与归档',
    icon: <CheckCircleOutlined />,
    activeFrom: 9,
    activeTo: 9,
  },
  {
    kind: 'manual',
    key: 'testrun',
    title: '测款复盘',
    subtitle: '小批量测款 / 复盘放量',
    icon: <LineChartOutlined />,
    activeFrom: 10,
    activeTo: 10,
  },
];

type Props = {
  currentIndex: number;
  taskStatus: string;
  waitingGate?: string;
  activeKey?: string;
  onSelect?: (key: string) => void;
};

export default function AgentPipeline({ currentIndex, taskStatus, waitingGate, activeKey, onSelect }: Props) {
  const cancelled = taskStatus === 'CANCELLED';

  const stateOf = (item: Item) => {
    if (cancelled) return 'cancelled';
    if (item.kind === 'gate') {
      const index = item.gateIndex ?? 0;
      if (currentIndex > index) return 'done';
      if (currentIndex === index) {
        return taskStatus === 'WAITING_GATE' && waitingGate === item.key ? 'waiting' : 'active';
      }
      return 'pending';
    }
    if (item.kind === 'manual') {
      if (item.key === 'sampling') return currentIndex > 3 ? 'manual' : 'pending';
      return taskStatus === 'COMPLETED' ? 'manual' : 'pending';
    }
    if (item.key === 'done') {
      return currentIndex >= 9 ? 'done' : 'pending';
    }
    if (currentIndex > item.activeTo) return 'done';
    if (currentIndex >= item.activeFrom && currentIndex <= item.activeTo) return 'active';
    return 'pending';
  };

  const labelOf: Record<string, string> = {
    done: '完成',
    active: '进行中',
    waiting: '等待人工',
    manual: '线下待执行',
    pending: '未开始',
    cancelled: '已取消',
  };

  return (
    <section className={`agent-pipeline ${cancelled ? 'is-cancelled' : ''}`}>
      <header className="agent-pipeline-head">
        <div>
          <div className="agent-pipeline-eyebrow">AGENT PIPELINE</div>
          <h3>4 个 Agent · 4 个 Gate · 1 个 RAG 子图 · 2 个线下环节</h3>
        </div>
        <div className="agent-pipeline-legend">
          <span><i className="dot is-done" />完成</span>
          <span><i className="dot is-active" />进行中</span>
          <span><i className="dot is-waiting" />等待人工</span>
          <span><i className="dot is-manual" />线下待执行</span>
          <span><i className="dot is-pending" />未开始</span>
        </div>
      </header>

      <div className="agent-pipeline-rail">
        {ITEMS.map((item, index) => {
          const state = stateOf(item);
          const connectorDone = !cancelled && state !== 'pending';
          const interactive = Boolean(onSelect);
          const selected = activeKey === item.key;
          const activate = () => onSelect?.(item.key);
          return (
            <div className="agent-pipeline-seg" key={item.key}>
              {index > 0 ? <span className={`pipeline-line ${connectorDone ? 'is-done' : ''}`} /> : null}
              {item.kind === 'gate' ? (
                <div
                  className={`pipeline-gate is-${state} ${interactive ? 'is-clickable' : ''} ${selected ? 'is-selected' : ''}`}
                  role={interactive ? 'button' : undefined}
                  tabIndex={interactive ? 0 : undefined}
                  title={interactive ? `打开：${item.title}` : undefined}
                  onClick={interactive ? activate : undefined}
                  onKeyDown={
                    interactive
                      ? (event) => {
                          if (event.key === 'Enter' || event.key === ' ') {
                            event.preventDefault();
                            activate();
                          }
                        }
                      : undefined
                  }
                >
                  <span className="gate-mark">{item.key}</span>
                  <span className="gate-name">{item.title}</span>
                  <span className="gate-status">{labelOf[state]}</span>
                </div>
              ) : (
                <div
                  className={`pipeline-node is-${state} ${item.kind === 'sub' || item.kind === 'manual' ? 'is-sub' : ''} ${item.kind === 'manual' ? 'is-manual' : ''} ${interactive ? 'is-clickable' : ''} ${selected ? 'is-selected' : ''}`}
                  role={interactive ? 'button' : undefined}
                  tabIndex={interactive ? 0 : undefined}
                  title={interactive ? `打开：${item.title}` : undefined}
                  onClick={interactive ? activate : undefined}
                  onKeyDown={
                    interactive
                      ? (event) => {
                          if (event.key === 'Enter' || event.key === ' ') {
                            event.preventDefault();
                            activate();
                          }
                        }
                      : undefined
                  }
                >
                  <div className="node-top">
                    <span className="node-icon">{item.icon}</span>
                    <span className="node-state">{labelOf[state]}</span>
                  </div>
                  <strong>{item.title}</strong>
                  <small>{item.subtitle}</small>
                  {item.kind === 'manual' ? <Tag color="default" className="node-tag">线下</Tag> : null}
                  {taskStatus === 'WAITING_GATE' && state === 'waiting' ? (
                    <Tag color="gold" className="node-tag">待确认</Tag>
                  ) : null}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
