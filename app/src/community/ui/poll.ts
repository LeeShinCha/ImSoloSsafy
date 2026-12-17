// 서버가 일하는 동안 상태를 물어보는 간단한 폴링 (간격을 점점 늘린다. 상태가 바뀌면 멈춘다).
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';

import type { CaseStatus } from '../../api/cases';

export const POLL_FIRST_MS = 2000;
export const POLL_MAX_MS = 15000;
export const POLL_GIVE_UP_MS = 5 * 60 * 1000;

/** n번째(0부터) 대기 시간: 2초에서 시작해 1.5배씩, 최대 15초. */
export function pollDelay(attempt: number): number {
  return Math.min(POLL_MAX_MS, Math.round(POLL_FIRST_MS * Math.pow(1.5, attempt)));
}

/** 서버가 아직 일하는 중이면 true: 계속 물어본다. 질문이 와 있거나 끝났거나 실패하면 false(멈춘다). */
export function shouldPoll(status: CaseStatus | undefined, pendingSeq?: number | null): boolean {
  if (status === 'RECEIVED' || status === 'READY' || status === 'ANALYZING') {
    return true;
  }
  return status === 'QUESTIONING' && (pendingSeq === null || pendingSeq === undefined);
}

/**
 * active 가 true 인 동안 tick 을 backoff 간격으로 부른다. active 가 false 가 되면 멈추고, resetKey 가 바뀌면 간격을 처음부터.
 * 앱이 백그라운드로 가면 쉬고, 돌아오면 한 번 바로 확인한 뒤 이어간다. 5분이 지나면 멈추고 timedOut=true 가 된다(restart 로 다시).
 */
export function usePolling(tick: () => Promise<unknown> | void, active: boolean, resetKey: unknown = null) {
  const ref = useRef(tick);
  ref.current = tick;
  const [timedOut, setTimedOut] = useState(false);
  const [round, setRound] = useState(0);
  useEffect(() => {
    if (!active) {
      return;
    }
    setTimedOut(false);
    let stopped = false;
    let paused = AppState.currentState === 'background' || AppState.currentState === 'inactive';
    let attempt = 0;
    let waited = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const fire = async () => {
      try {
        await ref.current();
      } catch {
        // 네트워크 오류는 다음 시도에서 다시
      }
    };
    const loop = () => {
      if (stopped || paused) {
        return;
      }
      const d = pollDelay(attempt++);
      timer = setTimeout(async () => {
        waited += d;
        if (stopped || paused) {
          return;
        }
        await fire();
        if (stopped || paused) {
          return;
        }
        if (waited < POLL_GIVE_UP_MS) {
          loop();
        } else {
          setTimedOut(true);
        }
      }, d);
    };
    const sub = AppState.addEventListener('change', st => {
      if (st === 'background' || st === 'inactive') {
        paused = true;
        clearTimeout(timer);
      } else if (paused && !stopped) {
        paused = false;
        attempt = 0;
        fire().then(loop);
      }
    });
    loop();
    return () => {
      stopped = true;
      clearTimeout(timer);
      sub?.remove();
    };
  }, [active, resetKey, round]);
  const restart = useCallback(() => setRound(r => r + 1), []);
  return { timedOut, restart };
}
