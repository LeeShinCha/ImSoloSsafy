# Google Play 출시 체크리스트 — 나는 쏠로싸피

패키지 `com.iamsolossafy.app` · 표시 이름 "나는 쏠로싸피" · targetSdk 36 (Play 신규 앱 요건 충족, 2026-12-11 확인)

같은 폴더: [store-listing.md](store-listing.md) 등록정보 문구 · [privacy-policy.md](privacy-policy.md) 개인정보처리방침 초안 · [data-safety.md](data-safety.md) 데이터 보안 양식 답안 · [app-content.md](app-content.md) 앱 콘텐츠 설문(심사자 계정·등급·타겟층·UGC·AI) · [closed-testing.md](closed-testing.md) 비공개 테스트 체크리스트

## 0. 출시 전에 막히는 것 (코드)

- [ ] **로그인**: 지금 앱은 개발용 토큰 붙여 넣기 화면(`DevLogin`)이다. 팀 로그인(SSAFY 이메일 OTP)으로 바꾸기 전에는 테스트 트랙에도 올리면 안 된다.
- [ ] **서버 주소**: `app/src/config.ts` 의 운영 주소가 자리표시(`api.iamsolossafy.example`)다. Railway 운영 주소(HTTPS)로 바꾼다.
- [ ] **팀 앱 통합**: 구현점 1·3 화면과 합친 하나의 앱으로 올릴지 정한다.
- [ ] **앱 아이콘**: 기본 RN 아이콘이다. 512×512 아이콘과 런처 아이콘을 만든다.
- [ ] **계정 삭제**: Play 는 계정을 만드는 앱에 앱 안 삭제 경로와 웹 삭제 요청 URL 을 요구한다. 팀 공통(회원 탈퇴)에 있는지 확인한다.
- [ ] **심사자 계정**: SSAFY 이메일이 없는 심사자가 들어올 수 있는 심사 전용 계정(고정 OTP)이 서버에 필요하다. [app-content.md](app-content.md) 참고.
- [ ] **운영자 신고 처리 화면**: UGC 정책상 신고를 실제로 처리할 수단이 있어야 한다.
- [ ] **AI 결과 신고**: 구현점 3 분석 결과 화면에 신고 버튼 (생성형 AI 정책).

## 1. 상욱 님이 직접 할 일

- [ ] Play Console 개발자 계정 만들기, 등록비(25달러, 한 번) 결제, 본인 인증
  - 개인 계정이면 **비공개 테스트 12명 이상이 14일 연속 참여**해야 프로덕션 신청이 된다 (2023-11-13 이후 만든 개인 계정). 조직 계정(D-U-N-S 번호)은 면제.
  - 팀원·같은 반 교육생으로 테스터 12명 이상을 미리 모은다 (Gmail 주소 필요).
- [ ] 업로드 키 만들기 (아래 2번). 키 파일과 비밀번호는 비밀번호 관리자 등 안전한 곳에 백업하고 **저장소에 올리지 않는다**.
- [ ] Play 앱 서명(Play App Signing) 사용 — 신규 앱은 기본값. 업로드 키를 잃어버려도 재설정할 수 있다.
- [ ] 개인정보처리방침을 공개 URL 로 게시 (GitHub Pages, Notion 공개 페이지 등)
- [ ] 콘텐츠 등급 설문, 타겟층(만 18세 이상), 광고 없음, 데이터 보안 양식 제출

## 2. 업로드 키와 AAB 빌드

이 PC에는 아직 JDK·Android SDK 가 없다. Android Studio 를 설치하면 둘 다 들어온다 (JDK 17 이상).

```powershell
# 업로드 키 만들기 (한 번). 저장소 밖에 둔다.
keytool -genkeypair -v -storetype PKCS12 -keystore $HOME\keys\solossafy-upload.jks -alias solossafy-upload -keyalg RSA -keysize 2048 -validity 10000
```

`%USERPROFILE%\.gradle\gradle.properties` 에 추가 (저장소 안 gradle.properties 가 아님):

```
SOLOSSAFY_UPLOAD_STORE_FILE=C:\\Users\\Dev\\keys\\solossafy-upload.jks
SOLOSSAFY_UPLOAD_STORE_PASSWORD=...
SOLOSSAFY_UPLOAD_KEY_ALIAS=solossafy-upload
SOLOSSAFY_UPLOAD_KEY_PASSWORD=...
```

```powershell
cd impl-2-4\app\android
.\gradlew bundleRelease -PversionCode=1 -PversionName=1.0.0
# 결과: app\build\outputs\bundle\release\app-release.aab
```

업로드 키 설정이 없으면 디버그 키로 서명되고, 그 AAB 는 Play 가 받지 않는다. 올릴 때마다 `versionCode` 를 1씩 올린다.

## 3. Play Console 순서

1. 앱 만들기: 이름 "나는 쏠로싸피", 기본 언어 한국어, 앱, 무료
2. 앱 콘텐츠: 개인정보처리방침 URL · 광고 없음 · 앱 액세스(로그인 필요 → 심사용 테스트 계정 제공) · 콘텐츠 등급 · 타겟층 18세 이상 · 데이터 보안 · 계정 삭제 URL
3. 스토어 등록정보: [store-listing.md](store-listing.md) 문구, 아이콘 512×512, 그래픽 이미지 1024×500, 휴대전화 스크린샷 2장 이상
4. 내부 테스트 트랙에 AAB 올려 팀이 먼저 확인
5. 비공개 테스트 트랙: 테스터 12명 이상, 14일 유지 (개인 계정인 경우)
6. 프로덕션 액세스 신청 → 심사 → 출시

**심사용 계정**: 앱이 SSAFY 이메일 인증 사용자 전용이라 심사자가 들어갈 수 없다. 심사용 테스트 계정(또는 OTP 우회 계정)과 사용 방법을 "앱 액세스"에 적어야 한다. 서버에 심사 전용 계정을 만드는 방법을 팀과 정한다.

## 4. 데이팅 기능 관련 주의

소개팅(구현점 1·친구 소개 DATING 목적)이 들어간 앱은 콘텐츠 등급 설문에서 사용자 간 상호작용·만남 기능을 정확히 답해야 한다. 성인 대상 서비스이므로 타겟층은 18세 이상으로 둔다.

## 참고 (2026-12-11 확인)

- 비공개 테스트 요건: https://support.google.com/googleplay/android-developer/answer/14151465
- 대상 API 수준: https://developer.android.com/google/play/requirements/target-sdk — 신규 앱은 Android 16(API 36) 이상
