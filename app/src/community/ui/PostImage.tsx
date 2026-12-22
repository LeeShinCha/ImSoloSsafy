// 게시글 이미지. 없거나(검증 전·차단 포함) 불러오지 못하면 기본 '나는 쏠로싸피' 이미지를 보여 준다.
import { useEffect, useState } from 'react';
import { Image, ImageSourcePropType, ImageStyle, Platform, StyleProp } from 'react-native';

import { makeAuthFetch, photoSource } from '../../api/client';
import { tokens } from '../../api/tokens';
import defaultPostImage from '../default-post.png';

export const DEFAULT_POST_IMAGE = typeof defaultPostImage === 'string' ? { uri: defaultPostImage } : defaultPostImage;

type Img = { url: string; width: number; height: number } | null | undefined;
type LoadedImage = { path: string; source: ImageSourcePropType };

const authFetch = makeAuthFetch();

export function PostImage({ image, style, testID, comment }: { image: Img; comment?: boolean; style?: StyleProp<ImageStyle>; testID?: string }) {
  const [loaded, setLoaded] = useState<LoadedImage | null>(null);
  const path = image?.url;

  useEffect(() => {
    setLoaded(null);
    if (!path) return;

    const { uri } = photoSource(path);
    if (Platform.OS !== 'web') {
      let active = true;
      tokens.get().then(pair => {
        if (active && pair) {
          setLoaded({ path, source: { uri, headers: { Authorization: `Bearer ${pair.access}` } } });
        }
      });
      return () => { active = false; };
    }

    const controller = new AbortController();
    let objectUrl: string | undefined;
    // Browser image elements cannot attach the Authorization header.
    const load = async () => {
      const response = await authFetch(new Request(uri, { signal: controller.signal }));
      if (!response.ok) return;
      const blob = await response.blob();
      if (controller.signal.aborted || !blob.type.startsWith('image/')) return;
      objectUrl = URL.createObjectURL(blob);
      setLoaded({ path, source: { uri: objectUrl } });
    };
    load().catch(() => { /* Keep showing the default image. */ });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);

  const ratio = image ? image.width / image.height : 16 / 9;
  const base: ImageStyle = { width: '100%', aspectRatio: Math.min(Math.max(ratio, 0.75), 2), borderRadius: 12, backgroundColor: '#EEF1FB' };
  if (!loaded || loaded.path !== path) {
    if (comment) return null;
    return <Image source={DEFAULT_POST_IMAGE} style={[base, { aspectRatio: 16 / 9 }, style]} resizeMode="cover" testID={testID ? `${testID}-default` : undefined} accessibilityLabel="기본 이미지" />;
  }
  return (
    <Image
      source={loaded.source}
      style={[base, style]}
      resizeMode={comment ? 'contain' : 'cover'}
      onError={() => setLoaded(current => current === loaded ? null : current)}
      testID={testID}
      accessibilityLabel={comment ? '댓글 첨부 이미지' : '게시글 이미지'}
    />
  );
}
