// 불러오는 동안 보여 주는 벚꽃. 꽃잎이 한 장씩 켜진다. 금방 끝나면 아예 보이지 않는다(loading.css의 --hold).
import { flower } from './icons.js';

export const loading = (message = '불러오는 중이에요') =>
  `<div class="loading" role="status">${flower()}<p>${message}</p><p class="loading-slow">조금 오래 걸리고 있어요. 잠시만 더 기다려 주세요.</p></div>`;
