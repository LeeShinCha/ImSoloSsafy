import { useEffect, useRef, useState } from 'react';
import { ScrollView, Text, TextInput, View } from 'react-native';

import { Profile } from '../Profile';
import { ConsentCard } from '../../ui/ConsentCard';
import { useNav } from '../../community/Stack';
import { call, type S } from '../../api/http';
import { Button, Card, ErrorText, s } from '../../community/ui/kit';
import { errMsg } from '../../community/ui/useLoad';

type Room = S['Room'];

export function Blind() {
  const nav = useNav();
  const [room, setRoom] = useState<Room>();
  const [choosing, setChoosing] = useState(false);
  const [pick, setPick] = useState<string>();
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const history = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const revision = useRef(0);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      const version = revision.current;
      try {
        const next = await call<Room>('GET', '/blind');
        if (alive && version === revision.current) {
          setRoom(next);
          setLoadError(null);
        }
      } catch (e) {
        if (alive && version === revision.current) setLoadError(errMsg(e));
      } finally {
        if (alive) timer = setTimeout(refresh, 2000);
      }
    }
    refresh();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, []);

  async function act(action: 'join' | 'leave' | 'messages' | 'select') {
    if (busy) return;
    revision.current++;
    setBusy(true);
    setError(null);
    try {
      const payload = action === 'select' ? { room: room?.id, alias: pick } : action === 'messages' ? { room: room?.id, body: draft.trim() } : undefined;
      const next = await call<Room>('POST', '/blind/' + action, payload);
      setRoom(next);
      setChoosing(false);
      setPick(undefined);
      setDraft('');
      setLoadError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      revision.current++;
      setBusy(false);
    }
  }

  if (room?.state === 'profile' && !loadError) {
    return <Profile onCancel={nav.pop} onPrepared={async () => {
      const next = await call<Room>('POST', '/blind/prepare');
      revision.current++;
      setRoom(next);
    }} />;
  }
  const active = room?.state === 'active';
  return (
    <View style={[s.screen, s.pad, { gap: 12 }]}>
      <ErrorText message={loadError || error} />
      {loadError ? (
        <Button title="방 나가기" kind="ghost" onPress={() => act('leave')} disabled={busy} />
      ) : room?.state === 'couple' ? (
        <Card><Text style={s.h2}>커플은 블라인드 소개팅에 참여할 수 없어요.</Text>
          <Button title="돌아가기" onPress={nav.pop} /></Card>
      ) : room?.state === 'consent' ? (
        <ConsentCard kind="DATING_ADULT" text="성인이며 연애 매칭에 동의합니다."
          onAgreed={() => setRoom(undefined)} />
      ) : room?.state === 'idle' ? (
        <Card>
          <Text style={s.h1}>열 명이 모이면 대화 시작</Text>
          <Text style={s.body}>남녀 다섯 명씩, 이상형 조건 없이 만나요. 사진과 실명은 숨기고 이 방에서만 쓰는 별명을 드려요.</Text>
          <Text style={s.sub}>성인 회원 중 연애 매칭에 동의한 분이 참여할 수 있어요. 연락처와 개인 정보는 채팅에 적지 마세요.</Text>
          <Button title="5대5 참여하기" disabled={busy} onPress={() => act('join')} />
        </Card>
      ) : room ? (
        <>
          <View style={[s.row, { justifyContent: 'space-between' }]}>
            <Text style={s.h2}>내 별명 · {room.alias}</Text>
            <Button title={active ? '방 나가기' : '대기 취소'} kind="ghost" disabled={busy} onPress={() => act('leave')} />
          </View>
          <Text style={s.body}>남자 {room.men}/5    여자 {room.women}/5</Text>
          {active ? (
            <>
              {room.partner && room.selected ? (
                <Button title={room.selected + '님과 1대1 대화하기'} onPress={() =>
                  nav.push('Chat', { userId: room.partner, name: room.selected })} />
              ) : room.selected ? (
                <Text style={s.body}>{room.selected}님을 선택했어요. 서로 선택하면 내 친구에 연결돼요.</Text>
              ) : choosing ? (
                <Card>
                  <Text style={s.h2}>한 사람을 선택해 주세요</Text>
                  <Text style={s.sub}>확정 후 변경할 수 없어요. 서로 선택한 두 사람만 친구로 연결돼요.</Text>
                  <View style={s.wrap}>
                    {room.candidates?.map(alias => (
                      <Button key={alias} title={alias} kind={alias === pick ? 'primary' : 'ghost'}
                        onPress={() => setPick(alias)} disabled={busy} />
                    ))}
                  </View>
                  <View style={s.row}>
                    <Button title="취소" kind="ghost" onPress={() => setChoosing(false)} />
                    <Button title="선택 확정" disabled={busy || !pick || !room.candidates?.includes(pick)}
                      onPress={() => act('select')} />
                  </View>
                </Card>
              ) : (
                <Button title="최종 선택" kind="ghost" onPress={() => setChoosing(true)} />
              )}
              <ScrollView ref={history} style={{ flex: 1 }} onContentSizeChange={() => history.current?.scrollToEnd()}>
                <Text style={s.sub}>대화가 열렸어요. 주말에 가장 하고 싶은 일은 뭔가요?</Text>
                {room.messages?.map(line => (
                  <View key={line.id} style={{
                    alignSelf: line.mine ? 'flex-end' : 'flex-start', maxWidth: '88%',
                    backgroundColor: line.mine ? '#ffe3ec' : '#edf1f6', padding: 12, marginTop: 10, borderRadius: 14,
                  }}>
                    <Text style={s.sub}>{line.alias}{line.mine ? ' · 나' : ''}</Text>
                    <Text style={s.body}>{line.body}</Text>
                  </View>
                ))}
              </ScrollView>
              <View style={s.row}>
                <TextInput style={[s.input, { flex: 1 }]} placeholder="메시지 입력" maxLength={300}
                  value={draft} editable={!busy} onChangeText={setDraft} />
                <Button title="전송" disabled={busy || !draft.trim()} onPress={() => act('messages')} />
              </View>
            </>
          ) : (
            <Card>
              <Text style={s.h2}>참여자를 기다리고 있어요</Text>
              <Text style={s.body}>열 명이 모이면 자동으로 대화가 열려요. 대기를 취소하면 자리가 반환돼요.</Text>
            </Card>
          )}
        </>
      ) : <Text style={s.sub}>참여 상태를 확인하고 있어요.</Text>}
    </View>
  );
}
