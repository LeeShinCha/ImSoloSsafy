// 아주 작은 스택 내비게이터 (외부 의존성 없이). 팀 앱에 react-navigation 이 들어오면 화면만 옮겨 쓴다.
import { createContext, ReactNode, useCallback, useContext, useMemo, useState } from 'react';
import { BackHandler, Pressable, StyleSheet, Text, View } from 'react-native';
import { useEffect } from 'react';

export type Route = { name: string; params?: Record<string, unknown> };
export type ScreenMap = Record<string, (p: { params: any }) => ReactNode>;

type Nav = {
  push: (name: string, params?: Record<string, unknown>) => void;
  pop: () => void;
  replace: (name: string, params?: Record<string, unknown>) => void;
  depth: number;
};

const NavContext = createContext<Nav | null>(null);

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
  const Screen = screens[top.name];
  return (
    <NavContext.Provider value={nav}>
      <View style={styles.flex}>
        {routes.length > 1 && (
          <View style={styles.header}>
            <Pressable accessibilityRole="button" testID="nav-back" onPress={pop} hitSlop={12}>
              <Text style={styles.back}>‹ 뒤로</Text>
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
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 16, paddingVertical: 10 },
  back: { fontSize: 16, color: '#3B5BDB' },
  title: { fontSize: 17, fontWeight: '600' },
});
