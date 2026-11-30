/**
 * @format
 */

import ReactTestRenderer from 'react-test-renderer';
import App from '../App';

jest.mock('react-native-safe-area-context', () =>
  require('react-native-safe-area-context/jest/mock').default,
);

beforeEach(() => {
  globalThis.fetch = jest.fn(() =>
    Promise.resolve(
      new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    ),
  ) as jest.Mock;
});

test('shows connected when the health check succeeds', async () => {
  let tree: ReactTestRenderer.ReactTestRenderer | undefined;
  await ReactTestRenderer.act(async () => {
    tree = ReactTestRenderer.create(<App />);
  });
  const status = tree!.root.findByProps({ testID: 'server-status' });
  expect(status.props.children).toContain('서버 연결됨');
});
