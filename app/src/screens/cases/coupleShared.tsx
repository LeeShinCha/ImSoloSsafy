// 커플 연결(시시비비) 화면이 함께 쓰는 조각: 스위치, 고지문·동의, 오류 문구, 요청 세대 확인, 확인 대화상자.
// 노출 원칙: 상대 계정 식별자·제목·사연 본문은 어떤 화면에도 없다. 코드·확인 번호·답변 초안은 화면 상태로만 들고 저장소·로그·이동 params 에 넣지 않는다.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Alert, Text, View } from 'react-native';

import { casesApi, coupleApi, CoupleNotice } from '../../api/cases';
import { ApiError } from '../../api/client';
import { Card, Chip, s } from '../../community/ui/kit';
import { errMsg } from '../../community/ui/useLoad';
import { rememberFeatureName } from './branding';

/** 서버의 커플 공개 스위치. 한 번만 읽고, 누락·꺼짐·오류·로딩 중에는 숨긴다 (기본 false). */
export function useCoupleEnabled(): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    let alive = true;
    casesApi.config().then(c => { rememberFeatureName(c); if (alive) setOn(c?.couple_enabled === true); }).catch(() => { if (alive) setOn(false); });
    return () => { alive = false; };
  }, []);
  return on;
}

const code = (e: unknown) => (e instanceof ApiError ? e.code : '');
/** 고지문 버전이 바뀌었다: 새 고지문을 다시 읽고 동의해야 한다. */
export const isNoticeError = (e: unknown) => code(e) === 'CONSENT_VERSION_INVALID' || code(e) === 'COUPLE_NOTICE_OUTDATED';
/** 연결이 없거나 더는 쓸 수 없다: 화면에 남은 내용을 비우고 목록을 다시 읽는다. */
export const isGone = (e: unknown) => code(e) === 'COUPLE_NOT_FOUND' || code(e) === 'COUPLE_NOT_ACTIVE';
export const isDisabled = (e: unknown) => code(e) === 'COUPLE_DISABLED';
export const isStaleShare = (e: unknown) => code(e) === 'COUPLE_SHARE_STALE';

const MESSAGES: Record<string, string> = {
  CONSENT_VERSION_INVALID: '고지문이 바뀌었어요. 새 고지문을 읽고 다시 동의해 주세요.',
  COUPLE_SHARE_UNAVAILABLE: '이 사연은 지금 공유할 수 없어요. 잠시 뒤에 다시 해 보거나 다른 사연을 골라 주세요.',
  COUPLE_ANSWER_IDENTIFIABLE: '연락처·계정·번호 같은 개인정보는 빼고 적어 주세요.',
};
export const coupleMsg = (e: unknown) => (e instanceof ApiError && MESSAGES[e.code]) || errMsg(e);

/** 요청 세대: 새 요청을 시작하면 이전 응답을 버리고, 화면이 내려가도 버린다. 늦게 온 응답이 비운 내용을 되살리지 못하게 한다. */
export function useGen() {
  const g = useRef(0);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; g.current += 1; }; }, []);
  const start = useCallback(() => ++g.current, []);
  const ok = useCallback((n: number) => alive.current && n === g.current, []);
  const bump = useCallback(() => { g.current += 1; }, []);
  return useMemo(() => ({ start, ok, bump }), [start, ok, bump]);
}

/** 확인 대화상자. 확인을 눌러야만 onOk 가 불린다. */
export function confirmAlert(title: string, message: string, okText: string, onOk: () => void) {
  Alert.alert(title, message, [
    { text: '취소', style: 'cancel' },
    { text: okText, style: 'destructive', onPress: onOk },
  ]);
}

export const END_WARNING = '공유한 항목과 두 분의 답변이 모두 삭제돼요. 되돌릴 수 없어요.';

/** 고지문을 읽고 직접 체크해야 하는 동의. 서버가 준 버전을 그대로 되돌려 보낸다. 고지문이 바뀌었다는 오류에는 refresh() 로 다시 받고 체크를 푼다. */
export function useCoupleNotice() {
  const [notice, setNotice] = useState<CoupleNotice | null>(null);
  const [checked, setChecked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const gen = useGen();
  const refresh = useCallback(async () => {
    const n = gen.start();
    setChecked(false);
    try {
      const v = await coupleApi.notice();
      if (gen.ok(n)) { setNotice(v); setError(null); }
    } catch (e) {
      if (gen.ok(n)) setError(coupleMsg(e));
    }
  }, [gen]);
  useEffect(() => { refresh(); }, [refresh]);
  return { notice, checked, setChecked, error, refresh };
}

/** 서버가 준 고지문을 그대로 보여 주고 동의 체크를 받는다. */
export function CoupleConsent({ notice, checked, onToggle }: { notice: CoupleNotice | null; checked: boolean; onToggle: () => void }) {
  if (!notice) return null;
  const n = notice.notice;
  const rest = Object.entries(n).filter(([k, v]) => k !== 'title' && k !== 'items' && typeof v === 'string') as [string, string][];
  return (
    <Card testID="couple-notice">
      <Text style={s.h2}>{String(n.title ?? '')}</Text>
      <Text style={s.sub} testID="couple-notice-version">고지문 버전 {notice.version}</Text>
      <View style={{ gap: 4 }}>
        {typeof n.purpose === 'string' ? <Text style={s.body}>{n.purpose}</Text> : null}
        {Array.isArray(n.items) ? n.items.map((it, i) => <Text key={i} style={s.body} testID={`couple-notice-item-${i}`}>· {String(it)}</Text>) : null}
        {rest.filter(([k]) => k !== 'purpose').map(([k, v]) => <Text key={k} style={s.body}>{v}</Text>)}
      </View>
      <Chip label={checked ? '동의했어요' : '위 내용을 읽었고 동의해요'} selected={checked} onPress={onToggle} testID="couple-consent-check" />
    </Card>
  );
}
