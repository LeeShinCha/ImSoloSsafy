import { Modal, Pressable, ScrollView, Text, View } from 'react-native';

import { color, s } from './kit';

export const REPORT_REASONS: [string, string][] = [
  ['TARGETING_PRIVACY', '특정인 저격·개인정보'], ['ABUSE', '욕설·비하'], ['SEXUAL_HATE', '성적·혐오 표현'],
  ['THREAT_HARASSMENT', '위협·괴롭힘'], ['SPAM', '도배·홍보'], ['FAKE', '거짓·조작'], ['OTHER', '기타'],
];

/** 신고 사유를 고르는 목록 창 (Alert 은 버튼 수·접근성 한계가 있어 목록으로). */
export function ReportModal({ visible, onPick, onClose }: { visible: boolean; onPick: (code: string) => void; onClose: () => void }) {
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.4)' }}>
        <View testID="report-modal" style={{ backgroundColor: color.bg, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 16, maxHeight: '70%' }}>
          <Text style={s.h2}>신고 사유를 골라 주세요</Text>
          <Text style={s.sub}>운영팀이 확인해요. 위협·저격은 바로 가려져요.</Text>
          <ScrollView>
            {REPORT_REASONS.map(([code, label]) => (
              <Pressable key={code} accessibilityRole="button" accessibilityLabel={`신고 사유: ${label}`} testID={`report-${code}`}
                onPress={() => onPick(code)} style={{ paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: color.line }}>
                <Text style={s.body}>{label}</Text>
              </Pressable>
            ))}
          </ScrollView>
          <Pressable accessibilityRole="button" accessibilityLabel="신고 취소" testID="report-cancel" onPress={onClose} style={{ paddingVertical: 14 }}>
            <Text style={[s.body, { textAlign: 'center', color: color.sub }]}>취소</Text>
          </Pressable>
        </View>
      </View>
    </Modal>
  );
}
