// 게시글 이미지. 없거나(검증 전·차단 포함) 불러오지 못하면 기본 '나는 쏠로싸피' 이미지를 보여 준다.
import { useEffect, useState } from 'react';
import { Image, ImageStyle, StyleProp } from 'react-native';

import { API_ORIGIN } from '../../config';
import { tokens } from '../../api/tokens';
import { color } from './kit';

export const DEFAULT_POST_IMAGE = require('../default-post.png');

type Img = { url: string; width: number; height: number } | null | undefined;

export function PostImage({ image, style, testID }: { image: Img; style?: StyleProp<ImageStyle>; testID?: string }) {
  const [auth, setAuth] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    tokens.get().then(t => alive && setAuth(t ? `Bearer ${t.access}` : null));
    return () => { alive = false; };
  }, []);
  const ratio = image ? image.width / image.height : 16 / 9;
  const base: ImageStyle = { width: '100%', aspectRatio: Math.min(Math.max(ratio, 0.75), 2), borderRadius: 18, backgroundColor: color.wash };
  if (!image || failed || !auth) {
    return <Image source={DEFAULT_POST_IMAGE} style={[base, { aspectRatio: 16 / 9 }, style]} resizeMode="cover" testID={testID ? `${testID}-default` : undefined} accessibilityLabel="기본 이미지" />;
  }
  return (
    <Image
      source={{ uri: `${API_ORIGIN}${image.url}`, headers: { Authorization: auth } }}
      style={[base, style]}
      resizeMode="cover"
      onError={() => setFailed(true)}
      testID={testID}
      accessibilityLabel="게시글 이미지"
    />
  );
}
