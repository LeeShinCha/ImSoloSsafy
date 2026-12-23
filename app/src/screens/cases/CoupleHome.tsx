import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Pressable, StyleSheet, Text, View } from 'react-native';

import { coupleApi, CoupleLink } from '../../api/cases';
import { Button, color, ErrorText, Field, Loading, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { CoupleInvite } from './CoupleInvite';
import { CoupleJoin } from './CoupleJoin';
import { CoupleQuestions } from './CoupleQuestions';
import { CoupleShares } from './CoupleShares';
import {
  confirmAlert, CoupleConsent, coupleMsg, END_MATCHING_NOTE, END_WARNING, isDisabled, isGone, isNoticeError, useCoupleNotice, useGen,
} from './coupleShared';
import { fmtTime } from './dualShared';
import { Lead, Note, p, Page, Pill, PressCard, spaceKey, TextLink } from './parts';

const STATE_LABEL: Record<string, string> = { PENDING: '확인 대기 중', ACTIVE: '연결됨', DECLINED: '거절됨', ENDED: '끝난 연결' };
const stateLabel = (l: CoupleLink) => STATE_LABEL[l.state] ?? l.state;
const stateTone = (l: CoupleLink) => (l.state === 'ACTIVE' ? 'main' : l.state === 'PENDING' ? 'warn' : 'plain');
const has = (l: CoupleLink, a: string) => l.allowed_actions.includes(a);

function Tab({ label, selected, onPress, testID }: { label: string; selected: boolean; onPress: () => void; testID: string }) {
  return (
    <Pressable accessibilityRole="tab" aria-selected={selected} testID={testID} onPress={onPress} {...spaceKey(onPress)} style={[h.tab, selected && p.fillPrimary]}>
      <Text style={[h.tabText, selected && p.onPrimary]}>{label}</Text>
    </Pressable>
  );
}

/** 연결 상세: 상태·허용 동작(allowed_actions)에 따라 버튼이 정해진다. 상대는 "상대" 로만 부른다.
 *  canStart=false 면 서버가 확정·공유·답변을 받지 않으므로 보기·거두기·거절·끊기만 남긴다. */
function LinkView({ id, canStart, onBack, onGone, onDisabled }: { id: number; canStart: boolean; onBack: () => void; onGone: () => void; onDisabled: () => void }) {
  const [link, setLink] = useState<CoupleLink | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [code, setCode] = useState('');
  const [tab, setTab] = useState<'shares' | 'questions'>('shares');
  const [epoch, setEpoch] = useState(0);
  const [hidden, setHidden] = useState(false);
  const { notice, checked, setChecked, error: noticeError, refresh } = useCoupleNotice();
  const { busy, run } = useLock();
  const gen = useGen();

  const fail = useCallback((e: unknown) => {
    setError(coupleMsg(e));
    if (isGone(e)) { gen.bump(); setLink(null); onGone(); }
    else if (isDisabled(e)) onDisabled();
  }, [gen, onGone, onDisabled]);

  /** 연결 상태를 서버에서 다시 읽는다. 이 읽기가 성공하고 아직 ACTIVE 일 때만 true (상대 콘텐츠를 보여도 되는 때). */
  const load = useCallback(async (): Promise<boolean> => {
    const n = gen.start();
    try {
      const l = await coupleApi.get(id);
      if (gen.ok(n)) { setLink(l); setError(null); return l.state === 'ACTIVE'; }
    } catch (e) {
      if (gen.ok(n)) fail(e);
    }
    return false;
  }, [gen, id, fail]);
  useEffect(() => { setLink(null); load(); }, [load]);

  // 앱이 백그라운드로 가면 상대 콘텐츠를 지우고, 복귀 확인 요청(세대)도 무효로 만든다. 돌아오면 최신 연결 상태를 먼저 확인하고, 아직 연결 중일 때만 다시 보여 준다 (확인 전·확인 실패 때는 숨긴 채 둔다).
  // 탭을 다시 여는 순간에는 앱이 지금도 active 이고 이 요청이 가장 최근 복귀 확인일 때만 연다 (확인 중에 다시 백그라운드로 갔다면 늦게 온 ACTIVE 응답으로 상대 콘텐츠를 되살리지 않는다).
  const resume = useRef(0);
  useEffect(() => {
    const sub = AppState.addEventListener('change', st => {
      if (st === 'active') {
        const r = ++resume.current;
        load().then(ok => {
          if (ok && resume.current === r && AppState.currentState === 'active') { setEpoch(n => n + 1); setHidden(false); }
        });
      } else { resume.current += 1; setHidden(true); }
    });
    return () => sub.remove();
  }, [load]);
  // 새로고침: 연결 상태를 다시 읽고 공유·질문 탭을 새로 불러온다.
  // 자동 복귀와 같은 가드(복귀 세대 + 지금도 active)를 쓴다: 새로고침 → 백그라운드 → 늦은 ACTIVE 응답으로 탭을 되살리지 않는다.
  const refreshTab = () => {
    const r = ++resume.current;
    load().then(ok => {
      if (ok && resume.current === r && AppState.currentState === 'active') { setEpoch(n => n + 1); setHidden(false); }
    });
  };

  const confirm = () => run(async () => {
    if (!notice || !checked || !code.trim()) return;
    const n = gen.start();
    try {
      const l = await coupleApi.confirm(id, code.trim(), notice.version);
      if (gen.ok(n)) { setLink(l); setCode(''); setError(null); }
    } catch (e) {
      if (!gen.ok(n)) return;
      fail(e);
      if (isNoticeError(e)) refresh();
    }
  });
  const leave = (kind: 'decline' | 'end') => run(async () => {
    const n = gen.start();
    try {
      await (kind === 'decline' ? coupleApi.decline(id) : coupleApi.end(id));
      if (gen.ok(n)) { setLink(null); onGone(); }
    } catch (e) {
      if (gen.ok(n)) fail(e);
    }
  });
  const askDecline = () => confirmAlert('연결 거절·취소', `연결을 닫아요. ${END_WARNING}`, '닫기', () => { leave('decline'); });
  const askEnd = () => confirmAlert('연결 끊기', `연결을 끊어요. ${END_WARNING} ${END_MATCHING_NOTE}`, '끊기', () => { leave('end'); });

  const live = link && (link.state === 'PENDING' || link.state === 'ACTIVE');
  return (
    <Page>
      <Lead title={`${getFeatureName()} · 연결`} />
      {!link && !error ? <Loading /> : null}
      <ErrorText message={error} />
      {link ? (
        <Note testID="couple-link">
          <Text style={p.strong} testID="couple-link-state">{stateLabel(link)}</Text>
          <Text style={p.small}>{link.my_role === 'A' ? '내가 초대했어요' : '내가 참여했어요'} · 상대의 이름이나 계정은 보이지 않아요</Text>
          {link.state === 'PENDING' && link.expires_at ? <Text style={p.small}>{fmtTime(link.expires_at)}까지 확인해야 해요</Text> : null}
        </Note>
      ) : null}

      {link?.state === 'PENDING' && canStart && has(link, 'CONFIRM') ? (
        <>
          <Text style={s.body}>상대가 알려 주는 확인 코드를 입력하면 연결이 확정돼요.</Text>
          <ErrorText message={noticeError} />
          <CoupleConsent notice={notice} checked={checked} onToggle={() => setChecked(!checked)} />
          <Field label="확인 코드" value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} maxLength={20}
            testID="couple-confirm-code" accessibilityLabel="확인 코드" />
          <Button title={busy ? '확인하는 중…' : '연결 확정하기'} testID="couple-confirm-submit" disabled={busy || !notice || !checked || !code.trim()} onPress={confirm} />
        </>
      ) : null}
      {link?.state === 'PENDING' && !(canStart && has(link, 'CONFIRM')) ? (
        <Text style={s.body} testID="couple-waiting">{canStart && link.my_role === 'B' ? '상대(A)가 확인 코드를 입력하면 연결돼요.' : '지금은 확정할 수 없어요.'}</Text>
      ) : null}

      {link?.state === 'ACTIVE' && !hidden ? (
        <>
          <View accessibilityRole="tablist" testID="couple-tabs" style={h.tabs}>
            <Tab label="공유" selected={tab === 'shares'} testID="couple-tab-shares" onPress={() => setTab('shares')} />
            <Tab label="질문" selected={tab === 'questions'} testID="couple-tab-questions" onPress={() => setTab('questions')} />
          </View>
          {!canStart ? <Text style={p.small} testID="couple-view-only">지금은 새로 공유하거나 답할 수 없어요. 공유한 항목을 거두거나 연결을 끊을 수는 있어요.</Text> : null}
          {tab === 'shares'
            ? <CoupleShares key={`s${epoch}`} linkId={id} canAdd={canStart} onGone={onGone} />
            : <CoupleQuestions key={`q${epoch}`} linkId={id} canAnswer={canStart} onGone={onGone} />}
        </>
      ) : null}
      {link && !live ? <Text style={s.body} testID="couple-closed">이 연결은 끝났어요. 공유한 항목과 답변은 삭제됐어요.</Text> : null}
      <View>
        {link?.state === 'ACTIVE' ? <TextLink label="새로고침" testID="couple-refresh" onPress={refreshTab} /> : null}
        <TextLink label="목록으로" tone="plain" testID="couple-link-back" onPress={onBack} />
        {link?.state === 'PENDING' && has(link, 'DECLINE') ? (
          <TextLink label={link.my_role === 'B' ? '거절하기' : '취소하기'} tone="danger" testID="couple-decline" disabled={busy} onPress={askDecline} />
        ) : null}
        {link?.state === 'ACTIVE' && has(link, 'END') ? <TextLink label="연결 끊기" tone="danger" testID="couple-end" disabled={busy} onPress={askEnd} /> : null}
      </View>
    </Page>
  );
}

type View_ = { name: 'home' } | { name: 'invite' } | { name: 'join' } | { name: 'link'; id: number };

/** 커플 연결 홈(CaseHome 안에서 전환). 연결 목록·초대·참여. 코드와 상대 콘텐츠는 이동 params 에 넣지 않는다.
 *  canStart=false: 서버 스위치가 꺼져 새 연결은 만들 수 없고, 있는 연결을 보고 끊는 것만 된다. */
export function CoupleHome({ onClose, canStart }: { onClose: () => void; canStart: boolean }) {
  const name = getFeatureName();
  const [view, setView] = useState<View_>({ name: 'home' });
  const [links, setLinks] = useState<CoupleLink[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [disabled, setDisabled] = useState(false);
  const [info, setInfo] = useState<string | null>(null);
  const gen = useGen();

  const reload = useCallback(async () => {
    const n = gen.start();
    try {
      const l = await coupleApi.list();
      if (gen.ok(n)) { setLinks(l); setError(null); }
    } catch (e) {
      if (!gen.ok(n)) return;
      setLinks(null);
      setError(coupleMsg(e));
      if (isDisabled(e)) setDisabled(true);
    }
  }, [gen]);
  useEffect(() => { reload(); }, [reload]);

  const home = () => { setView({ name: 'home' }); setInfo(null); reload(); };
  // 연결이 없어졌거나 끝났다: 상세 화면의 내용을 비우고 목록을 다시 읽는다.
  const gone = useCallback(() => { setView({ name: 'home' }); setInfo('연결이 끝났거나 찾을 수 없어요.'); reload(); }, [reload]);
  const turnedOff = useCallback(() => setDisabled(true), []);

  if (disabled) {
    return (
      <Page>
        <Lead title={`${name} · 커플 연결`} />
        <Note><Text style={s.body} testID="couple-disabled">지금은 커플 연결을 쓸 수 없어요.</Text></Note>
        <TextLink label="돌아가기" tone="plain" testID="couple-close" onPress={onClose} />
      </Page>
    );
  }
  if (view.name === 'invite') return <CoupleInvite onBack={home} onChanged={reload} onDisabled={turnedOff} />;
  if (view.name === 'join') return <CoupleJoin onBack={home} onChanged={reload} onDisabled={turnedOff} />;
  if (view.name === 'link') return <LinkView id={view.id} canStart={canStart} onBack={home} onGone={gone} onDisabled={turnedOff} />;

  const liveLink = links?.some(l => l.state === 'PENDING' || l.state === 'ACTIVE') ?? false;
  return (
    <Page>
      <Lead title={`${name} · 커플 연결`} text="두 사람이 연결되면 내가 고른 항목만 상대에게 보여 주고, 같은 질문에 각자 답할 수 있어요. 연결만으로는 아무것도 보이지 않아요." />
      {info ? <Note><Text style={s.body} testID="couple-info">{info}</Text></Note> : null}
      <ErrorText message={error} />
      {!links && !error ? <Loading /> : null}
      {links && links.length === 0 ? <Text style={[s.body, p.center, p.empty]}>아직 연결이 없어요.</Text> : null}
      {links?.map(l => (
        <PressCard key={l.id} testID={`couple-${l.id}`} onPress={() => setView({ name: 'link', id: l.id })}>
          <Pill label={stateLabel(l)} tone={stateTone(l)} />
          <Text style={p.small}>{l.my_role === 'A' ? '내가 초대했어요' : '내가 참여했어요'} · 상대</Text>
        </PressCard>
      ))}
      {!canStart ? <Text style={p.small} testID="couple-manage-only">지금은 새로 연결할 수 없어요. 있는 연결을 확인하거나 끊을 수는 있어요.</Text> : null}
      {canStart && !liveLink ? (
        <View style={p.grid}>
          <View style={p.half}><Button title="상대 초대하기" testID="couple-invite" onPress={() => setView({ name: 'invite' })} /></View>
          <View style={p.half}><Button title="초대 코드 입력" kind="ghost" testID="couple-join" onPress={() => setView({ name: 'join' })} /></View>
        </View>
      ) : null}
      <View>
        <TextLink label="새로고침" testID="couple-reload" onPress={reload} />
        <TextLink label="돌아가기" tone="plain" testID="couple-close" onPress={onClose} />
      </View>
    </Page>
  );
}

const h = StyleSheet.create({
  tabs: { flexDirection: 'row', gap: 6, padding: 4, borderRadius: 12, backgroundColor: color.chip },
  tab: { flex: 1, minWidth: 0, alignItems: 'center', paddingVertical: 11, borderRadius: 9 },
  tabText: { fontSize: 15, fontWeight: '700', color: color.text, lineHeight: 22 },
});
