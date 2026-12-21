// 화면 이동. 화면이 적어서 라이브러리 없이 쌓기(stack) + 아래 탭으로 처리한다.
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { BackHandler } from 'react-native';

export type Tab = 'tests' | 'feed' | 'matches' | 'friends' | 'board' | 'cases' | 'me';
export type Perspective = 'RECEIVE' | 'GIVE';
export type Route =
  | { name: 'tabs' }
  | { name: 'loveTest'; perspective: Perspective }
  | { name: 'loveResult' }
  | { name: 'characters' }
  | { name: 'character'; code: string }
  | { name: 'valueTest' }
  | { name: 'valueStats' }
  | { name: 'join' }
  | { name: 'matchSettings' }
  | { name: 'profile' }
  | { name: 'photos' }
  | { name: 'traits' }
  | { name: 'preferences' }
  | { name: 'dealbreakers' }
  | { name: 'match'; matchId: number }
  | { name: 'sentLikes' }
  | { name: 'report'; matchId: number }
  | { name: 'crushes' }
  | { name: 'daily' }
  | { name: 'balance' }
  | { name: 'priorities' }
  | { name: 'manual' };

type Nav = {
  route: Route;
  tab: Tab;
  setTab: (tab: Tab) => void;
  push: (route: Route) => void;
  replace: (route: Route) => void;
  back: () => void;
  /** 쌓인 화면을 모두 닫고 탭으로. */
  home: (tab: Tab) => void;
};

const NavContext = createContext<Nav | null>(null);

export function NavProvider({ children }: { children: ReactNode }) {
  const [stack, setStack] = useState<Route[]>([{ name: 'tabs' }]);
  const [tab, setTab] = useState<Tab>('tests');
  const depth = stack.length;
  const nav = useMemo<Nav>(
    () => ({
      route: stack[stack.length - 1],
      tab,
      setTab,
      push: route => setStack(s => [...s, route]),
      replace: route => setStack(s => [...s.slice(0, -1), route]),
      back: () => setStack(s => (s.length > 1 ? s.slice(0, -1) : s)),
      home: next => {
        setStack([{ name: 'tabs' }]);
        setTab(next);
      },
    }),
    [stack, tab],
  );
  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (depth > 1) {
        nav.back();
        return true;
      }
      return false; // 첫 화면이면 앱을 닫는다
    });
    return () => sub.remove();
  }, [depth, nav]);
  return <NavContext.Provider value={nav}>{children}</NavContext.Provider>;
}

export function useNav(): Nav {
  const nav = useContext(NavContext);
  if (!nav) {
    throw new Error('NavProvider 안에서만 쓸 수 있다');
  }
  return nav;
}
