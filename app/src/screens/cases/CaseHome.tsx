import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { casesApi } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, Card, Empty, ErrorText, Loading, s } from '../../community/ui/kit';
import { errMsg, useLoad } from '../../community/ui/useLoad';
import { getFeatureName } from './branding';
import { NoticeText, useConsents } from './Consent';
import { CoupleHome } from './CoupleHome';
import { useCoupleEntry } from './coupleShared';
import { useDualEnabled } from './dualShared';
import { listStatusLabel, participatingLabel, routeFor } from './labels';

/** 동의 관리: 두 동의의 상태·고지문·철회. 동의 자체는 사연을 쓰거나 공개 신청할 때 고지문을 읽고 직접 한다. */
function ConsentManager() {
  const { list, error, withdraw } = useConsents();
  const [open, setOpen] = useState<string | null>(null);
  return (
    <View testID="consent-manager" style={{ gap: 8 }}>
      <Text style={s.h2}>동의 관리</Text>
      <ErrorText message={error} />
      {list?.map(c => (
        <Card key={c.kind} testID={`cm-${c.kind}`}>
          <Text style={s.body}>{c.notice.title}</Text>
          <Text style={s.sub} testID={`cm-state-${c.kind}`}>
            {c.agreed ? `동의함 · ${c.agreed_at?.slice(0, 10)}` : c.agreed_version ? '고지문이 바뀌어 다시 동의가 필요해요' : '동의하지 않았어요'}
          </Text>
          <Button title={open === c.kind ? '고지문 닫기' : '고지문 보기'} kind="ghost" testID={`cm-notice-${c.kind}`}
            onPress={() => setOpen(open === c.kind ? null : c.kind)} />
          {open === c.kind ? <NoticeText st={c} /> : null}
          {c.agreed || c.agreed_version ? (
            <Button title={c.kind === 'CASE_PUBLIC' ? '공개 동의 철회 (공개된 내 사연이 모두 내려가요)' : '동의 철회'} kind="danger"
              testID={`cm-withdraw-${c.kind}`} onPress={() => withdraw(c.kind)} />
          ) : null}
        </Card>
      ))}
    </View>
  );
}

export function CaseHome() {
  const nav = useNav();
  const { data, error, loading, reload } = useLoad(() => casesApi.list(), []);
  const part = useLoad(() => casesApi.participating(), []);
  const ended = useLoad(() => casesApi.participatingEnded(), []);
  const [dismissError, setDismissError] = useState<string | null>(null);
  const [manage, setManage] = useState(false);
  const dualEnabled = useDualEnabled();
  const coupleEntry = useCoupleEntry();
  const [couple, setCouple] = useState(false);
  const featureName = getFeatureName();  // useDualEnabled 가 config 를 읽어 오면 다시 그려질 때 반영된다
  if (couple && coupleEntry) return <CoupleHome canStart={coupleEntry === 'open'} onClose={() => setCouple(false)} />;
  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.h1}>내 사연</Text>
      <Text style={s.sub}>AI가 네 가지 관점으로 관계를 살펴 줘요. 실명 대신 A/B로 써 주세요.</Text>
      <Button title="새 사연 쓰기" testID="case-new" onPress={() => nav.push('CaseWrite')} />
      {dualEnabled ? <Button title={`${featureName} 초대 코드 입력`} kind="ghost" testID="case-join" onPress={() => nav.push('CaseJoin')} /> : null}
      {coupleEntry ? <Button title={`${featureName} 커플 연결${coupleEntry === 'manage' ? ' 관리' : ''}`} kind="ghost" testID="couple-entry" onPress={() => setCouple(true)} /> : null}
      <ErrorText message={error} />
      {loading && !data ? <Loading /> : null}
      {data && data.length === 0 ? <Empty text="아직 쓴 사연이 없어요." /> : null}
      {data?.map(c => (
        <Card key={c.id} testID={`case-${c.id}`} onPress={() => nav.push(routeFor(c.status, c.mode), { caseId: c.id })}>
          <Text style={s.h2}>{c.title ?? '안전 안내가 필요한 사연'}</Text>
          <View style={s.row}>
            <Text style={s.sub}>{listStatusLabel(c)}</Text>
            <Text style={s.sub}>· {c.created_at.slice(0, 10)}</Text>
          </View>
        </Card>
      ))}
      {part.data && part.data.length > 0 ? (
        <View style={{ gap: 8 }} testID="participating">
          <Text style={s.h2}>참여 중인 비교</Text>
          {part.data.map(p => (
            <Card key={p.case_id} testID={`part-${p.case_id}`} onPress={() => nav.push('CaseDualStatus', { caseId: p.case_id })}>
              <Text style={s.h2}>{participatingLabel(p.state)}</Text>
              <Text style={s.sub}>{p.created_at.slice(0, 10)}</Text>
            </Card>
          ))}
        </View>
      ) : null}
      {ended.data && ended.data.length > 0 ? (
        <View style={{ gap: 8 }} testID="participating-ended">
          <Text style={s.h2}>끝난 참여</Text>
          <ErrorText message={dismissError} />
          {ended.data.map(e => (
            <Card key={e.id} testID={`ended-${e.id}`}>
              <Text style={s.body}>사연이 지워져 더는 비교할 수 없어요.</Text>
              <Text style={s.sub}>{e.ended_at.slice(0, 10)} 종료 · 30일 뒤 자동으로 사라져요</Text>
              <Button title="치우기" kind="ghost" testID={`ended-dismiss-${e.id}`} onPress={async () => {
                try {
                  setDismissError(null);
                  await casesApi.dismissEnded(e.id);
                } catch (err) {
                  setDismissError(errMsg(err));
                }
                ended.reload();
              }} />
            </Card>
          ))}
        </View>
      ) : null}
      <Button title="새로고침" kind="ghost" testID="case-reload" onPress={() => { reload(); part.reload(); ended.reload(); }} />
      <Button title={manage ? '동의 관리 닫기' : '동의 관리'} kind="ghost" testID="consent-manage" onPress={() => setManage(v => !v)} />
      {manage ? <ConsentManager /> : null}
    </ScrollView>
  );
}
