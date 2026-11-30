// 임시 API 클라이언트. T-25에서 docs/openapi.json으로 생성한 클라이언트로 바꾼다.
import { API_BASE_URL } from '../config';

/** 서버의 모든 오류는 이 모양이다 (ADR-005). */
export type ApiErrorBody = { code: string; message: string };

export class ApiError extends Error {
  constructor(public status: number, public body: ApiErrorBody) {
    super(body.message);
  }
}

export async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { Accept: 'application/json' },
  });
  const data = await response.json();
  if (!response.ok) {
    throw new ApiError(response.status, data as ApiErrorBody);
  }
  return data as T;
}

export type Health = { status: string; database: string };

export const fetchHealth = () => getJson<Health>('/health');
