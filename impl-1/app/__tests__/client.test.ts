import { ApiError, makeAuthFetch, setOnAuthLost, unwrap } from '../src/api/client';
import { messageFor } from '../src/api/errors';
import { tokens } from '../src/api/tokens';

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

beforeEach(async () => {
  await tokens.set({ access: 'old-access', refresh: 'old-refresh' });
});

test('401 → refresh once → retry with new token', async () => {
  const seen: string[] = [];
  const base = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    if (req.url.endsWith('/auth/refresh')) {
      return json(200, { access: 'new-access', refresh: 'new-refresh', is_new_user: false });
    }
    seen.push(req.headers.get('Authorization') ?? '');
    return req.headers.get('Authorization') === 'Bearer new-access' ? json(200, { ok: 1 }) : json(401, {});
  });
  const res = await makeAuthFetch(base as unknown as typeof fetch)(new Request('http://x/api/v1/me/profile'));
  expect(res.status).toBe(200);
  expect(seen).toEqual(['Bearer old-access', 'Bearer new-access']);
  expect(await tokens.get()).toEqual({ access: 'new-access', refresh: 'new-refresh' });
});

test('refresh fails → tokens cleared and login screen callback', async () => {
  const lost = jest.fn();
  setOnAuthLost(lost);
  const base = jest.fn(async () => json(401, { code: 'TOKEN_INVALID', message: 'x' }));
  const res = await makeAuthFetch(base as unknown as typeof fetch)(new Request('http://x/api/v1/matches'));
  expect(res.status).toBe(401);
  expect(lost).toHaveBeenCalledTimes(1);
  expect(await tokens.get()).toBeNull();
});

test('unwrap maps error code to screen message', async () => {
  const call = Promise.resolve({
    error: { code: 'LIKE_LIMIT', message: 'server text' },
    response: json(429, {}),
  });
  await expect(unwrap(call)).rejects.toMatchObject({ status: 429, message: messageFor('LIKE_LIMIT') });
  expect(new ApiError(404, { code: 'UNKNOWN_CODE', message: '서버 문구' }).message).toBe('서버 문구');
});
