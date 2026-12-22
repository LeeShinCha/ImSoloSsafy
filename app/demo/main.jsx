import { Alert, AppRegistry } from 'react-native';

import App from '../App';
import { WHO } from './stubs/keychain';
import { pickedFiles } from './stubs/picker';

// 휴대폰은 사진을 { uri, type, name }으로 보내지만 브라우저는 파일 자체가 필요하다
const append = FormData.prototype.append;
FormData.prototype.append = function (key, value, ...rest) {
  const file = value?.uri && pickedFiles.get(value.uri);
  return file ? append.call(this, key, file, value.name) : append.call(this, key, value, ...rest);
};

// react-native-web의 Alert는 빈 구현이므로 신고 사유와 확인 버튼을 브라우저 대화상자로 표시한다.
Alert.alert = (title, message, buttons, options) => {
  const dialog = document.createElement('dialog');
  dialog.style.cssText = 'max-width:min(360px,85vw);border:0;border-radius:18px;padding:24px;color:#192434';
  const heading = document.createElement('strong');
  heading.textContent = title;
  const body = document.createElement('p');
  body.textContent = message || '';
  dialog.append(heading, body);
  for (const item of buttons?.length ? buttons : [{ text: '확인' }]) {
    const button = document.createElement('button');
    button.textContent = item.text;
    button.style.cssText = 'display:block;width:100%;padding:12px;margin:6px 0;border:0;border-radius:10px;background:#eef2fa;cursor:pointer';
    button.onclick = () => {
      dialog.close();
      item.onPress?.();
    };
    dialog.append(button);
  }
  dialog.oncancel = () => options?.onDismiss?.();
  dialog.onclose = () => dialog.remove();
  document.body.append(dialog);
  dialog.showModal();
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

// 로컬 체험 전용. 현재 회원을 제외한 아홉 계정으로 실제 참여 API를 호출한다.
const fill = document.createElement('button');
fill.textContent = '시연방 초기화 · 9명 대기';
fill.onclick = async () => {
  fill.disabled = true;
  try {
    const members = await (await fetch('/demo/members')).json();
    const participants = [];
    for (const { who } of members) {
      const session = await (await fetch('/demo/session?who=' + who, { method: 'POST' })).json();
      const options = { method: 'POST', headers: { Authorization: 'Bearer ' + session.access } };
      if (!(await fetch('/api/v1/blind/leave', options)).ok) throw new Error();
      if (String(who) !== WHO) participants.push(options);
    }
    for (const options of participants) {
      if (!(await fetch('/api/v1/blind/join', options)).ok) throw new Error();
    }
    fill.textContent = '9명 대기 완료 · 다시 준비';
  } catch {
    fill.textContent = '다시 참여시키기';
  } finally {
    fill.disabled = false;
  }
};
bar.append(fill);

AppRegistry.registerComponent('App', () => App);
AppRegistry.runApplication('App', { rootTag: document.getElementById('root') });
