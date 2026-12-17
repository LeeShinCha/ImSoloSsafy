/* eslint-env jest */
// 휴대폰 기능이 필요한 모듈은 테스트에서 가짜로 바꾼다
jest.mock(
  'react-native-safe-area-context',
  () => require('react-native-safe-area-context/jest/mock').default,
);
jest.mock('react-native-keychain', () => {
  let saved = false;
  return {
    getGenericPassword: jest.fn(async () => saved),
    setGenericPassword: jest.fn(async (username, password) => {
      saved = { username, password };
      return true;
    }),
    resetGenericPassword: jest.fn(async () => {
      saved = false;
      return true;
    }),
  };
});
jest.mock('react-native-image-picker', () => ({ launchImageLibrary: jest.fn() }));
