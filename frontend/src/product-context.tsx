import { createContext, useContext, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { useLocation, useMatch } from 'react-router-dom';
import { api } from './api/client';
import type { Task } from './types';

export type ProductStage = 'candidate' | 'qualified' | 'task' | 'content' | 'listing' | 'review';

export interface CurrentProduct {
  candidateId?: string;
  taskId?: string;
  name: string;
  site?: string;
  category?: string;
  stage: ProductStage;
}

export const STAGE_LABEL: Record<ProductStage, string> = {
  candidate: '候选',
  qualified: '已判定',
  task: '任务中',
  content: '内容中',
  listing: '上架中',
  review: '复盘中',
};

const STORAGE_KEY = 'qingyi.currentProduct';

interface ProductContextValue {
  product: CurrentProduct | null;
  setProduct: (product: CurrentProduct | null) => void;
}

const ProductContext = createContext<ProductContextValue>({
  product: null,
  setProduct: () => undefined,
});

export function stageOfTask(task: Task): ProductStage {
  if (task.status === 'COMPLETED') {
    return 'review';
  }
  if (task.status === 'REVIEW_STALE') {
    return 'content';
  }
  const node = task.current_node || '';
  if (node === 'listing_creation') {
    return 'content';
  }
  if (
    ['material_matching', 'gate_g3', 'compliance_review', 'gate_g4', 'finalize'].includes(node)
  ) {
    return 'listing';
  }
  return 'task';
}

function readStored(): CurrentProduct | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as CurrentProduct;
    return parsed?.name ? parsed : null;
  } catch {
    return null;
  }
}

export function ProductProvider({ children }: { children: ReactNode }) {
  const [product, setProductState] = useState<CurrentProduct | null>(() => readStored());
  const location = useLocation();
  const taskMatch = useMatch('/tasks/:taskId');
  const resolvedRef = useRef<string>('');

  const setProduct = (next: CurrentProduct | null) => {
    setProductState(next);
    try {
      if (next) {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } else {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      /* 本地存储不可用时忽略 */
    }
  };

  useEffect(() => {
    const taskId = taskMatch?.params.taskId;
    if (taskId) {
      if (resolvedRef.current === `task:${taskId}`) {
        return;
      }
      resolvedRef.current = `task:${taskId}`;
      let cancelled = false;
      api
        .getTask(taskId)
        .then((task) => {
          if (cancelled) {
            return;
          }
          setProduct({
            candidateId: task.candidate_id || undefined,
            taskId: task.id,
            name: task.candidate_title || task.product_name || task.id,
            site: task.site,
            category: task.category,
            stage: stageOfTask(task),
          });
        })
        .catch(() => undefined);
      return () => {
        cancelled = true;
      };
    }

    const params = new URLSearchParams(location.search);
    const candidateId = params.get('product') || params.get('candidate');
    if (!candidateId || resolvedRef.current === `candidate:${candidateId}`) {
      return;
    }
    resolvedRef.current = `candidate:${candidateId}`;
    let cancelled = false;
    api
      .getCandidate(candidateId)
      .then((item) => {
        if (cancelled) {
          return;
        }
        setProduct({
          candidateId,
          name: item.title || item.name || candidateId,
          site: item.site,
          category: item.category,
          stage: 'candidate',
        });
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [taskMatch?.params.taskId, location.search]);

  return <ProductContext.Provider value={{ product, setProduct }}>{children}</ProductContext.Provider>;
}

export function useProduct() {
  return useContext(ProductContext);
}
