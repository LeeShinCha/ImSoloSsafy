// 플러스(세 사람 이상 사연) 화면이 함께 쓰는 조각: 상태 불러오기, 오류 문구, 표시 도우미.
import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { plusApi, PlusState } from '../../api/cases';
import { ApiError } from '../../api/client';
import { color } from '../../community/ui/kit';
import { errMsg } from '../../community/ui/useLoad';
import { useGen } from './coupleShared';
import { Pill } from './parts';

const MESSAGES: Record<string, string> = {
  PLUS_REQUIRED: '셋 이상 나오는 사연은 플러스에서 쓸 수 있어요.',
  PLUS_DISABLED: '지금은 셋 이상 나오는 사연을 쓸 수 없어요. 둘만 나오는 사연은 그대로 쓸 수 있어요.',
};
export const plusMsg = (e: unknown) => (e instanceof ApiError && MESSAGES[e.code]) || errMsg(e);
export const isPlusRequired = (e: unknown) => e instanceof ApiError && e.code === 'PLUS_REQUIRED';

/** 플러스 상태. 서버 스위치가 켜진 것을 안 뒤에만 읽는다 (꺼져 있으면 요청도 하지 않는다). */
export function usePlus(on: boolean) {
  const [data, setData] = useState<PlusState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const gen = useGen();
  const reload = useCallback(async () => {
    const n = gen.start();
    try {
      const d = await plusApi.get();
      if (gen.ok(n)) { setData(d); setError(null); }
    } catch (e) {
      if (gen.ok(n)) setError(plusMsg(e));
    }
  }, [gen]);
  useEffect(() => { if (on) reload(); }, [on, reload]);
  /** 결제·취소 응답을 반영한다 (먼저 보낸 조회의 늦은 응답은 버린다). */
  const put = useCallback((d: PlusState) => { gen.bump(); setData(d); setError(null); }, [gen]);
  return { on: on && data?.enabled !== false, data, active: data?.active === true, error, reload, put };
}
export type Plus = ReturnType<typeof usePlus>;

export const won = (n: number) => `${String(n).replace(/\B(?=(\d{3})+$)/g, ',')}원`;

/** 영수증 날짜. 해를 넘겨 볼 수 있으므로 연도까지 적는다. */
export function fmtDate(iso: string, withTime = false): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}년 ${d.getMonth() + 1}월 ${d.getDate()}일${withTime ? ` ${pad(d.getHours())}:${pad(d.getMinutes())}` : ''}`;
}

/** 잠긴 플러스 표시: 자물쇠 그림과 이름. 그림은 읽지 않는다 (옆의 글이 플러스에서 열린다고 말한다). */
export function PlusBadge({ locked }: { locked: boolean }) {
  return (
    <View style={x.badge}>
      {locked ? (
        <View aria-hidden testID="plus-lock" style={x.lock}>
          <View style={x.shackle} />
          <View style={x.body} />
        </View>
      ) : null}
      <Pill label="플러스" tone="main" />
    </View>
  );
}

const x = StyleSheet.create({
  badge: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  lock: { alignItems: 'center' },
  shackle: { width: 9, height: 7, borderWidth: 2, borderBottomWidth: 0, borderColor: color.sub, borderTopLeftRadius: 5, borderTopRightRadius: 5 },
  body: { width: 14, height: 10, borderRadius: 3, backgroundColor: color.sub },
});
