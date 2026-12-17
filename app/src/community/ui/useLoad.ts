import { DependencyList, useCallback, useEffect, useState } from 'react';

import { ApiError } from '../../api/client';

export const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : '잠시 후 다시 시도해 주세요.');

/** 불러오기·다시 불러오기·오류 문구를 한 번에. */
export function useLoad<T>(fn: () => Promise<T>, deps: DependencyList) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(fn, deps);
  const reload = useCallback(async () => {
    setLoading(true);
    try {
      setData(await load());
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [load]);
  useEffect(() => {
    reload();
  }, [reload]);
  return { data, setData, error, loading, reload };
}

/** 버튼 동작: 오류는 문구로, 성공하면 after. */
export async function act(fn: () => Promise<unknown>, setError: (m: string | null) => void, after?: () => void) {
  try {
    await fn();
    setError(null);
    after?.();
  } catch (e) {
    setError(errMsg(e));
  }
}
