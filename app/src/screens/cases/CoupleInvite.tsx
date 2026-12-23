import { useState } from 'react';
import { Text } from 'react-native';

import { coupleApi, CoupleInvite as Invite } from '../../api/cases';
import { s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { fmtTime, ShareCodeButton } from './dualShared';
import { CoupleConsent, coupleMsg, isDisabled, isNoticeError, useCoupleNotice, useGen } from './coupleShared';
import { BackBar, Button, Card, CodeBox, ErrorText, Foot, Loading, Note, p, Page, TextLink } from './parts';

/**
 * 커플 초대: 고지문을 읽고 동의해야 코드를 만든다. 코드는 만들 때 한 번만 보이고 이 화면 상태로만 들고 있다.
 * 상대가 코드를 입력하면 상대가 알려 주는 확인 번호로 내가 연결을 확정한다 (연결 상세에서).
 */
export function CoupleInvite({ onBack, onChanged, onDisabled }: { onBack: () => void; onChanged: () => void; onDisabled: () => void }) {
  const name = getFeatureName();
  const { notice, checked, setChecked, error: noticeError, refresh } = useCoupleNotice();
  const [issued, setIssued] = useState<Invite | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const gen = useGen();

  const issue = () => run(async () => {
    if (!notice || !checked) return;
    const n = gen.start();
    try {
      const r = await coupleApi.issue(notice.version);
      if (gen.ok(n)) { setIssued(r); setChecked(false); setError(null); onChanged(); } // 쓴 체크는 지운다: 코드를 취소하고 새로 만들 때 다시 동의한다
    } catch (e) {
      if (!gen.ok(n)) return;
      setError(coupleMsg(e));
      if (isNoticeError(e)) refresh();
      else if (isDisabled(e)) onDisabled();
    }
  });
  const cancel = () => run(async () => {
    if (!issued) return;
    const n = gen.start();
    try {
      await coupleApi.cancelInvite(issued.invite_id);
      if (gen.ok(n)) { setIssued(null); setError(null); onChanged(); }
    } catch (e) {
      if (gen.ok(n)) setError(coupleMsg(e));
    }
  });

  return (
    <Page head={<BackBar title={`${name} · 커플 초대하기`} testID="couple-invite-back" onBack={onBack} />}>
      {issued ? (
        <Card testID="couple-invite-issued">
          <CodeBox testID="couple-invite-code">{issued.code}</CodeBox>
          <Text style={[p.small, p.center]} testID="couple-invite-expiry">{fmtTime(issued.expires_at)}까지 쓸 수 있어요. 한 번 쓰면 끝나요.</Text>
          <ShareCodeButton code={issued.code} />
        </Card>
      ) : null}
      <Note testID="couple-invite-guide">
        <Text style={s.body}>
          초대 코드는 이미 그 사람과 쓰고 있는 채널(직접 만나서, 메신저 등)로 직접 전해 주세요. 상대가 코드를 입력하면 상대가 알려 주는 확인 번호를 내가 입력해야 연결이 확정돼요.
        </Text>
        <Text style={p.small}>코드는 만들 때 한 번만 보여요. 연결만으로는 내 사연이나 분석 결과가 상대에게 보이지 않아요.</Text>
      </Note>
      {!notice && !noticeError ? <Loading /> : null}
      <ErrorText message={noticeError} onRetry={notice ? undefined : refresh} />
      {!issued ? <CoupleConsent notice={notice} checked={checked} onToggle={() => setChecked(!checked)} /> : null}
      <ErrorText message={error} />
      {issued ? null : (
        <Button title={busy ? '만드는 중…' : '초대 코드 만들기'} testID="couple-invite-issue" disabled={busy || !notice || !checked} onPress={issue} />
      )}
      <Foot danger={issued ? <TextLink label="코드 취소하기" tone="danger" testID="couple-invite-cancel" disabled={busy} onPress={cancel} /> : null} />
    </Page>
  );
}
