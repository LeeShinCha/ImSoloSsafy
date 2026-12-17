import { useState } from 'react';

import { api, unwrap, type Schemas } from '../api/client';
import { LOVE_TYPES, type LoveType } from '../content/loveTypes';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Card, ErrorText, Field, Hint, Loading, Screen, Title } from '../ui/kit';

type Section = Schemas['ManualOut']['sections'][number];
type Key = Schemas['ManualEditIn']['section'];
const load = () => unwrap(api.GET('/api/v1/me/manual'));

// 검수를 마친 AI 문단이 아직 없으면 유형 설명으로 채운다
const FROM_TYPE: Record<string, keyof LoveType> = {
  SUMMARY: 'summary',
  DO: 'tip',
  DONT: 'caution',
  DATE_TIP: 'style',
};

export function Manual() {
  const nav = useNav();
  const { data, error, reload, setData } = useLoad(load);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const type = LOVE_TYPES[data.love_language_type ?? ''];
  return (
    <Screen title="나의 연애 사용설명서" onBack={nav.back}>
      {type ? (
        <Hint>‘{type.label}’ 유형을 바탕으로 썼어요. 나와 다르면 고쳐 보세요. 나만 볼 수 있어요.</Hint>
      ) : (
        <Card>
          <Body>사랑의 언어 테스트를 하면 내 유형에 맞는 설명서를 볼 수 있어요.</Body>
          <Button
            label="테스트 하러 가기"
            onPress={() => nav.replace({ name: 'loveTest', perspective: 'RECEIVE' })}
          />
        </Card>
      )}
      {data.sections.map(s => (
        <Part
          key={s.section}
          section={s}
          text={s.is_default && type ? String(type[FROM_TYPE[s.section]] ?? s.body) : s.body}
          onSaved={setData}
        />
      ))}
    </Screen>
  );
}

function Part({
  section,
  text,
  onSaved,
}: {
  section: Section;
  text: string;
  onSaved: (m: Schemas['ManualOut']) => void;
}) {
  const { busy, error, run } = useAction();
  const [draft, setDraft] = useState<string | null>(null);
  const save = (body: string) =>
    run(async () => {
      onSaved(
        await unwrap(api.PUT('/api/v1/me/manual', { body: { section: section.section as Key, body } })),
      );
      setDraft(null);
    });
  return (
    <Card>
      <Title>{section.title}</Title>
      {draft === null ? (
        <>
          <Body>{text}</Body>
          <Button label={`‘${section.title}’ 고치기`} tone="plain" onPress={() => setDraft(text)} />
          {section.is_edited && (
            <Button
              label={`‘${section.title}’ 원래 문구로`}
              tone="plain"
              disabled={busy}
              onPress={() => save('')}
            />
          )}
        </>
      ) : (
        <>
          <Field
            label={`${section.title} 내용`}
            value={draft}
            onChangeText={setDraft}
            maxLength={500}
            multiline
          />
          <Button label="저장" disabled={busy || !draft.trim()} onPress={() => save(draft)} />
          <Button label="취소" tone="plain" onPress={() => setDraft(null)} />
        </>
      )}
      <ErrorText>{error}</ErrorText>
    </Card>
  );
}
