// 구현점 2·4 화면이 쓰는 얇은 호출 도우미. 타입은 OpenAPI 생성물(generated/schema.d.ts)에서 가져온다.
import { API_ORIGIN } from '../config';
import { ApiError, ApiErrorBody, makeAuthFetch } from './client';
import type { components } from './generated/schema';

export type S = components['schemas'];

const authFetch = makeAuthFetch();

type Query = Record<string, string | number | boolean | string[] | undefined | null>;

export function qs(query?: Query): string {
  if (!query) {
    return '';
  }
  const parts: string[] = [];
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === '') {
      continue;
    }
    for (const one of Array.isArray(v) ? v : [v]) {
      parts.push(`${encodeURIComponent(k)}=${encodeURIComponent(String(one))}`);
    }
  }
  return parts.length ? `?${parts.join('&')}` : '';
}

/** 오류면 ApiError(서버 code + 추가 필드 그대로)를 던진다. */
export async function call<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
  let res: Response;
  try {
    res = await authFetch(
      new Request(`${API_ORIGIN}/api/v1${path}${qs(query)}`, {
        method,
        headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      }),
    );
  } catch {
    throw new ApiError(0, { code: 'NETWORK_ERROR', message: '' });
  }
  if (res.status === 204) {
    return undefined as T;
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = data as ApiErrorBody & Record<string, unknown>;
    throw new ApiError(res.status, { ...err, code: err.code ?? 'HTTP_ERROR', message: err.message ?? '' });
  }
  return data as T;
}

/** multipart 업로드 (이미지). Content-Type 은 fetch 가 boundary 와 함께 붙인다. */
export async function callForm<T>(method: string, path: string, form: FormData): Promise<T> {
  let res: Response;
  try {
    res = await authFetch(new Request(`${API_ORIGIN}/api/v1${path}`, { method, body: form }));
  } catch {
    throw new ApiError(0, { code: 'NETWORK_ERROR', message: '' });
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = data as ApiErrorBody & Record<string, unknown>;
    throw new ApiError(res.status, { ...err, code: err.code ?? 'HTTP_ERROR', message: err.message ?? '' });
  }
  return data as T;
}
