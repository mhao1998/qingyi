import { Segmented } from 'antd';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useProduct } from '../product-context';
import LibraryPage from './materials/LibraryPage';
import TaskMaterialsPage from './materials/TaskMaterialsPage';
import TaskPicker from './materials/TaskPicker';
import './ops.css';

export default function MaterialsPage({ mode: forcedMode }: { mode?: 'task' } = {}) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { product } = useProduct();
  const urlTaskId = params.get('task') || '';
  const taskId = urlTaskId || product?.taskId || '';
  const mode: 'task' | 'library' = urlTaskId || forcedMode === 'task' ? 'task' : 'library';

  return (
    <>
      <div className="materials-mode-switch">
        <span className="materials-mode-label">视图</span>
        <Segmented
          value={mode}
          onChange={(value) => {
            if (value === 'task') {
              navigate(taskId ? `/materials/task?task=${taskId}` : '/materials/task');
            } else {
              navigate('/materials');
            }
          }}
          options={[
            { label: '任务素材', value: 'task' },
            { label: '素材库总览', value: 'library' },
          ]}
        />
        {mode === 'task' && taskId ? (
          <span className="hint">
            当前商品任务 {taskId} · 按 need 逐条确认，G3 需要全部确认合格
          </span>
        ) : null}
        {mode === 'library' && !product?.taskId ? (
          <span className="hint">在顶部选定商品后，可切到该任务素材</span>
        ) : null}
      </div>
      {mode === 'task' ? (
        taskId ? (
          <TaskMaterialsPage taskId={taskId} />
        ) : (
          <TaskPicker />
        )
      ) : (
        <LibraryPage />
      )}
    </>
  );
}
