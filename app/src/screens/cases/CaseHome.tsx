import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { casesApi } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, Card, color, ErrorText, Loading, s } from '../../community/ui/kit';
import { errMsg, useLoad } from '../../community/ui/useLoad';
import { getFeatureName } from './branding';
import { CasePlus } from './CasePlus';
import { ConsentStatus, useConsents } from './Consent';
import { CoupleHome } from './CoupleHome';
import { confirmAlert, useCoupleEntry } from './coupleShared';
import { park, parkedDraft } from './draft';
import { useSwitches } from './dualShared';
import { listStatusLabel, listStatusTone, participatingLabel, routeFor } from './labels';
import { Lead, Note, p, Page, Pill, PressCard, Section, TextLink, Tile, wash } from './parts';
import { usePlus } from './plusShared';

/** 동의 관리: 두 동의의 상태·고지문·철회. 동의 자체는 사연을 쓰거나 공개 신청할 때 고지문을 읽고 직접 한다. */
function ConsentManager() {
  const { list, error, withdraw } = useConsents();
  return (
    <View testID="consent-manager" style={p.gap8}>
      <ErrorText message={error} />
      {list?.map(c => (
        <Card key={c.kind} testID={`cm-${c.kind}`}>
          <ConsentStatus st={c} id={part => `cm-${part}-${c.kind}`} onWithdraw={c.agreed || c.agreed_version ? () => withdraw(c.kind) : undefined} />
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
  const switches = useSwitches();
  const dualEnabled = switches.dual;
  const plus = usePlus(switches.plus);
  const [plusOpen, setPlusOpen] = useState(false);
  const [kept, setKept] = useState(parkedDraft); // 글을 쓰다가 플러스 화면에서 '뒤로' 를 눌러 나왔으면 그 글
  useEffect(() => () => park(null), []);
  const coupleEntry = useCoupleEntry();
  const [couple, setCouple] = useState(false);
  const featureName = getFeatureName();  // useSwitches 가 config 를 읽어 오면 다시 그려질 때 반영된다
  const write = () => { park(kept); nav.push('CaseWrite'); };
  if (plusOpen && plus.on) return <CasePlus plus={plus} drafting={!!kept} onClose={() => setPlusOpen(false)} onWrite={write} />;
  if (couple && coupleEntry) return <CoupleHome canStart={coupleEntry === 'open'} onClose={() => setCouple(false)} />;
  return (
    <Page>
      <View style={h.hero}>
        <Lead title="누구 말이 맞는지, 넷이 함께 살펴봐요" text="사연을 적으면 현실·마음·책임·행동 네 관점으로 정리해 드려요." />
        <Button title={kept ? '쓰던 사연 이어 쓰기' : '새 사연 쓰기'} testID="case-new" onPress={write} />
        {kept ? <TextLink label="쓰던 글 지우기" tone="plain" testID="draft-drop" onPress={() => confirmAlert('쓰던 글을 지울까요?', '지우면 되돌릴 수 없어요.', '지우기', () => setKept(null))} /> : null}
        <Text style={[p.small, p.center]}>이름은 A/B로 써 주세요 · 하루 2건까지</Text>
      </View>
      {dualEnabled || coupleEntry || plus.on ? (
        <View style={p.grid}>
          {dualEnabled ? (
            <View style={p.half}>
              <Tile mark="둘" title={`${featureName} 초대 코드 입력`} text="상대가 보낸 코드로 내 입장을 써요" testID="case-join" tall={plus.on} onPress={() => nav.push('CaseJoin')} />
            </View>
          ) : null}
          {coupleEntry ? (
            <View style={p.half}>
              <Tile mark="연" title={`${featureName} 커플 연결${coupleEntry === 'manage' ? ' 관리' : ''}`} text="고른 것만 서로 보여 줘요" testID="couple-entry" tall={plus.on} onPress={() => setCouple(true)} />
            </View>
          ) : null}
          {plus.on ? (
            <View style={p.half}>
              <Tile mark="플" title={plus.data?.plan.name ?? `${featureName} 플러스`} testID="plus-entry" tall onPress={() => { plus.reload(); setPlusOpen(true); }}
                text={plus.active ? `이용 중 · ${plus.data!.plan.max_people}명까지 쓸 수 있어요` : '셋 이상 얽힌 사연도 볼 수 있어요'} />
            </View>
          ) : null}
        </View>
      ) : null}
      <Section title="내 사연" right={<TextLink label="새로고침" testID="case-reload" onPress={() => { reload(); part.reload(); ended.reload(); if (plus.on) plus.reload(); }} />}>
        <ErrorText message={error} />
        {loading && !data ? <Loading /> : null}
        {data && data.length === 0 ? (
          <Note>
            <Text style={[s.body, p.center]}>아직 쓴 사연이 없어요.</Text>
            <Text style={[p.small, p.center]}>첫 사연을 쓰면 여기에서 진행 상황과 결과를 볼 수 있어요.</Text>
          </Note>
        ) : null}
        {data?.map(c => (
          <PressCard key={c.id} testID={`case-${c.id}`} onPress={() => nav.push(routeFor(c.status, c.mode), { caseId: c.id })}>
            <Text style={p.strong} numberOfLines={2}>{c.title ?? '안전 안내가 필요한 사연'}</Text>
            <View style={s.wrap}>
              <Pill label={listStatusLabel(c)} tone={listStatusTone(c)} />
              <Text style={p.small}>{c.created_at.slice(0, 10)}</Text>
            </View>
          </PressCard>
        ))}
      </Section>
      {part.data && part.data.length > 0 ? (
        <Section title="참여 중인 비교" testID="participating">
          {part.data.map(x => (
            <PressCard key={x.case_id} testID={`part-${x.case_id}`} onPress={() => nav.push('CaseDualStatus', { caseId: x.case_id })}>
              <Text style={p.strong}>{participatingLabel(x.state)}</Text>
              <Text style={p.small}>{x.created_at.slice(0, 10)}</Text>
            </PressCard>
          ))}
        </Section>
      ) : null}
      {ended.data && ended.data.length > 0 ? (
        <Section title="끝난 참여" testID="participating-ended">
          <ErrorText message={dismissError} />
          {ended.data.map(e => (
            <Card key={e.id} testID={`ended-${e.id}`}>
              <Text style={s.body}>사연이 지워져 더는 비교할 수 없어요.</Text>
              <View style={h.endedRow}>
                <Text style={[p.small, h.endedText]}>{e.ended_at.slice(0, 10)} 종료 · 30일 뒤 자동으로 사라져요</Text>
                <TextLink label="치우기" testID={`ended-dismiss-${e.id}`} onPress={async () => {
                  try {
                    setDismissError(null);
                    await casesApi.dismissEnded(e.id);
                  } catch (err) {
                    setDismissError(errMsg(err));
                  }
                  ended.reload();
                }} />
              </View>
            </Card>
          ))}
        </Section>
      ) : null}
      <View>
        <TextLink label={manage ? '동의 관리 닫기' : '동의 관리'} tone="plain" expanded={manage} testID="consent-manage" onPress={() => setManage(v => !v)} />
        {manage ? <ConsentManager /> : null}
      </View>
    </Page>
  );
}

const h = StyleSheet.create({
  hero: { gap: 14, padding: 18, borderRadius: 16, borderWidth: 1, borderColor: color.line, backgroundColor: wash },
  endedRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between' },
  endedText: { flexShrink: 1 },
});
