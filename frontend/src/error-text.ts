import type { AxiosError } from 'axios';

export type ErrorInfo = {
  /** 可直接渲染/提示的纯文本，永远不会是对象 */
  message: string;
  /** 后端标记为降级（如知虾不可用回退快照） */
  degraded: boolean;
  /** 机器可读错误码，如 ZHIXIA_UNAVAILABLE */
  code?: string;
};

type BackendDetail =
  | string
  | { code?: string; message?: string; degraded?: boolean; detail?: string }
  | undefined;

/**
 * 把后端各种形态的错误体收敛成纯文本。
 *
 * 后端 detail 可能是字符串，也可能是 `{code, degraded, message}` 对象。
 * 直接把 detail 塞进 JSX 或 message.error 会触发
 * "Objects are not valid as a React child" 导致整页白屏，所以统一走这里。
 */
export function errorInfo(error: unknown, fallback = '请求失败'): ErrorInfo {
  const axiosError = error as AxiosError<{ detail?: BackendDetail }> | undefined;
  const detail = axiosError?.response?.data?.detail;

  if (typeof detail === 'string' && detail.trim()) {
    return { message: detail, degraded: false };
  }
  if (detail && typeof detail === 'object') {
    const text =
      (typeof detail.message === 'string' && detail.message) ||
      (typeof detail.detail === 'string' && detail.detail) ||
      detail.code ||
      '';
    return {
      message: text || fallback,
      degraded: Boolean(detail.degraded),
      code: typeof detail.code === 'string' ? detail.code : undefined,
    };
  }

  const plain = (axiosError as { message?: unknown } | undefined)?.message;
  if (typeof plain === 'string' && plain && plain !== 'Network Error') {
    return { message: plain, degraded: false };
  }
  if (plain === 'Network Error') {
    return { message: '后端服务未响应，请确认 8010 端口已启动', degraded: false };
  }
  return { message: fallback, degraded: false };
}

/** 只要一段可读文本时用这个。 */
export function errorText(error: unknown, fallback = '请求失败'): string {
  return errorInfo(error, fallback).message;
}
