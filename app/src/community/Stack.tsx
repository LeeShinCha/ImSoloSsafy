// 아주 작은 스택 내비게이터 (외부 의존성 없이). 팀 앱에 react-navigation 이 들어오면 화면만 옮겨 쓴다.
import { createContext, ReactNode, useCallback, useContext, useMemo, useRef, useState } from 'react';
import { BackHandler, Pressable, StyleSheet, Text, View } from 'react-native';
import { useEffect } from 'react';

import { color } from './ui/kit';

export type Route = { name: string; params?: Record<string, unknown> };
export type ScreenMap = Record<string, (p: { params: any }) => ReactNode>;

type Nav = {
  push: (name: string, params?: Record<string, unknown>) => void;
  pop: () => void;
  replace: (name: string, params?: Record<string, unknown>) => void;
  depth: number;
};

const NavContext = createContext<Nav | null>(null);
/** 웹에서는 페이지 전체가 함께 스크롤된다. 앱에는 없는 값이라 아무 일도 하지 않는다. */
const page = globalThis as { scrollTo?: (x: number, y: number) => void };

export function useNav(): Nav {
  const nav = useContext(NavContext);
  if (!nav) {
    throw new Error('useNav must be used inside <Stack>');
  }
  return nav;
}

export function Stack({ initial, screens, titles, onExit }: { initial: Route; screens: ScreenMap; titles?: Record<string, string>; onExit?: () => void }) {
  const [routes, setRoutes] = useState<Route[]>([initial]);
  const push = useCallback((name: string, params?: Record<string, unknown>) => setRoutes(r => [...r, { name, params }]), []);
  const pop = useCallback(() => {
    if (routes.length === 1) onExit?.();
    else setRoutes(r => r.length > 1 ? r.slice(0, -1) : r);
  }, [routes.length, onExit]);
  const replace = useCallback(
    (name: string, params?: Record<string, unknown>) => setRoutes(r => [...r.slice(0, -1), { name, params }]),
    [],
  );
  const nav = useMemo(() => ({ push, pop, replace, depth: routes.length }), [push, pop, replace, routes.length]);

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (routes.length > 1) {
        pop();
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [routes.length, pop]);

  const top = routes[routes.length - 1];
  const shown = useRef(top);
  useEffect(() => {
    if (shown.current !== top) page.scrollTo?.(0, 0); // 다른 화면으로 옮기면 맨 위부터 보인다
    shown.current = top;
  }, [top]);
  const Screen = screens[top.name];
  return (
    <NavContext.Provider value={nav}>
      <View style={styles.flex}>
        {routes.length > 1 && (
          <View style={styles.header}>
            <Pressable accessibilityRole="button" accessibilityLabel="뒤로" testID="nav-back" onPress={pop} hitSlop={12} style={styles.back}>
              <Text aria-hidden style={styles.backMark}>‹</Text>
            </Pressable>
            <Text style={styles.title}>{titles?.[top.name] ?? ''}</Text>
          </View>
        )}
        <View style={styles.flex}>{Screen ? Screen({ params: top.params ?? {} }) : null}</View>
      </View>
    </NavContext.Provider>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 2, paddingHorizontal: 8, paddingVertical: 4 },
  back: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  backMark: { fontSize: 34, lineHeight: 38, color: color.text },
  title: { fontSize: 17, fontWeight: '700' },
});
