// 휴대폰 갤러리 대신 브라우저의 파일 선택 창을 쓴다
export const pickedFiles = new Map();

export function launchImageLibrary(options = {}) {
  return new Promise(resolve => {
    const input = Object.assign(document.createElement('input'), {
      type: 'file',
      accept: options.restrictMimeTypes?.join(',') || 'image/jpeg,image/png,image/webp',
    });
    input.oncancel = () => resolve({ didCancel: true });
    input.onchange = () => {
      const file = input.files[0];
      const uri = URL.createObjectURL(file);
      pickedFiles.set(uri, file);
      resolve({ assets: [{ uri, type: file.type, fileName: file.name, fileSize: file.size, release: () => { pickedFiles.delete(uri); URL.revokeObjectURL(uri); } }] });
    };
    input.click();
  });
}
