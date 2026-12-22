import { useState } from 'react';
import { ScrollView, Text } from 'react-native';

import { coupleApi, CoupleInvite as Invite } from '../../api/cases';
import { Button, Card, ErrorText, Loading, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { fmtTime, ShareCodeButton } from './dualShared';
import { CoupleConsent, coupleMsg, isDisabled, isNoticeError, useCoupleNotice, useGen } from './coupleShared';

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
      if (gen.ok(n)) { setIssued(r); setError(null); onChanged(); }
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
    <ScrollView contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <Text style={s.h1}>{name} · 커플 초대하기</Text>
      <Card testID="couple-invite-guide">
        <Text style={s.body}>
          초대 코드는 이미 그 사람과 쓰고 있는 채널(직접 만나서, 메신저 등)로 직접 전해 주세요. 상대가 코드를 입력하면 상대가 알려 주는 확인 번호를 내가 입력해야 연결이 확정돼요.
        </Text>
        <Text style={s.sub}>코드는 만들 때 한 번만 보여요. 연결만으로는 내 사연이나 분석 결과가 상대에게 보이지 않아요.</Text>
      </Card>
      {!notice && !noticeError ? <Loading /> : null}
      <ErrorText message={noticeError} />
      {!issued ? <CoupleConsent notice={notice} checked={checked} onToggle={() => setChecked(!checked)} /> : null}
      <ErrorText message={error} />
      {issued ? (
        <Card testID="couple-invite-issued">
          <Text selectable style={[s.h1, { letterSpacing: 2 }]} testID="couple-invite-code">{issued.code}</Text>
          <Text style={s.sub} testID="couple-invite-expiry">{fmtTime(issued.expires_at)}까지 쓸 수 있어요. 한 번 쓰면 끝나요.</Text>
          <ShareCodeButton code={issued.code} />
        </Card>
      ) : (
        <Button title={busy ? '만드는 중…' : '초대 코드 만들기'} testID="couple-invite-issue" disabled={busy || !notice || !checked} onPress={issue} />
      )}
      {issued ? <Button title="코드 취소하기" kind="danger" testID="couple-invite-cancel" disabled={busy} onPress={cancel} /> : null}
      <Button title="돌아가기" kind="ghost" testID="couple-invite-back" onPress={onBack} />
    </ScrollView>
  );
}
