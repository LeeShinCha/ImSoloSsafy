// 앱 화면이 쓰는 'react-native' 대신 쓴다.
//  - Alert: react-native-web에서는 아무 일도 하지 않아서 웹의 창으로 띄운다.
//  - Image: 게시글 사진은 로그인 토큰을 함께 보내야 열린다.
import { Fragment, createContext, createElement, forwardRef, isValidElement, useContext, useEffect, useImperativeHandle, useRef, useState } from 'react';
import { FlatList as WebFlatList, Image as WebImage, ScrollView as WebScrollView, View } from 'react-native-web';

export * from 'react-native-web';

export const BackHandler = { addEventListener: () => ({ remove() {} }) }; // 휴대폰 뒤로 버튼은 웹에 없다

export const DocumentScroll = createContext(false);

export const ScrollView = forwardRef(function ScrollView(props, ref) {
  const page = useContext(DocumentScroll);
  const box = useRef(null);
  // 화면 전체가 스크롤되므로 scrollTo의 y는 이 묶음의 위쪽에서부터 센다
  useImperativeHandle(page && !props.horizontal ? ref : null, () => ({
    scrollTo: ({ y = 0, animated = true } = {}) =>
      window.scrollTo({ top: box.current.getBoundingClientRect().top + window.scrollY + y - 72, behavior: animated ? 'smooth' : 'instant' }),
  }), []);
  if (!page || props.horizontal) return createElement(WebScrollView, { ...props, ref });
  return createElement(View, { style: [props.style, props.contentContainerStyle], ref: box }, props.children);
});

const listSlot = component => component && (isValidElement(component) ? component : createElement(component));

function DocumentList({
  data = [], renderItem, keyExtractor, style, contentContainerStyle,
  ListHeaderComponent, ListEmptyComponent, ListFooterComponent, onEndReached,
}) {
  const sentinel = useRef(null);
  const loadMore = useRef(onEndReached);
  const canLoadMore = !!onEndReached;
  useEffect(() => { loadMore.current = onEndReached; }, [onEndReached]);
  useEffect(() => {
    if (!canLoadMore || !sentinel.current || !('IntersectionObserver' in window)) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) loadMore.current?.();
    }, { rootMargin: '350px 0px' });
    observer.observe(sentinel.current);
    return () => observer.disconnect();
  }, [canLoadMore, data.length]);

  return createElement(View, { style: [style, contentContainerStyle] },
    listSlot(ListHeaderComponent),
    data.length ? data.map((item, index) =>
      createElement(Fragment, { key: keyExtractor(item, index) }, renderItem({ item, index }))
    ) : listSlot(ListEmptyComponent),
    listSlot(ListFooterComponent),
    canLoadMore && ('IntersectionObserver' in window
      ? createElement('div', { ref: sentinel, className: 'community-list-end', 'aria-hidden': true })
      : createElement('button', { type: 'button', onClick: onEndReached }, '더 보기')),
  );
}

export const FlatList = forwardRef(function FlatList(props, ref) {
  const page = useContext(DocumentScroll);
  if (!page || props.horizontal || props.inverted) return createElement(WebFlatList, { ...props, ref });
  return createElement(DocumentList, props);
});

export const Alert = {
  alert(title, message, buttons) {
    const box = document.createElement('dialog');
    box.className = 'community-alert';
    const heading = document.createElement('h2');
    heading.textContent = title;
    box.append(heading);
    if (message) {
      const text = document.createElement('p');
      text.textContent = message;
      box.append(text);
    }
    const list = buttons?.length ? buttons : [{ text: '확인' }];
    let picked = list.find(b => b.style === 'cancel');
    const row = document.createElement('div');
    row.className = list.length > 2 ? 'stack' : 'flex';
    for (const b of list) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = b.text;
      if (b.style !== 'cancel') button.className = 'primary';
      button.onclick = () => {
        picked = b;
        box.close();
      };
      row.append(button);
    }
    box.append(row);
    box.onclose = () => {
      box.remove();
      picked?.onPress?.();
    };
    document.body.append(box);
    box.showModal();
  },
};

// 묶은 그림의 주소는 이 파일이 있는 assets/ 를 기준으로 한 './이름'이다
const place = source => (typeof source === 'string' && source.startsWith('./') ? new URL(source, import.meta.url).href : source);

export function Image({ source: given, onError, ...props }) {
  const source = place(given);
  const auth = source?.headers?.Authorization;
  const [url, setUrl] = useState(null);
  useEffect(() => {
    if (!auth) return undefined;
    let made;
    let alive = true;
    fetch(source.uri, { headers: { Authorization: auth } })
      .then(r => (r.ok ? r.blob() : Promise.reject(new Error('image'))))
      .then(blob => {
        made = URL.createObjectURL(blob);
        if (alive) setUrl(made);
      })
      .catch(() => alive && onError?.());
    return () => {
      alive = false;
      if (made) URL.revokeObjectURL(made);
    };
    // onError는 그릴 때마다 새로 만들어지므로 주소와 토큰이 바뀔 때만 다시 받는다
  }, [source?.uri, auth]);
  if (auth) return url ? createElement(WebImage, { ...props, source: { uri: url }, onError }) : null;
  return createElement(WebImage, { ...props, source, onError });
}
