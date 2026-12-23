import { Text, View } from 'react-native';

import { DISCLAIMER } from '../../api/cases';
import { color } from './kit';

/** 결과·공개 화면에 항상 붙는 고정 안내. */
export function Disclaimer({ text }: { text?: string }) {
  return (
    <View testID="disclaimer" accessibilityLabel="안내 문구" style={{ paddingVertical: 14, paddingHorizontal: 16, borderRadius: 14, backgroundColor: color.wash }}>
      <Text style={{ fontSize: 13, color: color.sub, lineHeight: 19 }}>{text || DISCLAIMER}</Text>
    </View>
  );
}

/** 나(A)는 버찌색, 상대(B)는 새잎색. */
export function Bar({ a, label }: { a: number; label: string }) {
  return (
    <View accessible accessibilityLabel={label}>
      <View style={{ flexDirection: 'row', height: 14, borderRadius: 7, gap: 3, overflow: 'hidden', backgroundColor: color.bg }}>
        <View style={{ flex: Math.max(a, 0), backgroundColor: color.love }} />
        <View style={{ flex: Math.max(100 - a, 0), backgroundColor: color.leaf }} />
      </View>
    </View>
  );
}
