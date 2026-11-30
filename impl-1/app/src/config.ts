// API 주소. 에뮬레이터에서 PC의 localhost는 10.0.2.2다.
// OpenAPI 경로가 /api/v1/... 로 시작하므로 여기에는 출처(origin)만 둔다.
// staging·production 주소는 빌드 설정(react-native-config 등)으로 바꾼다.
export const API_ORIGIN = __DEV__ ? 'http://10.0.2.2:8000' : 'https://api.iamsolossafy.example';
