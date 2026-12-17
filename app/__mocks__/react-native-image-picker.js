// 테스트용: 사진 고르기 창 대신 취소된 결과를 돌려준다
module.exports = {
  launchImageLibrary: jest.fn(async () => ({ didCancel: true })),
  launchCamera: jest.fn(async () => ({ didCancel: true })),
};
