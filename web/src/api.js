// 서버 호출. 앱(app/src/api/client.ts)과 같은 규칙: Bearer 토큰, 401이면 한 번 갱신 후 다시, 오류 코드는 앱 문구로.
import { messageFor } from '../../app/src/api/errors.ts';

const KEY = 'solossafy.web.tokens';

export class ApiError extends Error {
  constructor(code, message, status, body) {
    super(message);
    this.code = code;
    this.status = status;
    this.body = body;
  }
}

export const tokens = {
  get() {
    try {
      return JSON.parse(localStorage.getItem(KEY));
    } catch {
      return null;
    }
  },
  set(pair) {
    try {
      localStorage.setItem(KEY, JSON.stringify({ access: pair.access, refresh: pair.refresh }));
    } catch {
      /* 저장소를 못 쓰는 브라우저: 이번 창에서만 로그인 유지 */
      memory = pair;
    }
  },
  clear() {
    try {
      localStorage.removeItem(KEY);
    } catch {
      /* 무시 */
    }
    memory = null;
  },
};
let memory = null;
const current = () => tokens.get() ?? memory;

let onAuthLost = () => {};
export const setOnAuthLost = fn => {
  onAuthLost = fn;
};
export const authLost = () => onAuthLost();

let refreshing = null;
function refresh() {
  const pair = current();
  if (!pair) {
    return Promise.resolve(false);
  }
  refreshing ??= fetch('/api/v1/auth/refresh', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh: pair.refresh }),
  })
    .then(async r => {
      if (!r.ok) {
        return false;
      }
      tokens.set(await r.json());
      return true;
    })
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

export async function call(method, path, body, { auth = true, form = null } = {}) {
  const send = () => {
    const headers = {};
    const pair = current();
    if (auth && pair) {
      headers.Authorization = `Bearer ${pair.access}`;
    }
    let payload;
    if (form) {
      payload = form;
    } else if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      payload = JSON.stringify(body);
    }
    return fetch(`/api/v1${path}`, { method, headers, body: payload });
  };
  let res;
  try {
    res = await send();
    if (res.status === 401 && auth) {
      if (await refresh()) {
        res = await send();
      } else {
        tokens.clear();
        onAuthLost();
        throw new ApiError('UNAUTHENTICATED', messageFor('UNAUTHENTICATED'), 401);
      }
    }
  } catch (e) {
    if (e instanceof ApiError) {
      throw e;
    }
    throw new ApiError('NETWORK_ERROR', messageFor('NETWORK_ERROR'), 0);
  }
  if (res.status === 204) {
    return null;
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const code = data?.code ?? 'HTTP_ERROR';
    throw new ApiError(code, messageFor(code, data?.message), res.status, data);
  }
  return data;
}

export const api = {
  get: (path, opts) => call('GET', path, undefined, opts),
  post: (path, body, opts) => call('POST', path, body, opts),
  put: (path, body, opts) => call('PUT', path, body, opts),
  del: (path, opts) => call('DELETE', path, undefined, opts),
};

export const errorText = e => (e instanceof ApiError ? e.message : messageFor('INTERNAL_ERROR'));
