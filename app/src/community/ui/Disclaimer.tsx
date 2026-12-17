import { Text, View } from 'react-native';

import { DISCLAIMER } from '../../api/cases';
import { color } from './kit';

/** 결과·공개 화면에 항상 붙는 고정 안내. */
export function Disclaimer({ text }: { text?: string }) {
  return (
    <View testID="disclaimer" accessibilityLabel="안내 문구" style={{ padding: 12, borderRadius: 10, backgroundColor: color.chip }}>
      <Text style={{ fontSize: 13, color: color.sub, lineHeight: 19 }}>{text || DISCLAIMER}</Text>
    </View>
  );
}

export function Bar({ a, label }: { a: number; label: string }) {
  return (
    <View accessible accessibilityLabel={label}>
      <View style={{ flexDirection: 'row', height: 14, borderRadius: 7, overflow: 'hidden', backgroundColor: color.line }}>
        <View style={{ flex: Math.max(a, 0), backgroundColor: color.primary }} />
        <View style={{ flex: Math.max(100 - a, 0), backgroundColor: color.warn }} />
      </View>
    </View>
  );
}
