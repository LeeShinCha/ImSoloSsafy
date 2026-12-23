// 구현점 3의 '분석 결과' 화면 위에 판정단 말풍선을 얹는다. 팀원 화면과 서버는 고치지 않는다.
import { useEffect, useRef, useState } from 'react';
import { CaseResult as Original } from '../../../app/src/screens/cases/CaseResult';
import { casesApi } from '../../../app/src/api/cases';
import { mountVerdict } from '../verdict.js';

export function CaseResult({ params }) {
  const box = useRef(null);
  const [judges, setJudges] = useState(false); // 판정단이 점수와 네 관점을 보여 주면 아래 화면은 되풀이하지 않는다
  const id = params.caseId;
  useEffect(() => {
    let alive = true;
    // 아직 결과가 없거나 안전 안내로 바뀐 사연이면 아무것도 띄우지 않는다. 안내는 원래 화면이 한다.
    casesApi
      .result(id)
      .then(async r => {
        if (!alive || !r.verdict || r.safety) return;
        const plans = r.coaching_status?.status === 'READY' ? (await casesApi.coaching(id)).plans : [];
        if (alive && box.current) setJudges(mountVerdict(box.current, r, plans));
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [id]);
  return (
    <div className="case-result">
      <div ref={box} />
      <Original params={params} judgesAbove={judges} />
    </div>
  );
}
