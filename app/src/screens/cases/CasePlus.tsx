// 플러스 가입 화면 (사연 홈·글쓰기 안에서 상태로 바꿔 끼운다): 소개 → 결제 정보 → 승인 → 완료, 이용 중이면 이용 상태와 결제 취소.
// 결제는 발표용이다: 서버가 승인번호를 만들고 끝나며 실제로 돈이 오가지 않는다. 카드번호·전화번호 칸은 두지 않고, 결제사·카드사 이름도 쓰지 않는다.
import { ReactNode, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, BackHandler, Platform, StyleSheet, Text, View } from 'react-native';

import { PayMethod, plusApi, PlusMembership, PlusPlan, PlusState } from '../../api/cases';
import { color } from '../../community/ui/kit';
import { useNav } from '../../community/Stack';
import { useLock } from '../../community/ui/useLock';
import { BackBar, Button, Card, ErrorText, Foot, Lead, Loading, Note, OptionRow, p, Page, Pill, Section, Split, Steps, TextLink, wash } from './parts';
import { fmtDate, Plus, plusMsg, won } from './plusShared';

const METHODS: { code: PayMethod; label: string }[] = [
  { code: 'CARD', label: '신용·체크카드' },
  { code: 'EASY', label: '간편결제' },
  { code: 'PHONE', label: '휴대폰 결제' },
];
const methodLabel = (code: string) => METHODS.find(m => m.code === code)?.label ?? code;
const STEPS = ['결제 정보', '승인', '완료'];
/** 승인 중 화면이 깜박 지나가지 않게 하는 가장 짧은 시간. */
export const MIN_BUSY_MS = 1500;

type Stage = 'intro' | 'pay' | 'busy' | 'done';

/** 무료와 플러스 비교표. 숫자는 서버가 준 plan 값이다. */
function Compare({ plan }: { plan: PlusPlan }) {
  const rows = [
    ['사연 속 인물', `${plan.free_people}명까지`, `${plan.max_people}명까지`],
    ['책임 비율', '나와 연인', '나온 사람 모두'],
    ['제3자의 말과 행동', '따로 보지 않아요', '갈등에 준 영향까지'],
  ];
  return (
    <View role="table" aria-label="무료와 플러스 비교" testID="plus-compare" style={x.table}>
      <View role="row" style={x.tr}>
        <View role="columnheader" style={[x.td, x.name]}><Text style={x.th}>비교</Text></View>
        <View role="columnheader" style={x.td}><Text style={x.th}>무료</Text></View>
        <View role="columnheader" style={[x.td, x.plusCol]}><Text style={[x.th, p.primaryText]}>플러스</Text></View>
      </View>
      {rows.map(([name, free, plus]) => (
        <View key={name} role="row" style={[x.tr, x.line]}>
          <View role="rowheader" style={[x.td, x.name]}><Text style={p.small}>{name}</Text></View>
          <View role="cell" style={x.td}><Text style={x.free}>{free}</Text></View>
          <View role="cell" style={[x.td, x.plusCol]}><Text style={x.plus}>{plus}</Text></View>
        </View>
      ))}
    </View>
  );
}

function Rows({ rows, testID, children }: { rows: [string, string, string?][]; testID?: string; children?: ReactNode }) {
  return (
    <Card testID={testID}>
      {children}
      {rows.map(([name, value, id], i) => (
        <View key={name} style={[x.row, i === rows.length - 1 && x.last]}>
          <Text style={p.small}>{name}</Text>
          <Text selectable testID={id} style={x.value}>{value}</Text>
        </View>
      ))}
    </Card>
  );
}

function Receipt({ plan, m }: { plan: PlusPlan; m: PlusMembership }) {
  return (
    <Rows testID="plus-receipt" rows={[
      ['상품', plan.name],
      ['승인번호', m.approval_no, 'plus-approval'],
      ['결제 수단', methodLabel(m.method)],
      ['결제 시각', fmtDate(m.paid_at, true)],
      ['다음 결제일', fmtDate(m.expires_at)],
      ['결제 금액', won(m.price), 'plus-paid'],
    ]}>
      <View style={x.receiptHead}>
        <Text accessibilityRole="header" style={p.strong}>영수증</Text>
        <Pill label="승인 완료" tone="main" />
      </View>
    </Rows>
  );
}

/** onWrite: '사연 쓰러 가기'. drafting: 글을 쓰다가 온 경우. expired: 보내려던 사연이 회원이 아니라서 거절돼 온 경우. */
export function CasePlus({ plus, drafting = false, expired = false, onClose, onWrite }: {
  plus: Plus; drafting?: boolean; expired?: boolean; onClose: () => void; onWrite: () => void;
}) {
  const [stage, setStage] = useState<Stage>('intro');
  const [method, setMethod] = useState<PayMethod>('CARD');
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refund, setRefund] = useState<string | null>(null);
  const { busy, run } = useLock();
  const { data, put, reload } = plus;
  const back = stage === 'pay' ? () => { setError(null); setStage('intro'); } : onClose;

  // 안드로이드의 뒤로 버튼은 한 단계씩 돌아간다 (글쓰기 화면까지 닫지 않게). 승인을 기다리는 동안에는 그대로 있는다.
  useEffect(() => {
    if (Platform.OS !== 'android') return undefined;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => { if (stage !== 'busy') back(); return true; });
    return () => sub.remove();
  });

  const pay = () => run(async () => {
    if (!agreed) return;
    setError(null);
    setStage('busy');
    const wait = new Promise<void>(done => { setTimeout(done, MIN_BUSY_MS); });
    let next: PlusState | null = null;
    let failed: string | null = null;
    try {
      next = await plusApi.checkout(method);
    } catch (e) {
      failed = plusMsg(e);
    }
    await wait;
    if (next?.active && next.membership) {
      put(next);
      setRefund(null);
      setStage('done');
    } else {
      setError(failed ?? '결제를 확인하지 못했어요.');
      setStage('pay');
    }
  });

  const cancel = (m: PlusMembership) => run(async () => {
    try {
      put(await plusApi.cancel());
      setError(null);
      setAgreed(false);
      setRefund(won(m.price));
      setStage('intro');
    } catch (e) {
      setError(plusMsg(e));
    }
  });
  const askCancel = (m: PlusMembership) => Alert.alert(
    '결제를 취소할까요?',
    `바로 해지되고 ${won(m.price)}은 환불 처리돼요. 셋 이상 나오는 사연은 다시 잠겨요. 이미 받은 결과는 계속 볼 수 있어요.`,
    [
      { text: '계속 이용하기', style: 'cancel' },
      { text: '결제 취소하기', style: 'destructive', onPress: () => { cancel(m); } },
    ],
  );

  // 사연 첫 화면에서 열면 머리줄이 없으므로 '‹ 뒤로' 를 위에 둔다. 글쓰기 안에서 열면 위의 뒤로는 글쓰기를 닫으므로, 쓰던 글로 가는 버튼을 아래에 둔다.
  const inWrite = useNav().depth > 1;
  const head = inWrite ? undefined : <BackBar title="플러스" testID={stage === 'pay' ? 'pay-back' : 'plus-close'} onBack={back} />;
  const leave = inWrite ? <Foot><TextLink label="쓰던 사연으로 돌아가기" tone="plain" testID="plus-close" onPress={onClose} /></Foot> : null;

  if (!data) {
    return (
      <Page head={head}>
        {inWrite ? <Lead title="플러스" focus /> : null}
        {plus.error ? <ErrorText message={plus.error} onRetry={reload} retryID="plus-reload" /> : <Loading />}
        {leave}
      </Page>
    );
  }
  const { plan, membership } = data;

  if (stage === 'busy') {
    return (
      <Page key="busy">
        <Steps labels={STEPS} current={2} />
        <View testID="plus-busy" style={x.busy}>
          <ActivityIndicator size="large" color={color.primary} />
          <Lead title="결제를 승인하고 있어요" focus />
          <Text style={[p.small, p.center]}>화면을 닫지 말고 잠시만 기다려 주세요.</Text>
        </View>
      </Page>
    );
  }

  if (stage === 'done' && membership) {
    return (
      <Page key="done" head={head}>
        <Steps labels={STEPS} current={3} />
        <Lead title="결제가 끝났어요" text={`이제 ${plan.max_people}명까지 나오는 사연을 쓸 수 있어요.${drafting ? ' 쓰던 글은 그대로 있어요.' : ''}`} focus />
        <Receipt plan={plan} m={membership} />
        <Button title="사연 쓰러 가기" testID="plus-write" onPress={onWrite} />
        <Text style={[p.small, p.center]}>결제 취소는 사연 첫 화면의 플러스에서 할 수 있어요.</Text>
      </Page>
    );
  }

  if (data.active && membership) {
    return (
      <Page key="member" head={head}>
        <Lead eyebrow={plan.name} title="플러스를 이용하고 있어요" focus
          text={`${plan.max_people}명까지 나오는 사연을 쓰고, 나온 사람 모두의 책임 비율을 볼 수 있어요.`} />
        <Receipt plan={plan} m={membership} />
        <ErrorText message={error} />
        <Button title="사연 쓰러 가기" testID="plus-write" disabled={busy} onPress={onWrite} />
        {leave}
        <Foot danger={<TextLink label={busy ? '취소하는 중…' : '결제 취소'} tone="danger" testID="plus-cancel" disabled={busy} onPress={() => askCancel(membership)} />} />
      </Page>
    );
  }

  if (stage === 'pay') {
    return (
      <Page key="pay" head={head}>
        <Steps labels={STEPS} current={1} />
        {error ? <View testID="plus-failed"><Lead title="결제하지 못했어요" text={`${error} 다시 눌러도 두 번 결제되지 않아요.`} focus /></View>
          : <Lead title="결제 정보를 확인해 주세요" focus />}
        <Section title="주문 내역">
          <Rows testID="plus-order" rows={[
            ['상품', plan.name],
            ['이용 기간', `${plan.period_days}일 · 매달 자동 결제`],
            ['오늘 결제할 금액', won(plan.price)],
          ]} />
        </Section>
        <Section title="결제 수단">
          <View accessibilityRole="radiogroup" style={p.gap10}>
            {METHODS.map(m => (
              <OptionRow key={m.code} role="radio" label={m.label} selected={method === m.code} testID={`pay-${m.code}`} onPress={() => setMethod(m.code)} />
            ))}
          </View>
          <Text style={p.small}>수단만 고르면 돼요. 카드번호나 전화번호는 묻지 않아요.</Text>
        </Section>
        <OptionRow role="checkbox" label={`매달 ${won(plan.price)}이 자동으로 결제되는 것에 동의해요`} selected={agreed} testID="pay-agree" onPress={() => setAgreed(v => !v)} />
        <View style={p.gap10}>
          {!agreed ? <Text style={[p.small, p.center]} testID="pay-hint">자동 결제에 동의하면 결제할 수 있어요.</Text> : null}
          <Button title={error ? '다시 결제하기' : `${won(plan.price)} 결제하기`} testID="pay-submit" disabled={!agreed || busy} onPress={pay} />
          {inWrite ? <TextLink label="이전으로" tone="plain" testID="pay-back" onPress={back} /> : null}
        </View>
      </Page>
    );
  }

  // 여기로 온 까닭이 있으면 그것부터 읽힌다
  const why = refund ? { id: 'plus-refunded', title: '결제를 취소했어요', text: `${refund}은 환불 처리됐어요. 셋 이상 나오는 사연은 다시 잠겼어요.` }
    : expired ? { id: 'plus-expired', title: '플러스 이용이 끝나서 보내지 못했어요', text: '쓰던 글은 그대로 있어요. 플러스를 다시 시작하면 이어서 보낼 수 있어요.' }
      : null;
  return (
    <Page key={refund ? 'refunded' : 'intro'} head={head}>
      {why ? <Note testID={why.id}><Lead title={why.title} text={why.text} focus /></Note> : null}
      <Lead eyebrow={plan.name} title="셋 이상 얽힌 갈등도 함께 살펴봐요" focus={!why}
        text="친구나 가족의 말과 행동까지 넣어서, 나온 사람 모두의 몫을 나눠 보여 드려요." />
      <Compare plan={plan} />
      <View style={p.hero}>
        <Split action={<Button title="플러스 시작하기" testID="plus-start" onPress={() => { setRefund(null); setStage('pay'); }} />}>
          <Text style={x.price} testID="plus-price">월 {won(plan.price)}</Text>
          <Text style={p.small}>매달 자동으로 결제되고, 언제든 취소할 수 있어요.</Text>
        </Split>
      </View>
      <Text style={[p.small, p.center]}>둘만 나오는 사연은 계속 무료예요. 하루 2건까지 쓰는 것은 플러스도 같아요.</Text>
      {leave}
    </Page>
  );
}

const x = StyleSheet.create({
  table: { borderWidth: 1, borderColor: color.line, borderRadius: 12, overflow: 'hidden' },
  tr: { flexDirection: 'row' },
  line: { borderTopWidth: 1, borderTopColor: color.line },
  td: { flex: 1, minWidth: 0, justifyContent: 'center', paddingVertical: 11, paddingHorizontal: 9 },
  name: { flex: 0.9 },
  plusCol: { flex: 1.15, backgroundColor: wash },
  th: { fontSize: 13, fontWeight: '700', color: color.sub, lineHeight: 18 },
  free: { fontSize: 14, color: color.text, lineHeight: 20 },
  plus: { fontSize: 14, fontWeight: '700', color: color.text, lineHeight: 20 },
  price: { fontSize: 26, fontWeight: '700', color: color.text, lineHeight: 34 },
  receiptHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, paddingBottom: 4 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'baseline', justifyContent: 'space-between', columnGap: 12, paddingVertical: 3 },
  last: { marginTop: 5, paddingTop: 10, borderTopWidth: 1, borderTopColor: color.line },
  value: { fontSize: 15, fontWeight: '700', color: color.text, lineHeight: 21, textAlign: 'right', flexShrink: 1, marginLeft: 'auto' },
  busy: { alignItems: 'center', gap: 16, paddingVertical: 48 },
});
