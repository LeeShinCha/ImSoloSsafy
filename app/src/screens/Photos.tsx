import { useState } from 'react';
import { Image, StyleSheet, View } from 'react-native';
import { launchImageLibrary } from 'react-native-image-picker';

import { api, photoSource, unwrap, uploadPhoto } from '../api/client';
import { useNav } from '../nav';
import { ConsentCard, loadConsents } from '../ui/ConsentCard';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Card, ErrorText, Hint, Loading, Row, Screen } from '../ui/kit';

const REVIEW: Record<string, string> = {
  PENDING: '운영자 확인 중이에요. 승인되면 다른 사람에게 보여요.',
  APPROVED: '공개 중이에요.',
  REJECTED: '공개할 수 없는 사진이에요. 다른 사진을 올려 주세요.',
};

const load = async () => {
  const [photos, consents] = await Promise.all([unwrap(api.GET('/api/v1/me/photos')), loadConsents()]);
  return { photos, agreed: consents.has('PHOTO_PROCESSING') };
};

export function Photos() {
  const nav = useNav();
  const { data, error, reload, setData } = useLoad(load);
  const action = useAction();
  const [uploading, setUploading] = useState(false);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const show = (photos: typeof data.photos) => setData({ ...data, photos });

  const add = () =>
    action.run(async () => {
      // 큰 사진은 올리기 전에 줄인다 (서버 한도 5MB). 위치 정보는 서버가 지운다
      const picked = await launchImageLibrary({
        mediaType: 'photo',
        selectionLimit: 1,
        maxWidth: 1600,
        maxHeight: 1600,
        quality: 0.9,
      });
      const asset = picked.assets?.[0];
      if (!asset?.uri) {
        return; // 고르지 않고 닫음
      }
      setUploading(true);
      try {
        show(
          await uploadPhoto({
            uri: asset.uri,
            type: asset.type ?? 'image/jpeg',
            name: asset.fileName ?? 'photo.jpg',
          }),
        );
      } finally {
        setUploading(false);
      }
    });

  return (
    <Screen
      title="사진"
      onBack={nav.back}
      footer={
        data.agreed && (
          <>
            <ErrorText>{action.error}</ErrorText>
            <Button label={uploading ? '올리는 중…' : '사진 고르기'} disabled={action.busy} onPress={add} />
          </>
        )
      }
    >
      {!data.agreed && (
        <ConsentCard
          kind="PHOTO_PROCESSING"
          text="사진은 운영자가 확인한 뒤 공개돼요. 사진을 저장하고 확인하는 데 동의해 주세요."
          onAgreed={reload}
        />
      )}
      <Hint>얼굴이 나온 본인 사진을 올려 주세요. 사진 속 위치 정보는 자동으로 지워요.</Hint>
      {data.photos.length === 0 && <Body>아직 올린 사진이 없어요.</Body>}
      {data.photos.map((p, i) => (
        <Card key={p.id}>
          <Image accessibilityLabel={`내 사진 ${i + 1}`} source={photoSource(p.url)} style={styles.photo} />
          <Body>{p.is_primary ? '대표 사진' : '추가 사진'}</Body>
          <Hint>{REVIEW[p.review_status] ?? p.review_status}</Hint>
          <Row>
            {!p.is_primary && (
              <Button
                grow
                label="대표로"
                tone="plain"
                disabled={action.busy}
                onPress={() =>
                  action.run(async () =>
                    show(
                      await unwrap(
                        api.POST('/api/v1/me/photos/{photo_id}/primary', {
                          params: { path: { photo_id: p.id } },
                        }),
                      ),
                    ),
                  )
                }
              />
            )}
            <Button
              grow
              label="삭제"
              tone="danger"
              disabled={action.busy}
              onPress={() =>
                action.run(async () =>
                  show(
                    await unwrap(
                      api.DELETE('/api/v1/me/photos/{photo_id}', { params: { path: { photo_id: p.id } } }),
                    ),
                  ),
                )
              }
            />
          </Row>
        </Card>
      ))}
      <View />
    </Screen>
  );
}

const styles = StyleSheet.create({
  photo: { width: '100%', aspectRatio: 1, borderRadius: 12 },
});
