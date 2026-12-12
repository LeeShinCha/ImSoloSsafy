import { useEffect } from 'react';

import { api, type Schemas } from './client';

// 앱을 켤 때마다 새로 만드는 임의 값. 계정·기기 정보를 담지 않는다.
const session = Array.from({ length: 4 }, () => Math.random().toString(36).slice(2, 10).padEnd(8, '0')).join(
  '',
);

/** 테스트 화면이 열려 있는 동안 1분마다 '테스트 중' 신호를 보낸다 (실시간 참여 수). */
export function useHeartbeat(kind: Schemas['HeartbeatIn']['test_kind']) {
  useEffect(() => {
    const beat = () => {
      api.POST('/api/v1/stats/heartbeat', { body: { session, test_kind: kind } }).catch(() => {}); // 실패해도 테스트는 계속
    };
    beat();
    const timer = setInterval(beat, 60_000);
    return () => clearInterval(timer);
  }, [kind]);
}
