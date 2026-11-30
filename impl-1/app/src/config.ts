// API 주소. 에뮬레이터에서 PC의 localhost는 10.0.2.2다.
// staging·production 주소는 빌드 설정(T-25 이후 react-native-config 등)으로 바꾼다.
export const API_BASE_URL = __DEV__
  ? 'http://10.0.2.2:8000/api/v1'
  : 'https://api.iamsolossafy.example/api/v1';
