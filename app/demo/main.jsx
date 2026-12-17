import { AppRegistry } from 'react-native';

import App from '../App';
import { WHO } from './stubs/keychain';
import { pickedFiles } from './stubs/picker';

// 휴대폰은 사진을 { uri, type, name }으로 보내지만 브라우저는 파일 자체가 필요하다
const append = FormData.prototype.append;
FormData.prototype.append = function (key, value, ...rest) {
  const file = value?.uri && pickedFiles.get(value.uri);
  return file ? append.call(this, key, file, value.name) : append.call(this, key, value, ...rest);
};

const bar = document.getElementById('bar');
fetch('/demo/members')
  .then(r => r.json())
  .then(members =>
    members.forEach(({ who, label }) => {
      const link = document.createElement('a');
      link.href = `/?who=${who}`;
      link.textContent = label;
      if (String(who) === WHO) {
        link.setAttribute('aria-current', 'true');
      }
      bar.append(link);
    }),
  );

AppRegistry.registerComponent('App', () => App);
AppRegistry.runApplication('App', { rootTag: document.getElementById('root') });
