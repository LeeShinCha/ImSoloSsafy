import { useCallback, useEffect, useState } from 'react';
import { Text, View } from 'react-native';

import { casesApi, CaseSummary, coupleApi, CoupleShare } from '../../api/cases';
import { s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { confirmAlert, coupleMsg, isGone, isStaleShare, useGen } from './coupleShared';
import { Button, Card, Empty, ErrorText, Loading, p, Pill, Section, TextLink } from './parts';
import { fmtDate } from './plusShared';

/** 공유 요약은 서버가 준 그대로 보여 준다 (범주 이름과 고정 한계 문구만. 책임 비율·점수·근거·사연 본문은 오지 않는다). */
export function ShareSummary({ share }: { share: CoupleShare }) {
  return (
    <View style={p.gap10}>
      <View style={s.wrap}>{share.summary.areas.map(a => <Pill key={a.code} label={a.name} testID={`share-area-${share.share_id}-${a.code}`} />)}</View>
      <Text style={p.small} testID={`share-limits-${share.share_id}`}>{share.summary.limits}</Text>
    </View>
  );
}

/** 항목별 공유: 내가 고른 판정 요약만, 미리보기를 확인하고 승인해야 상대에게 보인다. 승인한 뒤에도 언제든 거둘 수 있다. */
export function CoupleShares({ linkId, canAdd, onGone }: { linkId: number; canAdd: boolean; onGone: () => void }) {
  const [shares, setShares] = useState<CoupleShare[] | null>(null);
  const [cases, setCases] = useState<CaseSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const gen = useGen();

  const fail = useCallback((e: unknown) => {
    setError(coupleMsg(e));
    if (isGone(e)) { gen.bump(); setShares(null); setCases(null); onGone(); }
  }, [gen, onGone]);

  const load = useCallback(async () => {
    const n = gen.start();
    try {
      const [sh, cs] = await Promise.all([coupleApi.shares(linkId), casesApi.list().catch(() => [] as CaseSummary[])]);
      if (gen.ok(n)) { setShares(sh); setCases(cs); }
    } catch (e) {
      if (gen.ok(n)) fail(e);
    }
  }, [gen, linkId, fail]);
  useEffect(() => { load(); }, [load]);

  const preview = (caseId: number) => run(async () => {
    const n = gen.start();
    try {
      const sh = await coupleApi.createShare(linkId, caseId);
      if (!gen.ok(n)) return;
      setShares(prev => [sh, ...(prev ?? []).filter(x => x.share_id !== sh.share_id)]);
      setError(null);
    } catch (e) {
      if (!gen.ok(n)) return;
      fail(e);
      if (!isGone(e)) load();
    }
  });
  const approve = (sh: CoupleShare) => run(async () => {
    if (!sh.approval_version) return;
    const n = gen.start();
    try {
      const r = await coupleApi.approveShare(linkId, sh.share_id, sh.approval_version);
      if (!gen.ok(n)) return;
      setShares(prev => (prev ?? []).map(x => (x.share_id === r.share_id ? r : x)));
      setError(null);
    } catch (e) {
      if (!gen.ok(n)) return;
      fail(e);
      if (isStaleShare(e)) await load(); // 내용이 바뀌었다: 새 미리보기를 다시 받아 확인하게 한다
    }
  });
  const revoke = (sh: CoupleShare) => confirmAlert(
    sh.state === 'APPROVED' ? '공유 거두기' : '미리보기 취소',
    sh.state === 'APPROVED' ? '상대에게 보이던 이 항목이 더는 보이지 않아요. 이미 상대가 본 화면이나 캡처는 되돌릴 수 없어요.' : '승인 전 미리보기를 지워요.',
    '확인',
    () => { run(async () => {
      const n = gen.start();
      try {
        await coupleApi.revokeShare(linkId, sh.share_id);
        if (!gen.ok(n)) return;
        setShares(prev => (prev ?? []).filter(x => x.share_id !== sh.share_id));
        setError(null);
      } catch (e) {
        if (gen.ok(n)) fail(e);
      }
    }); },
  );

  const mine = (shares ?? []).filter(x => x.mine);
  const theirs = (shares ?? []).filter(x => !x.mine);
  const taken = new Set(mine.map(x => x.case_id));
  const eligible = (cases ?? []).filter(c => c.status === 'COMPLETED' && c.mode !== 'DUAL' && !taken.has(c.id));

  return (
    <View style={p.sections} testID="couple-shares">
      <Section title="공유하기">
        <Text style={p.small}>내가 승인한 항목만 상대에게 보여요. 판정 요약에는 살펴본 주제 이름과 안내 문구만 담기고, 사연 내용은 담기지 않아요.</Text>
        {!shares && !error ? <Loading /> : null}
        <ErrorText message={error} onRetry={shares ? undefined : load} />
        {mine.map(sh => (
          <Card key={sh.share_id} testID={`share-mine-${sh.share_id}`}>
            <Text style={p.strong}>{sh.state === 'APPROVED' ? '내가 공유 중' : canAdd ? '미리보기 — 승인하면 상대에게 보여요' : '미리보기 — 상대에게 보이지 않아요'}</Text>
            <ShareSummary share={sh} />
            {canAdd && sh.state === 'PENDING' ? <Button title="이 내용으로 승인하기" testID={`share-approve-${sh.share_id}`} disabled={busy} onPress={() => approve(sh)} /> : null}
            <TextLink label={sh.state === 'APPROVED' ? '공유 거두기' : '미리보기 취소'} tone="danger" testID={`share-revoke-${sh.share_id}`} disabled={busy} onPress={() => revoke(sh)} />
          </Card>
        ))}
        {theirs.map(sh => (
          <Card key={sh.share_id} testID={`share-theirs-${sh.share_id}`}>
            <Text style={p.strong}>상대가 공유한 판정 요약</Text>
            <ShareSummary share={sh} />
          </Card>
        ))}
        {shares && mine.length + theirs.length === 0 ? <Empty title="아직 공유한 항목이 없어요." /> : null}
      </Section>
      {canAdd ? (
        <Section title="공유할 사연 고르기">
          {cases && eligible.length === 0 ? <Empty title="공유할 수 있는 분석 끝난 사연이 없어요." /> : null}
          {eligible.map(c => (
            <Card key={c.id} testID={`share-case-${c.id}`}>
              <Text style={p.tileTitle}>{c.title ?? '제목 없는 사연'}</Text>
              <Text style={p.small}>{fmtDate(c.created_at)}</Text>
              <Button title="공유 미리보기" kind="ghost" testID={`share-preview-${c.id}`} disabled={busy} onPress={() => preview(c.id)} />
            </Card>
          ))}
        </Section>
      ) : null}
    </View>
  );
}
