import { AppstoreOutlined, CloseOutlined, SwapOutlined } from '@ant-design/icons';
import { App, Dropdown } from 'antd';
import type { MenuProps } from 'antd';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from './api/client';
import { siteName } from './ops/ui';
import { STAGE_LABEL, stageOfTask } from './task-progress';
import type { ProductStage } from './task-progress';
import { useProduct } from './product-context';
import type { CurrentProduct } from './product-context';
import type { Task } from './types';

const STAGES: { key: ProductStage; label: string; module: string }[] = [
  { key: 'candidate', label: '候选', module: '选品采集' },
  { key: 'qualified', label: '判定', module: '合格判定' },
  { key: 'task', label: '任务', module: '商品任务' },
  { key: 'content', label: '内容', module: '内容创作' },
  { key: 'listing', label: '上架', module: 'Amazon 上架' },
  { key: 'review', label: '复盘', module: '评测与诊断' },
];

const ORDER: ProductStage[] = ['candidate', 'qualified', 'task', 'content', 'listing', 'review'];

function stageLink(stage: ProductStage, product: CurrentProduct) {
  const candidateId = product.candidateId ? encodeURIComponent(product.candidateId) : '';
  const taskId = product.taskId || '';
  switch (stage) {
    case 'candidate':
      return candidateId ? `/selection?product=${candidateId}` : '/selection';
    case 'qualified':
      return candidateId ? `/qualification?product=${candidateId}` : '/qualification';
    case 'task':
      return taskId ? `/tasks/${taskId}` : '/tasks';
    case 'content':
      return taskId ? `/content?task=${taskId}` : '/content';
    case 'listing':
      return taskId ? `/amazon?task=${taskId}` : '/amazon';
    default:
      return taskId ? `/eval?task=${taskId}` : '/eval';
  }
}

function taskName(task: Task) {
  return task.candidate_title || task.product_name || task.id;
}

export default function ProductBar() {
  const { message } = App.useApp();
  const { product, setProduct } = useProduct();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [tasksLoaded, setTasksLoaded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .listTasks()
      .then((rows) => {
        if (cancelled) return;
        setTasks(rows);
        setTasksLoaded(true);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  const recent = [...tasks]
    .sort((a, b) => String(b.updated_at || '').localeCompare(String(a.updated_at || '')))
    .slice(0, 8);

  const switchItems: MenuProps['items'] = tasksLoaded
    ? recent.length
      ? [
          ...recent.map((task) => ({
            key: task.id,
            label: (
              <div className="pb-menu-item">
                <span className="pb-menu-name">{taskName(task)}</span>
                <span className="pb-menu-meta">
                  {siteName(task.site)} · {STAGE_LABEL[stageOfTask(task)]} · {task.id.slice(0, 10)}
                </span>
              </div>
            ),
          })),
          { type: 'divider' as const },
          { key: '__clear', label: '清除当前商品', disabled: !product },
        ]
      : [{ key: '__empty', label: '暂无任务，先到「商品任务」创建', disabled: true }]
    : [{ key: '__loading', label: '加载最近任务…', disabled: true }];

  const onSwitch: MenuProps['onClick'] = ({ key }) => {
    if (key === '__clear') {
      setProduct(null);
      return;
    }
    const task = tasks.find((item) => item.id === key);
    if (!task) {
      return;
    }
    setProduct({
      candidateId: task.candidate_id || undefined,
      taskId: task.id,
      name: taskName(task),
      site: task.site,
      category: task.category,
      stage: stageOfTask(task),
    });
    message.success(`当前商品已切换：${taskName(task)}`);
  };

  const switcher = (
    <Dropdown menu={{ items: switchItems, onClick: onSwitch }} trigger={['click']} placement="bottomRight">
      <button className="pb-action" type="button">
        <SwapOutlined />
        {product ? '切换商品' : '从任务选择'}
      </button>
    </Dropdown>
  );

  const moreItems: MenuProps['items'] = [
    {
      key: 'task-materials',
      label: (
        <Link to={product?.taskId ? `/materials/task?task=${product.taskId}` : '/materials/task'}>
          任务素材
        </Link>
      ),
    },
    {
      key: 'materials',
      label: <Link to="/materials">素材库</Link>,
    },
    {
      key: 'content',
      label: <Link to={product?.taskId ? `/content?task=${product.taskId}` : '/content'}>内容创作</Link>,
    },
    {
      key: 'rules',
      label: <Link to={product?.taskId ? `/rules?task=${product.taskId}` : '/rules'}>规则库</Link>,
    },
    {
      key: 'amazon',
      label: <Link to={product?.taskId ? `/amazon?task=${product.taskId}` : '/amazon'}>Amazon 上架</Link>,
    },
  ];

  const moreMenu = (
    <Dropdown menu={{ items: moreItems }} trigger={['click']} placement="bottomRight">
      <button className="pb-action" type="button">
        <AppstoreOutlined />
        关联板块
      </button>
    </Dropdown>
  );

  if (!product) {
    return (
      <div className="product-bar is-empty">
        <div className="product-bar-inner">
          <div className="pb-identity">
            <span className="pb-mark" aria-hidden="true" />
            <span className="pb-eyebrow">CURRENT</span>
            <strong className="pb-name">尚未选定商品</strong>
            <span className="pb-meta">选定候选或任务后，各板块会跟随这个商品</span>
          </div>
          <div className="pb-actions">
            <Link className="pb-action" to="/selection">
              去选品采集
            </Link>
            {switcher}
          </div>
        </div>
      </div>
    );
  }

  const currentIndex = ORDER.indexOf(product.stage);

  return (
    <div className="product-bar">
      <div className="product-bar-inner">
        <div className="pb-identity">
          <span className="pb-mark" aria-hidden="true" />
          <span className="pb-eyebrow">CURRENT</span>
          <strong className="pb-name" title={product.name}>
            {product.name}
          </strong>
          <span className="pb-meta">
            {product.site ? siteName(product.site) : '站点待定'}
            {product.category ? ` · ${product.category}` : ''}
            {product.taskId ? ` · 任务 ${product.taskId.slice(0, 10)}` : ''}
          </span>
        </div>

        <ol className="pb-rail" aria-label="商品阶段">
          {STAGES.map((stage, index) => {
            const state = index < currentIndex ? 'done' : index === currentIndex ? 'current' : 'todo';
            return (
              <li className={`pb-step is-${state}`} key={stage.key}>
                <Link
                  to={stageLink(stage.key, product)}
                  title={`${stage.module} · ${stage.label}`}
                  aria-current={state === 'current' ? 'step' : undefined}
                >
                  <span className="pb-dot" aria-hidden="true" />
                  <span className="pb-step-label">{stage.label}</span>
                </Link>
              </li>
            );
          })}
        </ol>

        <div className="pb-actions">
          {moreMenu}
          {switcher}
          <button
            className="pb-action is-icon"
            type="button"
            title="清除当前商品"
            aria-label="清除当前商品"
            onClick={() => setProduct(null)}
          >
            <CloseOutlined />
          </button>
        </div>
      </div>
    </div>
  );
}
