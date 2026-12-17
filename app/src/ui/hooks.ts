import { useCallback, useEffect, useRef, useState } from 'react';

import { ApiError } from '../api/client';
import { messageFor } from '../api/errors';

export const errorMessage = (e: unknown) =>
  e instanceof ApiError ? e.message : messageFor('INTERNAL_ERROR');

/** 화면이 열릴 때 불러온다. load는 바깥 값을 쓰지 않거나 useCallback으로 감싼다. */
export function useLoad<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const turn = useRef({ now: 0 }).current;
  const reload = useCallback(async () => {
    const mine = ++turn.now;
    setError(null);
    try {
      const next = await load();
      if (mine === turn.now) {
        setData(next);
      }
    } catch (e) {
      if (mine === turn.now) {
        setError(errorMessage(e));
      }
    }
  }, [load, turn]);
  useEffect(() => {
    reload();
    return () => {
      turn.now++; // 화면을 떠난 뒤 온 응답은 버린다
    };
  }, [reload, turn]);
  return { data, error, reload, setData };
}

/** 버튼 동작: 두 번 눌러도 한 번만 보내고, 실패하면 문구를 보여 준다. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const running = useRef(false);
  const run = useCallback(async (action: () => Promise<unknown>) => {
    if (running.current) {
      return;
    }
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      running.current = false;
      setBusy(false);
    }
  }, []);
  return { busy, error, run, setError };
}

/** 하나를 넣거나(값) 뺀(null) 새 객체. */
export function withKey<K extends string | number, V>(
  map: Record<K, V>,
  key: K,
  value: V | null,
): Record<K, V> {
  const next = { ...map };
  if (value === null) {
    delete next[key];
  } else {
    next[key] = value;
  }
  return next;
}
