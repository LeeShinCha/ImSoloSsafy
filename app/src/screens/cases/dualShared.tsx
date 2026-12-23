// 양측 진술(DUAL) 화면이 함께 쓰는 조각: 오류 문구, 상태 불러오기, 연결 확인값 카드.
// 노출 원칙: 상대 진술·인용·위험 유형·누가 멈췄는지·읽음·제출 재촉은 어떤 화면에도 넣지 않는다.
// 코드·제목·사연 id 는 이동 params 와 로그에 넣지 않는다 (params 는 caseId 숫자 하나뿐). 저장소·캐시·로그에도 쓰지 않는다.
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Share, Text, View } from 'react-native';

import { casesApi, CasesConfig, dualApi, DualStatus } from '../../api/cases';
import { ApiError } from '../../api/client';
import { errMsg } from '../../community/ui/useLoad';
import { rememberFeatureName } from './branding';
import { Button, Card, CodeBox, p, Steps, TextLink } from './parts';

/** 둘이 쓰는 화면에서만 다르게 보여 줄 문구 (나머지 DUAL·INVITE 코드는 src/api/errors.ts). */
export const DUAL_MESSAGES: Record<string, string> = {
  CONSENT_REQUIRED: 'AI 분석 동의를 확인해 주세요. 고지문이 바뀌었다면 다시 읽고 동의해야 해요.',
  SANCTIONED: '지금은 사연 기능을 쓸 수 없어요. 내 정보에서 이용 제한을 확인해 주세요.',
};

export const dualMsg = (e: unknown) => (e instanceof ApiError && DUAL_MESSAGES[e.code]) || errMsg(e);
export const isEnded = (e: unknown) => e instanceof ApiError && e.code === 'DUAL_ENDED';
/** 접근 불가(403/404): 화면에 남은 비교 문장·확인값을 모두 비운다. */
export const isDenied = (e: unknown) => e instanceof ApiError && (e.status === 403 || e.status === 404) && e.code !== 'INVITE_INVALID';

/** 종료된 상태에는 확인값을 들고 있지 않는다. */
export const sanitize = (d: DualStatus): DualStatus => (d.state === 'ENDED' ? { ...d, link_code: null } : d);

/**
 * 최신 요청만 반영하는 불러오기: 요청 번호·화면 살아 있음·사연 id 를 확인해서, 늦게 도착한 응답이
 * 철회·종료·접근 거부 뒤에 비운 내용(비교 문장, 확인값)을 되살리지 못하게 한다.
 */
export const POLL_FIRST_MS = 5000;
export const POLL_MAX_MS = 30000;

export function useGuardedLoad<T>(caseId: number, fetcher: (id: number) => Promise<T>, clean?: (v: T) => T, shouldPoll?: (v: T) => boolean) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const [tick, setTick] = useState(0);
  const alive = useRef(true);
  const idRef = useRef(caseId);
  idRef.current = caseId;
  useEffect(() => { alive.current = true; return () => { alive.current = false; seq.current += 1; }; }, []);
  /** 진행 중인 요청의 응답을 버리고 상태를 비운다. */
  const clear = useCallback(() => { seq.current += 1; setData(null); }, []);
  /** 화면이 직접 받은 새 상태를 반영한다 (이전 요청의 응답은 버린다). */
  const put = useCallback((v: T) => { seq.current += 1; setData(clean ? clean(v) : v); setError(null); }, [clean]);
  const load = useCallback(async (silent: boolean) => {
    const mine = ++seq.current;
    const id = caseId;
    if (!silent) setLoading(true);
    try {
      const d = await fetcher(id);
      if (alive.current && mine === seq.current && idRef.current === id) { setData(clean ? clean(d) : d); setError(null); }
    } catch (e) {
      if (alive.current && mine === seq.current && idRef.current === id) {
        if (isDenied(e)) setData(null);
        else if (silent && !isEnded(e)) setTick(n => n + 1); // 일시적 실패(네트워크·5xx): 다음 간격으로 다시 예약한다. 접근 거부·종료에서만 멈춘다
        setError(dualMsg(e));
      }
    } finally {
      if (alive.current && mine === seq.current) setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [caseId]);
  const reload = useCallback(() => load(false), [load]);
  useEffect(() => { setData(null); reload(); }, [reload]);

  // 기다리는 상태에서만 5초부터 늘려 가며(최대 30초) 다시 읽는다. 화면이 내려가면(언마운트) 멈추고, 앱이 백그라운드면 건너뛴다.
  // 끝난 상태(shouldPoll 거짓)·접근 거부(data 비움)에서는 멈춘다. 응답은 위의 요청 번호 검사를 그대로 거친다.
  const attempt = useRef(0);
  const lastKey = useRef<string>('');
  useEffect(() => {
    if (!shouldPoll || !data || !shouldPoll(data)) { attempt.current = 0; return undefined; }
    const key = JSON.stringify((data as { state?: unknown }).state ?? null);
    if (key !== lastKey.current) { lastKey.current = key; attempt.current = 0; }
    const delay = Math.min(POLL_MAX_MS, POLL_FIRST_MS * 1.5 ** attempt.current);
    const t = setTimeout(() => {
      attempt.current += 1;
      if (AppState.currentState !== 'background' && AppState.currentState !== 'inactive') load(true);
      else setTick(n => n + 1);
    }, delay);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, tick]);
  return { data, error, setError, loading, reload, clear, put };
}

/** 서버의 공개 스위치(둘이 쓰기·플러스). 한 번만 읽고, 꺼짐·오류·로딩 중에는 숨긴다 (기본 false).
 *  꺼진 것과 아직 모르는 것을 가려야 하는 화면은 ready(읽었다)·failed(못 읽었다)를 보고 reload 로 다시 읽는다. */
export function useSwitches(): { dual: boolean; plus: boolean; ready: boolean; failed: boolean; reload: () => void } {
  const [cfg, setCfg] = useState<CasesConfig | null | undefined>(undefined); // undefined 는 읽는 중, null 은 못 읽음
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let alive = true;
    casesApi.config().then(c => { rememberFeatureName(c); if (alive) setCfg(c ?? null); }).catch(() => { if (alive) setCfg(null); });
    return () => { alive = false; };
  }, [tries]);
  const reload = () => { setCfg(undefined); setTries(n => n + 1); };
  return { dual: cfg?.dual_enabled === true, plus: cfg?.plus_enabled === true, ready: !!cfg, failed: cfg === null, reload };
}

/** 상대나 안전 확인을 기다리는 상태 (사용자가 할 일이 없는 때). COMPARED·HELD·ENDED 는 끝난 상태라 읽지 않는다. */
export const waitingStatus = (d: DualStatus) =>
  d.state === 'CHECKING' || d.state === 'INVITED' || d.state === 'CONFIRMED' || (d.state === 'JOINED' && d.me.side === 'B');

export const useDualStatus = (caseId: number) => useGuardedLoad<DualStatus>(caseId, dualApi.status, sanitize, waitingStatus);

/** 만료 시각을 짧게. */
export function fmtTime(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getMonth() + 1}월 ${d.getDate()}일 ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const STEPS = ['초대', '연결 확인', '각자 쓰기', '비교'];
const STEP_AT: Record<string, number> = { INVITE_NEEDED: 1, INVITED: 1, JOINED: 2, CONFIRMED: 3, CHECKING: 4, COMPARED: 4, HELD: 4 };
/** 둘이 쓰기 진행 단계. 양쪽이 똑같이 보는 공통 상태(state)만으로 그린다. 끝난 비교에는 그리지 않는다. */
export function DualSteps({ state }: { state?: string }) {
  const current = STEP_AT[state ?? ''];
  return current ? <Steps labels={STEPS} current={current} /> : null;
}

/** 참여자(B)가 초대한 사람(A)에게 알려 줄 연결 확인값. 이미 쓰는 채널로 직접 전하게 한다. */
export function LinkCodeCard({ code, canRenew, busy, onRenew }: { code?: string | null; canRenew: boolean; busy: boolean; onRenew: () => void }) {
  return (
    <Card testID="link-card">
      <Text style={p.strong}>연결 확인값</Text>
      {code ? (
        <>
          <CodeBox testID="link-code">{code}</CodeBox>
          <Text style={p.small}>이 값을 초대한 분께 이미 쓰는 채널(직접 만나서, 메신저 등)로 전해 주세요. 그분이 입력해야 연결이 확정돼요.</Text>
        </>
      ) : (
        <Text style={p.small} testID="link-none">지금 쓸 수 있는 확인값이 없어요.</Text>
      )}
      {canRenew ? <TextLink label="새 확인값 받기" testID="link-renew" disabled={busy} onPress={onRenew} /> : null}
    </Card>
  );
}

/** 초대 코드는 한 번만 보이므로 바로 옮겨 적거나 공유할 수 있게 한다. 공유 창이 없는 브라우저에서는 복사하고, 어떻게 됐는지 글로 알린다. */
export function ShareCodeButton({ code }: { code: string }) {
  const [told, setTold] = useState<string | null>(null);
  const copy = async () => {
    const clip = (globalThis as { navigator?: { clipboard?: { writeText(text: string): Promise<void> } } }).navigator?.clipboard;
    try {
      if (!clip) throw new Error('no clipboard');
      await clip.writeText(code);
      setTold('코드를 복사했어요.');
    } catch {
      setTold('복사하지 못했어요. 위의 코드를 직접 옮겨 적어 주세요.');
    }
  };
  const share = () => {
    setTold(null);
    Share.share({ message: code }).catch((e: unknown) => { if ((e as { name?: string } | null)?.name !== 'AbortError') copy(); }); // 공유 창을 그냥 닫은 것은 실패가 아니다
  };
  return (
    <>
      <Button title="코드 복사·공유" testID="invite-copy" onPress={share} />
      <View accessibilityLiveRegion="polite">{told ? <Text style={[p.small, p.center]} testID="invite-copied">{told}</Text> : null}</View>
    </>
  );
}
