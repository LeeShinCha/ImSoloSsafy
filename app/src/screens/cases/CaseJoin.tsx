import { useState } from 'react';
import { Text } from 'react-native';

import { dualApi } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Field, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { dualMsg, DualSteps, LinkCodeCard } from './dualShared';
import { Button, ErrorText, Lead, Note, Page } from './parts';

/** 초대 코드 입력. 성공하면 상대에게 알려 줄 연결 확인값을 보여 준다 (이 화면 상태로만 들고 있다). */
export function CaseJoin() {
  const nav = useNav();
  const name = getFeatureName();
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [joined, setJoined] = useState<{ caseId: number; link: string | null } | null>(null);
  const [canRenew, setCanRenew] = useState(false);
  const { busy, run } = useLock();

  const submit = () => run(async () => {
    if (!code.trim()) return;
    try {
      const r = await dualApi.redeem(code.trim());
      setCode('');
      setJoined({ caseId: r.case_id, link: r.link_code });
      setError(null);
      dualApi.status(r.case_id).then(st => setCanRenew(!!st.me.can_renew_link), () => {});
    } catch (e) {
      setError(dualMsg(e)); // 코드가 안 되는 이유는 모두 같은 문구
    }
  });
  const renew = () => run(async () => {
    if (!joined) return;
    try {
      const st = await dualApi.renew(joined.caseId);
      setJoined({ caseId: joined.caseId, link: st.state === 'ENDED' ? null : st.link_code ?? null });
      setCanRenew(!!st.me.can_renew_link);
      setError(null);
    } catch (e) {
      setError(dualMsg(e));
    }
  });
  const write = () => nav.replace('CaseDualWrite', { caseId: joined!.caseId });

  return (
    <Page>
      <DualSteps state={joined ? 'JOINED' : 'INVITED'} />
      {!joined ? (
        <>
          <Lead eyebrow={name} title="받은 코드를 입력해 주세요" text="코드를 입력해도 바로 분석이 시작되지는 않아요." />
          <Field label="초대 코드" value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} maxLength={40}
            testID="join-code" accessibilityLabel="초대 코드" />
          <ErrorText message={error} />
          <Button title={busy ? '확인하는 중…' : '참여하기'} testID="join-submit" disabled={busy || !code.trim()} onPress={submit} />
        </>
      ) : (
        <>
          <Lead eyebrow={name} title="참여했어요" />
          <Note testID="join-done">
            <Text style={s.body}>아래 확인값을 초대한 분께 이미 쓰는 채널로 알려 주세요. 그분이 확인해야 내 진술을 보낼 수 있어요.</Text>
          </Note>
          <LinkCodeCard code={joined.link} canRenew={canRenew || !joined.link} busy={busy} onRenew={renew} />
          <ErrorText message={error} />
          <Button title="내 진술 쓰기" testID="join-write" onPress={write} />
        </>
      )}
    </Page>
  );
}
