// 올리기 전 안내: "이 표현은 신고될 수 있어요". 안내만 하고 막지는 않는다 (최종 판정은 올릴 때 서버가 한다).
import { Alert, Platform } from 'react-native';

import { boardApi, reasonsText } from '../../api/board';

export type Precheck = { decision: string; reason_codes: string[] };

/** 안내 문구. 문제가 없으면 null */
export function precheckMessage(r: Precheck): string | null {
  const why = reasonsText(r.reason_codes);
  const tail = why ? ` (${why})` : '';
  if (r.decision === 'BLOCK') {
    return `이대로는 올릴 수 없는 표현이 있어요${tail}. 고쳐서 올려 주세요.`;
  }
  if (r.decision === 'SUGGEST_EDIT' || r.decision === 'REVIEW') {
    return `이 표현은 신고될 수 있어요${tail}. 다듬어서 올리면 좋아요.`;
  }
  return null;
}

/** 올려도 되면 true. 미리 보기가 실패하면 그냥 올린다 (서버가 다시 본다) */
export async function confirmPrecheck(text: string): Promise<boolean> {
  let r: Precheck;
  try {
    r = await boardApi.precheck(text);
  } catch {
    return true;
  }
  const msg = precheckMessage(r);
  if (!msg) {
    return true;
  }
  if (Platform.OS === 'web') {
    return (globalThis as unknown as { confirm: (message: string) => boolean }).confirm(msg + '\n그래도 올릴까요?');
  }
  return new Promise(resolve =>
    Alert.alert('올리기 전에 확인해 주세요', msg, [
      { text: '고칠게요', style: 'cancel', onPress: () => resolve(false) },
      { text: '그래도 올리기', onPress: () => resolve(true) },
    ], { cancelable: true, onDismiss: () => resolve(false) }),
  );
}
