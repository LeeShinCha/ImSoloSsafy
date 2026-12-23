// 휴대폰 갤러리 대신 브라우저의 파일 선택 창을 쓴다. 앱은 { uri }를 보내지만 브라우저는 파일 자체가 필요하다.
const files = new Map();
const append = FormData.prototype.append;
FormData.prototype.append = function (key, value, ...rest) {
  const file = value?.uri && files.get(value.uri);
  return file ? append.call(this, key, file, value.name) : append.call(this, key, value, ...rest);
};

export function launchImageLibrary() {
  return new Promise(resolve => {
    const input = Object.assign(document.createElement('input'), { type: 'file', accept: 'image/jpeg,image/png,image/webp' });
    input.oncancel = () => resolve({ didCancel: true });
    input.onchange = () => {
      const file = input.files[0];
      if (!file) {
        resolve({ didCancel: true });
        return;
      }
      const uri = URL.createObjectURL(file);
      files.set(uri, file);
      resolve({ assets: [{ uri, type: file.type, fileName: file.name, fileSize: file.size }] });
    };
    input.click();
  });
}
