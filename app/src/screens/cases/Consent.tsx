import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { consentApi, ConsentKind, ConsentState, stateOf } from '../../api/cases';
import { color, s } from '../../community/ui/kit';
import { errMsg } from '../../community/ui/useLoad';
import { Card, OptionRow, p, TextLink } from './parts';
import { fmtDate } from './plusShared';

/** 고지문 한 줄. 서버 문장이 "이름: 내용" 꼴이면 이름을 굵게 따로 세워 표처럼 읽히게 한다. label 은 문장에 이름이 없을 수 있는 줄의 이름. */
function NoticeLine({ label, children, testID }: { label?: string; children: string; testID?: string }) {
  const split = label && !children.startsWith(`${label}: `) ? null : children.match(/^([^:]{1,20}): ([\s\S]+)$/);
  const name = label ?? split?.[1];
  return (
    <View testID={testID} style={n.line}>
      {name ? <Text style={n.name}>{name}</Text> : null}
      <Text style={n.body}>{split?.[2] ?? children}</Text>
    </View>
  );
}

/** 서버가 준 고지문을 그대로 보여 준다. 확정되지 않은 항목은 서버 문구의 <확정 필요> 로 보인다. */
export function NoticeText({ st }: { st: ConsentState }) {
  const t = st.notice;
  return (
    <View testID={`notice-${st.kind}`} style={n.lines}>
      <Text style={p.strong}>{t.title}</Text>
      <NoticeLine label="목적">{t.purpose}</NoticeLine>
      <NoticeLine label="항목">{t.items.map(i => `· ${i}`).join('\n')}</NoticeLine>
      <NoticeLine>{t.masking}</NoticeLine>
      {t.safety_alert ? <NoticeLine testID={`notice-safety-alert-${st.kind}`}>{t.safety_alert}</NoticeLine> : null}
      {t.participation_record ? <NoticeLine testID={`notice-participation-${st.kind}`}>{t.participation_record}</NoticeLine> : null}
      <NoticeLine label="받는 곳">{t.recipient}</NoticeLine>
      <NoticeLine label="이전 국가">{t.country}</NoticeLine>
      <NoticeLine label="이전 시기·방법">{t.transfer_time_method}</NoticeLine>
      <NoticeLine>{t.period}</NoticeLine>
      <NoticeLine>{t.retention}</NoticeLine>
      <NoticeLine>{t.refusal}</NoticeLine>
      <NoticeLine>{t.withdrawal}</NoticeLine>
      <Text style={s.hint} testID={`notice-version-${st.kind}`}>고지문 버전 {st.current_version}</Text>
    </View>
  );
}

/** 동의 한 건의 상태: 고지문은 눌러서 펼치고, 철회는 접힌 채로도 바로 보인다. */
export function ConsentStatus({ st, id, onWithdraw }: { st: ConsentState; id: (part: string) => string; onWithdraw?: () => void }) {
  const [open, setOpen] = useState(false);
  const isPublic = st.kind === 'CASE_PUBLIC';
  return (
    <>
      <Text style={p.strong}>{st.notice.title}</Text>
      <Text style={p.small} testID={id('state')}>
        {st.agreed ? `동의함 · ${st.agreed_at ? fmtDate(st.agreed_at) : ''}` : st.agreed_version ? '고지문이 바뀌어 다시 동의가 필요해요' : '동의하지 않았어요'}
      </Text>
      <View style={n.links}>
        <TextLink label={open ? '고지문 닫기' : '고지문 보기'} expanded={open} testID={id('notice')} onPress={() => setOpen(v => !v)} />
        {onWithdraw ? (
          <TextLink label={isPublic ? '공개 동의 철회 (공개된 내 사연이 모두 내려가요)' : '동의 철회'} tone={isPublic ? 'danger' : 'plain'}
            testID={id('withdraw')} onPress={onWithdraw} />
        ) : null}
      </View>
      {open ? <NoticeText st={st} /> : null}
    </>
  );
}

/** 동의 카드: 동의한 상태면 한 줄로 줄이고, 아니면 고지문 전문을 펼쳐 두고 직접 체크하게 한다 (자동으로 동의를 기록하지 않는다). */
export function ConsentCard({ st, checked, onToggle, onWithdraw, testPrefix }: {
  st: ConsentState; checked: boolean; onToggle: () => void; onWithdraw?: () => void; testPrefix: string;
}) {
  return (
    <Card testID={`${testPrefix}-card`}>
      {st.agreed ? <ConsentStatus st={st} id={part => `${testPrefix}-${part}`} onWithdraw={onWithdraw} /> : (
        <>
          <NoticeText st={st} />
          {st.agreed_version ? <Text style={p.small}>고지문이 바뀌어 다시 동의가 필요해요.</Text> : null}
          {st.agreed_version && st.kind === 'CASE_AI_PROCESSING' ? (
            <Text style={s.body} testID={`${testPrefix}-reconsent-warning`}>
              다시 동의하면, 이미 진술을 제출한 진행 중 비교는 종료되고 상대 진술과 비교 결과가 삭제될 수 있어요.
            </Text>
          ) : null}
          <OptionRow role="checkbox" label={checked ? '동의했어요' : '위 내용을 읽었고 동의해요'} selected={checked} onPress={onToggle} testID={`${testPrefix}-check`} />
        </>
      )}
    </Card>
  );
}

/** 동의 상태 불러오기. 철회는 서버에 알린 뒤 목록을 다시 읽는다. */
export function useConsents() {
  const [list, setList] = useState<ConsentState[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setList(await consentApi.list());
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    }
  }, []);
  useEffect(() => { reload(); }, [reload]);
  const withdraw = useCallback(async (kind: ConsentKind) => {
    try {
      await consentApi.withdraw(kind);
      await reload();
      return true;
    } catch (e) {
      setError(errMsg(e));
      return false;
    }
  }, [reload]);
  return { list, error, reload, withdraw, state: (k: ConsentKind) => stateOf(list, k) };
}

/** 서버에 지금 고지문의 동의가 없다 (다른 기기에서 철회했거나 고지문이 바뀜). 부른 화면은 체크를 지우고 동의 상태를 다시 읽는다. */
export const isConsentError = (e: unknown) => e instanceof ApiError && (e.code === 'CONSENT_REQUIRED' || e.code === 'CONSENT_VERSION_INVALID');

/** 고지문 체크. 체크할 때 본 버전을 기억해서, 고지문이 바뀌면 저절로 풀린 것으로 본다. */
export function useNoticeCheck(st: ConsentState | null, reload: () => Promise<void>) {
  const [version, setVersion] = useState<string | null>(null);
  const checked = !!st && version === st.current_version;
  const clear = () => setVersion(null);
  /** 체크한 고지문에 동의를 기록한다. 기록에 쓴 체크는 지운다: 뒤이은 요청이 실패해도 다시 읽은 agreed 로 이어지고, 그사이 철회했다면 새로 체크해야 한다. */
  const grant = async () => {
    await consentApi.grant(st!.kind, st!.current_version);
    clear();
    await reload();
  };
  return { checked, toggle: () => setVersion(checked || !st ? null : st.current_version), clear, grant };
}

const n = StyleSheet.create({
  lines: { gap: 12, paddingBottom: 8 },
  line: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 14, rowGap: 2 },
  name: { flexBasis: 116, fontSize: 14, fontWeight: '700', color: color.text, lineHeight: 21 },
  body: { flexGrow: 1, flexShrink: 1, flexBasis: 240, minWidth: 0, fontSize: 14, color: color.text, lineHeight: 21 },
  links: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 8, marginLeft: -8, marginBottom: -8 },
});
