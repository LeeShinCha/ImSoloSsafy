// OpenAPI(docs/openapi.json)에서 생성한 타입으로 쓰는 API 클라이언트 (T-25).
// 타입 갱신: npm run gen:api  (CI가 생성물 차이를 검사한다)
import createClient from 'openapi-fetch';

import { API_ORIGIN } from '../config';
import { messageFor } from './errors';
import type { components, paths } from './generated/schema';
import { tokens } from './tokens';

/** 서버의 모든 오류는 이 모양이다 (ADR-005). */
export type ApiErrorBody = { code: string; message: string };

export class ApiError extends Error {
  constructor(public status: number, public body: ApiErrorBody) {
    super(messageFor(body.code, body.message));
  }
  get code() {
    return this.body.code;
  }
}

let onAuthLost: () => void = () => {};
/** Refresh도 실패하면 부른다 (로그인 화면으로 보내기). */
export function setOnAuthLost(fn: () => void) {
  onAuthLost = fn;
}

let refreshing: Promise<boolean> | null = null;

async function refreshOnce(baseFetch: typeof fetch): Promise<boolean> {
  // 동시에 여러 요청이 401을 받아도 Refresh는 한 번만 (토큰 회전이라 두 번 쓰면 재사용으로 전부 폐기된다)
  if (!refreshing) {
    refreshing = (async () => {
      const pair = await tokens.get();
      if (!pair) {
        return false;
      }
      const res = await baseFetch(`${API_ORIGIN}/api/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh: pair.refresh }),
      });
      if (!res.ok) {
        await tokens.clear();
        return false;
      }
      const data = (await res.json()) as { access: string; refresh: string };
      await tokens.set({ access: data.access, refresh: data.refresh });
      return true;
    })().finally(() => {
      refreshing = null;
    });
  }
  return refreshing;
}

/** Authorization을 붙이고, 401이면 Refresh 1회 후 다시 시도한다. 그래도 401이면 onAuthLost. */
export function makeAuthFetch(baseFetch: typeof fetch = (...a) => fetch(...a)) {
  return async (request: Request): Promise<Response> => {
    const backup = request.clone();
    const send = async (req: Request) => {
      const pair = await tokens.get();
      if (pair && !req.headers.has('Authorization')) {
        req.headers.set('Authorization', `Bearer ${pair.access}`);
      }
      return baseFetch(req);
    };
    const first = await send(request);
    if (first.status !== 401 || request.url.includes('/auth/')) {
      return first;
    }
    if (!(await refreshOnce(baseFetch))) {
      onAuthLost();
      return first;
    }
    const second = await send(backup);
    if (second.status === 401) {
      await tokens.clear();
      onAuthLost();
    }
    return second;
  };
}

const authFetch = makeAuthFetch();
export const api = createClient<paths>({ baseUrl: API_ORIGIN, fetch: authFetch });
export type Schemas = components['schemas'];

/** 서버가 준 사진 주소(/api/v1/photos/...)를 Image에 넣을 수 있는 주소로. */
export const photoSource = (path: string) => ({ uri: `${API_ORIGIN}${path}` });

/** openapi-fetch 결과에서 data를 꺼내고, 오류면 ApiError를 던진다. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result;
  try {
    result = await call;
  } catch {
    throw new ApiError(0, { code: 'NETWORK_ERROR', message: '' });
  }
  if (result.error !== undefined || !result.response.ok) {
    const body = (result.error as ApiErrorBody) ?? { code: 'HTTP_ERROR', message: '' };
    throw new ApiError(result.response.status, body);
  }
  return result.data as T;
}

export type Health = { status: string; database: string };

export const fetchHealth = () => unwrap(api.GET('/api/v1/health'));

export type PickedPhoto = { uri: string; type: string; name: string };

/** 사진은 JSON이 아니라 multipart라서 따로 보낸다. */
export function uploadPhoto(photo: PickedPhoto) {
  const form = new FormData();
  form.append('file', photo as unknown as Blob); // RN은 { uri, type, name }을 파일로 보낸다
  const call = authFetch(new Request(`${API_ORIGIN}/api/v1/me/photos`, { method: 'POST', body: form })).then(
    async response => {
      const body = await response.json().catch(() => undefined);
      return response.ok
        ? { data: body as Schemas['MyPhotoOut'][], response }
        : { error: body ?? { code: 'HTTP_ERROR', message: '' }, response };
    },
  );
  return unwrap<Schemas['MyPhotoOut'][]>(call);
}
