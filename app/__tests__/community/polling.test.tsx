import { AppState } from 'react-native';
import ReactTestRenderer, { act } from 'react-test-renderer';

import { pollDelay, usePolling } from '../../src/community/ui/poll';

function Probe({ tick, active, out }: { tick: () => void; active: boolean; out?: any }) {
  const r = usePolling(tick, active);
  if (out) out.r = r;
  return null;
}

test('폴링: active 인 동안 점점 느리게 부르고, 멈추면 더 부르지 않는다', async () => {
  jest.useFakeTimers();
  const tick = jest.fn();
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => { tree = ReactTestRenderer.create(<Probe tick={tick} active />); });
  await act(async () => { jest.advanceTimersByTime(pollDelay(0)); });
  expect(tick).toHaveBeenCalledTimes(1);
  await act(async () => { jest.advanceTimersByTime(pollDelay(0)); }); // 두 번째 간격은 더 길다
  expect(tick).toHaveBeenCalledTimes(1);
  await act(async () => { jest.advanceTimersByTime(pollDelay(1)); });
  expect(tick).toHaveBeenCalledTimes(2);
  await act(async () => { tree!.update(<Probe tick={tick} active={false} />); }); // 상태가 바뀌어 멈춤
  await act(async () => { jest.advanceTimersByTime(60000); });
  expect(tick).toHaveBeenCalledTimes(2);
  await act(async () => { tree!.unmount(); });
  jest.useRealTimers();
});

test('폴링: 백그라운드에서는 쉬고, 돌아오면 한 번 바로 확인한다', async () => {
  jest.useFakeTimers();
  let handler: (st: string) => void = () => {};
  const spy = jest.spyOn(AppState, 'addEventListener').mockImplementation(((_: string, h: any) => {
    handler = h;
    return { remove: jest.fn() };
  }) as any);
  const tick = jest.fn();
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => { tree = ReactTestRenderer.create(<Probe tick={tick} active />); });
  await act(async () => { handler('background'); });
  await act(async () => { jest.advanceTimersByTime(120000); });
  expect(tick).toHaveBeenCalledTimes(0);
  await act(async () => { handler('active'); });
  expect(tick).toHaveBeenCalledTimes(1);
  await act(async () => { tree!.unmount(); });
  spy.mockRestore();
  jest.useRealTimers();
});

test('폴링: 5분이 지나면 멈추고 timedOut 이 된다', async () => {
  jest.useFakeTimers();
  const tick = jest.fn();
  const out: any = {};
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => { tree = ReactTestRenderer.create(<Probe tick={tick} active out={out} />); });
  for (let i = 0; i < 60; i++) {
    await act(async () => { jest.advanceTimersByTime(15000); });
  }
  expect(out.r.timedOut).toBe(true);
  const n = tick.mock.calls.length;
  await act(async () => { jest.advanceTimersByTime(120000); });
  expect(tick.mock.calls.length).toBe(n);
  await act(async () => { tree!.unmount(); });
  jest.useRealTimers();
});
