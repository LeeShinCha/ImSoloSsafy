/** 게시글 이미지: 없으면 기본 이미지, 있으면 인증 헤더로 불러오기 */
import ReactTestRenderer, { act } from 'react-test-renderer';

import { tokens } from '../../src/api/tokens';
import { imageNotice } from '../../src/screens/board/PostWrite';
import { precheckMessage } from '../../src/screens/board/precheck';
import { PostImage } from '../../src/community/ui/PostImage';

const mounted: ReactTestRenderer.ReactTestRenderer[] = [];
afterEach(async () => {
  await act(async () => {
    mounted.splice(0).forEach(t => t.unmount());
  });
});

async function render(el: React.ReactElement) {
  let tree!: ReactTestRenderer.ReactTestRenderer;
  await act(async () => {
    tree = ReactTestRenderer.create(el);
  });
  mounted.push(tree);
  return tree;
}

test('이미지가 없으면 기본 이미지', async () => {
  await tokens.set({ access: 'A', refresh: 'R' });
  const tree = await render(<PostImage image={null} testID="img" />);
  expect(tree.root.findAllByProps({ testID: 'img-default' }).length).toBeGreaterThan(0);
});

test('이미지가 있으면 토큰을 붙여 불러온다', async () => {
  await tokens.set({ access: 'A', refresh: 'R' });
  const tree = await render(<PostImage image={{ url: '/api/v1/posts/1/image?v=2', width: 800, height: 600 }} testID="img" />);
  const img = tree.root.findAll(n => n.props.testID === 'img' && n.props.source)[0];
  expect(img.props.source.uri).toMatch(/\/api\/v1\/posts\/1\/image\?v=2$/);
  expect(img.props.source.headers.Authorization).toBe('Bearer A');
});

test('이미지 검증 안내 문구', () => {
  expect(imageNotice('BLOCKED', { reason_codes: ['PERSON_PHOTO'] })).toContain('사람 얼굴 사진');
  expect(imageNotice('REVIEW')).toContain('운영자');
});

test('올리기 전 안내 문구', () => {
  expect(precheckMessage({ decision: 'ALLOW', reason_codes: [] })).toBeNull();
  expect(precheckMessage({ decision: 'SUGGEST_EDIT', reason_codes: ['PERSONAL_INFO'] })).toContain('신고될 수 있어요');
  expect(precheckMessage({ decision: 'BLOCK', reason_codes: ['PROFANITY'] })).toContain('욕설');
});
