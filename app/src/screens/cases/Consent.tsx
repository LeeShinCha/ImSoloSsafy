import { Text, View } from 'react-native';

import { ConsentState } from '../../api/cases';
import { Button, Card, Chip, s } from '../../community/ui/kit';

/** 서버가 준 고지문을 그대로 보여 준다. 확정되지 않은 항목은 서버 문구의 <확정 필요> 로 보인다. */
export function NoticeText({ st }: { st: ConsentState }) {
  const n = st.notice;
  return (
    <View testID={`notice-${st.kind}`} style={{ gap: 4 }}>
      <Text style={s.h2}>{n.title}</Text>
      <Text style={s.sub} testID={`notice-version-${st.kind}`}>고지문 버전 {st.current_version}</Text>
      <Text style={s.body}>목적: {n.purpose}</Text>
      <Text style={s.body}>항목: {n.items.join(', ')}</Text>
      <Text style={s.body}>{n.masking}</Text>
      {n.safety_alert ? <Text style={s.body} testID={`notice-safety-alert-${st.kind}`}>{n.safety_alert}</Text> : null}
      {n.participation_record ? <Text style={s.body} testID={`notice-participation-${st.kind}`}>{n.participation_record}</Text> : null}
      <Text style={s.body}>받는 곳: {n.recipient}</Text>
      <Text style={s.body}>{n.country}</Text>
      <Text style={s.body}>{n.transfer_time_method}</Text>
      <Text style={s.body}>{n.period}</Text>
      <Text style={s.body}>{n.retention}</Text>
      <Text style={s.body}>{n.refusal}</Text>
      <Text style={s.body}>{n.withdrawal}</Text>
    </View>
  );
}

/** 동의 카드: 동의한 상태면 철회 버튼, 아니면 직접 체크해야 한다 (자동으로 동의를 기록하지 않는다). */
export function ConsentCard({ st, checked, onToggle, onWithdraw, withdrawLabel = '동의 철회', testPrefix }: {
  st: ConsentState; checked: boolean; onToggle: () => void; onWithdraw?: () => void; withdrawLabel?: string; testPrefix: string;
}) {
  return (
    <Card testID={`${testPrefix}-card`}>
      <NoticeText st={st} />
      {st.agreed ? (
        <>
          <Text style={s.sub} testID={`${testPrefix}-state`}>동의함 · {st.agreed_at?.slice(0, 10)}</Text>
          {onWithdraw ? <Button title={withdrawLabel} kind="ghost" testID={`${testPrefix}-withdraw`} onPress={onWithdraw} /> : null}
        </>
      ) : (
        <>
          {st.agreed_version ? <Text style={s.sub}>고지문이 바뀌어 다시 동의가 필요해요.</Text> : null}
          {st.agreed_version && st.kind === 'CASE_AI_PROCESSING' ? (
            <Text style={s.body} testID={`${testPrefix}-reconsent-warning`}>
              다시 동의하면, 이미 진술을 제출한 진행 중 비교는 종료되고 상대 진술과 비교 결과가 삭제될 수 있어요.
            </Text>
          ) : null}
          <Chip label={checked ? '동의했어요' : '위 내용을 읽었고 동의해요'} selected={checked} onPress={onToggle} testID={`${testPrefix}-check`} />
        </>
      )}
    </Card>
  );
}

import { useCallback, useEffect, useState } from 'react';

import { consentApi, ConsentKind, stateOf } from '../../api/cases';
import { errMsg } from '../../community/ui/useLoad';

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
