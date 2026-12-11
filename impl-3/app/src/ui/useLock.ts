import { useCallback, useRef, useState } from 'react';

/** 진행 중인 요청이 있으면 같은 동작을 다시 시작하지 않는다 (ref 로 즉시 막고, busy 로 버튼을 끈다). */
export function useLock() {
  const ref = useRef(false);
  const [busy, setBusy] = useState(false);
  const run = useCallback(async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    if (ref.current) {
      return undefined;
    }
    ref.current = true;
    setBusy(true);
    try {
      return await fn();
    } finally {
      ref.current = false;
      setBusy(false);
    }
  }, []);
  return { busy, run };
}
