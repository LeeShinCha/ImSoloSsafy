import { useEffect, useState } from 'react';
import { ScrollView, Text } from 'react-native';

import { ApiError } from '../../api/client';
import { consentApi, PublicMine, publicApi, summaryErrorMessages } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, Card, ErrorText, Field, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { errMsg } from '../../community/ui/useLoad';
import { ConsentCard, useConsents } from './Consent';

const STATUS_TEXT: Record<string, string> = {
  DRAFT: '초안이에요. 확인하고 제출하면 운영팀이 검토해요.',
  PENDING: '운영팀이 검토하고 있어요. 승인되면 알려 드려요.',
  PUBLISHED: '공개됐어요. 다른 교육생이 투표할 수 있어요.',
  REJECTED: '이번에는 공개하지 못했어요. 요약을 고쳐서 다시 신청할 수 있어요.',
  WITHDRAWN: '공개를 철회했어요.',
};

export function CasePublish({ params }: { params: { caseId: number } }) {
  const nav = useNav();
  const caseId = params.caseId;
  const [agree, setAgree] = useState(false);
  const [pc, setPc] = useState<PublicMine | null>(null);
  const [text, setText] = useState('');
  const [problems, setProblems] = useState<string[]>([]);
  const [loaded, setLoaded] = useState(false);
  const { busy, run } = useLock();
  const consents = useConsents();
  const st = consents.state('CASE_PUBLIC');
  const agreed = !!st?.agreed;

  // 안전 전환된 사연: 요약·초안을 모두 지우고 안전 화면으로 간다
  const toSafety = () => {
    setPc(null);
    setText('');
    setProblems([]);
    nav.replace('CaseSafety', { caseId });
  };

  // 이미 만든 초안·신청이 있으면 이어서 고친다
  useEffect(() => {
    let alive = true;
    publicApi.mine(caseId)
      .then(mine => { if (alive) { setPc(mine); setText(mine.summary); } })
      .catch(e => {
        if (!alive || (e instanceof ApiError && e.status === 404)) return;
        if (e instanceof ApiError && e.code === 'CASE_SAFETY_LOCKED') toSafety();
        else setProblems([errMsg(e)]);
      })
      .finally(() => alive && setLoaded(true));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [caseId]);

  const reloadMine = () => publicApi.mine(caseId).then(x => { setPc(x); setText(x.summary); }).catch(() => {});

  const fail = (e: unknown) => {
    if (e instanceof ApiError) {
      if (e.code === 'CASE_SAFETY_LOCKED') {
        toSafety();
        return;
      }
      if ((e.body as unknown as { public_case_id?: number }).public_case_id && !pc) {
        reloadMine(); // 초안은 서버에 남아 있다: 불러와서 이어서 고친다
      }
      if (e.code === 'CASE_ALREADY_PUBLISHED') {
        reloadMine();
        return;
      }
      if (e.code === 'CONSENT_REQUIRED' || e.code === 'CONSENT_VERSION_INVALID') {
        setProblems(['공개 동의를 확인해 주세요. 고지문이 바뀌었다면 다시 읽고 동의해야 해요.']);
        consents.reload();
        return;
      }
      if (e.status === 422) {
        setProblems(summaryErrorMessages(e));
        return;
      }
    }
    setProblems([errMsg(e)]);
  };

  const guarded = (fn: () => Promise<void>) => run(async () => {
    try {
      await fn();
    } catch (e) {
      fail(e);
    }
  });

  const take = (x: PublicMine) => {
    setPc(x);
    setText(x.summary);
    setProblems([]);
  };

  const start = () => guarded(async () => {
    // 동의 기록은 현재 고지문에 직접 체크한 경우에만 (철회 뒤에는 다시 체크해야 한다)
    if (!st || (!agreed && !agree)) return;
    if (!agreed) {
      await consentApi.grant('CASE_PUBLIC', st.current_version);
      await consents.reload();
    }
    take(await publicApi.publish(caseId));
  });
  const save = () => guarded(async () => take(await publicApi.edit(pc!.id, text)));
  const submit = () => guarded(async () => {
    if (!st || (!agreed && !agree)) return; // 철회 뒤에는 고지문에 다시 체크해야 제출할 수 있다
    if (!agreed) {
      await consentApi.grant('CASE_PUBLIC', st.current_version);
      await consents.reload();
    }
    take(await publicApi.submit(pc!.id, pc!.content_version));
  });
  const withdrawOne = () => guarded(async () => {
    const x = await publicApi.withdraw(pc!.id);
    if (typeof x.summary === 'string' && typeof x.content_version === 'number') {
      take({ ...x, summary: x.summary, content_version: x.content_version, case_id: x.case_id ?? pc!.case_id });
    } else {
      // 안전 확인이 안 된 사연: 서버가 요약을 주지 않는다. 철회됐다는 상태만 반영하고 요약은 비운다
      setPc({ ...pc!, status: 'WITHDRAWN', summary: '' });
      setText('');
      setProblems([]);
    }
  });
  const withdrawConsent = () => guarded(async () => {
    await consentApi.withdraw('CASE_PUBLIC');
    setAgree(false);
    await consents.reload();
    await reloadMine();
  });

  const consentBox = st ? (
    <ConsentCard st={st} checked={agree} onToggle={() => setAgree(v => !v)} testPrefix="consent-public" />
  ) : null;

  if (!pc) {
    return (
      <ScrollView contentContainerStyle={s.pad}>
        <Text style={s.h1}>사연 공개 신청</Text>
        <Text style={s.body}>
          AI가 사연을 날짜·장소·반·캠퍼스·이름을 뺀 짧은 글로 요약해요. 요약을 확인하고 고친 뒤 제출하면 운영팀이 검토하고, 승인되면 다른
          교육생이 “누가 더 책임이 있다고 보나요?”에 투표해요. 이름은 표시되지 않지만 사건 내용으로 알아볼 수 있어요. 제출 전에 요약을 다시 확인해 주세요.
        </Text>
        {consentBox}
        {problems.map((p, i) => <ErrorText key={i} message={p} />)}
        <ErrorText message={consents.error} />
        <Button title={busy ? '만드는 중…' : '공개용 요약 만들기'} disabled={!(agree || agreed) || busy || !loaded || !st}
          testID="publish-start" onPress={start} />
      </ScrollView>
    );
  }

  const editable = pc.status === 'DRAFT' || pc.status === 'PENDING';
  const changed = text !== pc.summary;
  const again = pc.status === 'REJECTED' || pc.status === 'WITHDRAWN';
  return (
    <ScrollView contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <Text style={s.h1}>공개 요약</Text>
      <Text style={s.body} testID="publish-status">{STATUS_TEXT[pc.status] ?? pc.status}</Text>
      <Text style={s.sub}>이름은 표시되지 않지만 사건 내용으로 알아볼 수 있어요. 제출 전에 요약을 다시 확인해 주세요.</Text>
      {editable ? (
        <>
          <Field label="요약 (고칠 수 있어요)" value={text} onChangeText={setText} multiline maxLength={2000} testID="summary-input"
            accessibilityLabel="공개 요약" hint={`${text.length}/2000자 · 날짜·장소·반·캠퍼스·이름은 일반적인 표현으로`} />
          {pc.pii_masked?.length ? <Text style={s.sub}>AI가 알아볼 수 있는 정보를 가렸어요. 어색하면 고쳐 주세요.</Text> : null}
        </>
      ) : (
        <Text style={s.body} testID="summary-text">{pc.summary}</Text>
      )}
      {problems.length ? (
        <Card testID="problems">
          <Text style={s.h2}>이렇게 고쳐 주세요</Text>
          {problems.map((p, i) => <Text key={i} style={s.body}>· {p}</Text>)}
        </Card>
      ) : null}
      {editable ? <Button title="요약 저장" kind="ghost" disabled={busy || !text.trim() || !changed} testID="summary-save" onPress={save} /> : null}
      {pc.status === 'DRAFT' && !agreed ? consentBox : null}
      {pc.status === 'DRAFT' ? (
        <Button title="이 요약으로 공개 신청" disabled={busy || changed || pc.content_version === 0 || !(agree || agreed)} testID="summary-submit" onPress={submit} />
      ) : null}
      {pc.status === 'DRAFT' && changed ? <Text style={s.sub}>고친 내용을 먼저 저장해 주세요.</Text> : null}
      {again ? (
        <>
          {!agreed ? consentBox : null}
          <Button title="요약 다시 만들기" testID="publish-again" disabled={busy || !(agree || agreed)} onPress={start} />
        </>
      ) : null}
      {pc.status !== 'WITHDRAWN' ? <Button title="이 사연만 내리기" kind="danger" disabled={busy} testID="publish-withdraw" onPress={withdrawOne} /> : null}
      {agreed ? (
        <Button title="공개 동의 철회 (공개된 내 사연이 모두 내려가요)" kind="danger" disabled={busy} testID="consent-public-withdraw" onPress={withdrawConsent} />
      ) : null}
      <ErrorText message={consents.error} />
      <Button title="사연으로 돌아가기" kind="ghost" testID="publish-back" onPress={() => nav.pop()} />
    </ScrollView>
  );
}
