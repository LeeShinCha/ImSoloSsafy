import { Alert } from 'react-native';

import { safetyApi } from '../../api/friends';

export const REASONS: [string, string][] = [
  ['ABUSE', '욕설·비하'],
  ['SEXUAL_HATE', '성적·혐오 표현'],
  ['TARGETING_PRIVACY', '특정인 저격·개인정보'],
  ['THREAT_HARASSMENT', '위협·괴롭힘'],
  ['SPAM', '도배·홍보'],
  ['OTHER', '기타'],
];

/** 신고 사유 고르기 → 접수. 누가 썼는지는 서버만 안다. */
export function askReport(targetType: string, targetId: string | number, done?: () => void) {
  Alert.alert('신고 사유', '운영팀이 확인해요. 위협·저격은 바로 가려져요.', [
    ...REASONS.map(([code, label]) => ({
      text: label,
      onPress: () =>
        safetyApi
          .report(targetType, String(targetId), code)
          .then(() => Alert.alert('신고했어요', '처리 결과는 알림으로 알려 드려요.'))
          .then(done)
          .catch(() => Alert.alert('이미 신고했거나 신고할 수 없어요')),
    })),
    { text: '취소', style: 'cancel' as const },
  ]);
}
