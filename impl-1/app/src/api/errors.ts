// 오류 코드 → 화면 문구 (docs/error-codes.md와 같이 고친다). 서버 message 대신 이 문구를 먼저 쓴다.
export const ERROR_MESSAGES: Record<string, string> = {
  VALIDATION_ERROR: '입력한 내용을 다시 확인해 주세요.',
  UNAUTHENTICATED: '다시 로그인해 주세요.',
  NOT_FOUND: '찾을 수 없어요.',
  HTTP_ERROR: '요청을 처리하지 못했어요.',
  INTERNAL_ERROR: '잠시 후 다시 시도해 주세요.',
  NETWORK_ERROR: '인터넷 연결을 확인해 주세요.',
  OTP_INVALID: '인증 코드가 맞지 않거나 만료됐어요.',
  SIGNUP_REQUIRED: '처음 오셨네요. 가입 정보를 입력해 주세요.',
  CONSENT_REQUIRED: '이용약관과 개인정보 처리방침에 동의해 주세요.',
  ACCOUNT_SUSPENDED: '이용이 정지된 계정이에요. 운영팀에 문의해 주세요.',
  TOKEN_INVALID: '로그인이 만료됐어요. 다시 로그인해 주세요.',
  PROFILE_NOT_FOUND: '프로필을 먼저 만들어 주세요.',
  NICKNAME_TAKEN: '이미 쓰는 닉네임이에요.',
  USER_NOT_FOUND: '사용자를 찾을 수 없어요.',
  ANSWERS_INCOMPLETE: '모든 문항에 답해 주세요.',
  ASSESSMENT_UNAVAILABLE: '아직 문항이 준비되지 않았어요.',
  QUESTION_NOT_FOUND: '오늘의 질문이 아직 없어요.',
  DUPLICATE_FACTOR: '같은 항목을 두 번 고를 수 없어요.',
  INVALID_CURSOR: '목록을 처음부터 다시 불러올게요.',
  ALREADY_REACTED: '이미 반응한 사람이에요.',
  LIKE_LIMIT: '오늘 좋아요를 모두 썼어요. 내일 다시 만나요.',
  CRUSH_LIMIT: '짝사랑은 3명까지예요. 취소한 자리는 7일 뒤에 다시 쓸 수 있어요.',
  CRUSH_DUPLICATE: '이미 지정한 사람이에요.',
  CRUSH_NOT_FOUND: '지정을 찾을 수 없어요.',
  TEXT_REJECTED: '사용할 수 없는 표현이 들어 있어요.',
  MATCH_NOT_FOUND: '매치를 찾을 수 없어요.',
  INVALID_BATCH: '파일 형식이 올바르지 않아요.',
  LICENSE_REJECTED: '사용할 수 없는 모델의 결과예요.',
  WRITE_LOCKED: '서비스 종료를 앞두고 새 활동이 잠겼어요.',
  SERVICE_ENDED: '서비스가 종료되었어요. 그동안 고마웠어요!',
};

export function messageFor(code: string, fallback?: string): string {
  return ERROR_MESSAGES[code] ?? fallback ?? ERROR_MESSAGES.INTERNAL_ERROR;
}
