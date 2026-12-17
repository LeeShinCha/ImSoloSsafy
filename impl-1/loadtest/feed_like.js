// P-03 부하 테스트 (k6): 로그인된 가짜 사용자 → 추천 피드 → 좋아요.
// 준비: staging에 가짜 사용자 5,000명과 토큰 만들기
//   python manage.py seed_fake_users 5000 --tokens tokens.txt   (backend/, staging DB에서만)
//   python manage.py enqueue_cron RECOMPUTE_ALL   → worker가 끝낼 때까지 기다린 뒤 걸린 시간 기록
// 실행: k6 run -e BASE=https://staging.example -e TOKENS=tokens.txt loadtest/feed_like.js
import http from 'k6/http';
import { check, sleep } from 'k6';
import { SharedArray } from 'k6/data';

const BASE = __ENV.BASE || 'http://localhost:8000';
const tokens = new SharedArray('tokens', () => open(__ENV.TOKENS || 'tokens.txt').split('\n').filter(Boolean));

export const options = {
  scenarios: {
    browse: { executor: 'ramping-vus', stages: [{ duration: '1m', target: 50 }, { duration: '3m', target: 200 }, { duration: '1m', target: 0 }] },
  },
  thresholds: {
    'http_req_duration{name:feed}': ['p(95)<500'], // 목표값은 팀이 정한다 (P-03)
    http_req_failed: ['rate<0.01'],
  },
};

export default function () {
  const token = tokens[(__VU * 7919 + __ITER) % tokens.length];
  const headers = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };
  const feed = http.get(`${BASE}/api/v1/recommendations`, { headers, tags: { name: 'feed' } });
  check(feed, { 'feed 200': (r) => r.status === 200 });
  const items = feed.status === 200 ? feed.json('items') : [];
  if (items && items.length) {
    const target = items[Math.floor(Math.random() * items.length)];
    const kind = Math.random() < 0.3 ? 'LIKE' : 'PASS';
    const r = http.post(`${BASE}/api/v1/reactions`, JSON.stringify({ target_id: target.user_id, kind }), {
      headers,
      tags: { name: 'react' },
    });
    check(r, { 'react ok': (x) => [200, 409, 429].includes(x.status) });
  }
  sleep(1);
}
