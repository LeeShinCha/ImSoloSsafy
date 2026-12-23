import { useState } from 'react';
import { Text } from 'react-native';

import { coupleApi, CoupleRedeemed } from '../../api/cases';
import { Field, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { CoupleConsent, coupleMsg, isDisabled, isNoticeError, useCoupleNotice, useGen } from './coupleShared';
import { BackBar, Button, Card, CodeBox, ErrorText, Lead, Loading, p, Page } from './parts';

/** 초대 코드 입력. 성공하면 상대(A)에게 알려 줄 확인 코드를 한 번만 보여 준다 (이 화면 상태로만 들고 있다). */
export function CoupleJoin({ onBack, onChanged, onDisabled }: { onBack: () => void; onChanged: () => void; onDisabled: () => void }) {
  const name = getFeatureName();
  const { notice, checked, setChecked, error: noticeError, refresh } = useCoupleNotice();
  const [code, setCode] = useState('');
  const [joined, setJoined] = useState<CoupleRedeemed | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const gen = useGen();

  const submit = () => run(async () => {
    if (!notice || !checked || !code.trim()) return;
    const n = gen.start();
    try {
      const r = await coupleApi.redeem(code.trim(), notice.version);
      if (gen.ok(n)) { setCode(''); setJoined(r); setError(null); onChanged(); }
    } catch (e) {
      if (!gen.ok(n)) return;
      setError(coupleMsg(e));
      if (isNoticeError(e)) refresh();
      else if (isDisabled(e)) onDisabled();
    }
  });

  return (
    <Page head={<BackBar title={`${name} · 초대 코드 입력`} testID={joined ? undefined : 'couple-join-back'} onBack={joined ? undefined : onBack} />}>
      {joined ? null : <Lead text="받은 코드를 입력해 주세요. 코드를 입력해도 내 사연이나 분석 결과가 상대에게 보이지 않아요." />}
      {!joined ? (
        <>
          {!notice && !noticeError ? <Loading /> : null}
          <ErrorText message={noticeError} onRetry={notice ? undefined : refresh} />
          <CoupleConsent notice={notice} checked={checked} onToggle={() => setChecked(!checked)} />
          <Field label="초대 코드" value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} maxLength={40}
            testID="couple-join-code" accessibilityLabel="초대 코드" />
          <ErrorText message={error} />
          <Button title={busy ? '확인하는 중…' : '참여하기'} testID="couple-join-submit" disabled={busy || !notice || !checked || !code.trim()} onPress={submit} />
        </>
      ) : (
        <>
          <Card testID="couple-join-done">
            <Text style={s.body}>참여했어요. 아래 확인 코드를 상대(A)에게 이미 쓰는 채널로 직접 알려 주세요. 상대가 입력해야 연결이 확정돼요.</Text>
            <CodeBox testID="couple-confirmation-code">{joined.confirmation_code}</CodeBox>
            <Text style={[p.strong, p.center]} testID="couple-confirmation-warning">상대(A)에게 이 확인 코드를 알려 주세요 — 다시 볼 수 없어요</Text>
          </Card>
          <Button title="확인 코드를 전했어요" kind="ghost" testID="couple-join-back" onPress={onBack} />
        </>
      )}
    </Page>
  );
}
