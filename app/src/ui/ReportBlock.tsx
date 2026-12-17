import { useState } from 'react';

import { api, unwrap, type Schemas } from '../api/client';
import { REPORT_REASONS } from '../labels';
import { useAction } from './hooks';
import { Body, Button, Card, Choice, ConfirmButton, ErrorText, Field, Row } from './kit';

type Reason = Schemas['ReportIn']['reason'];

/** 신고와 차단. 상대에게 알리지 않는다. */
export function ReportBlock({ userId, onBlocked }: { userId: string; onBlocked: () => void }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<Reason | null>(null);
  const [detail, setDetail] = useState('');
  const [sent, setSent] = useState(false);
  const { busy, error, run } = useAction();

  const report = () =>
    run(async () => {
      if (reason) {
        await unwrap(
          api.POST('/api/v1/reports', {
            body: { target_type: 'MATCH_PROFILE', target_id: userId, reason, detail: detail.trim() || null },
          }),
        );
        setSent(true);
        setOpen(false);
      }
    });
  const block = () =>
    run(async () => {
      await unwrap(api.POST('/api/v1/blocks', { body: { user_id: userId } }));
      onBlocked();
    });

  return (
    <>
      {sent && <Body>신고했어요. 운영자가 확인할게요.</Body>}
      {open ? (
        <Card>
          <Body>어떤 문제가 있었나요?</Body>
          <Choice options={REPORT_REASONS} value={reason} onChange={setReason} />
          <Field
            label="자세한 내용 (선택)"
            value={detail}
            onChangeText={setDetail}
            multiline
            maxLength={1000}
          />
          <Row>
            <Button grow label="취소" tone="plain" onPress={() => setOpen(false)} />
            <Button grow label="신고하기" disabled={!reason || busy} onPress={report} />
          </Row>
        </Card>
      ) : (
        !sent && <Button label="신고" tone="danger" onPress={() => setOpen(true)} />
      )}
      <ErrorText>{error}</ErrorText>
      <ConfirmButton
        label="차단"
        question="서로 더 이상 보이지 않고, 매칭과 공유한 연락 수단도 없어져요. 상대에게 알리지 않아요."
        confirmLabel="차단하기"
        onConfirm={block}
      />
    </>
  );
}
