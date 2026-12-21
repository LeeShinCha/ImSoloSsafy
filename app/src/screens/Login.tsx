import { useState } from 'react';

import { api, ApiError, unwrap, type Schemas } from '../api/client';
import { tokens } from '../api/tokens';
import { privacyBlocks } from '../content/privacy';
import { CAMPUSES, GENDERS } from '../labels';
import { useAction } from '../ui/hooks';
import { Body, Button, Card, Check, Choice, ErrorText, Field, Group, Hint, Screen, Title } from '../ui/kit';

type Step = 'email' | 'code' | 'signup';
type Campus = Schemas['SignupIn']['campus'];
type Gender = Schemas['SignupIn']['gender'];

export function Login({ onDone }: { onDone: () => void }) {
  const [step, setStep] = useState<Step>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const { busy, error, run, setError } = useAction();

  const requestCode = () =>
    run(async () => {
      await unwrap(api.POST('/api/v1/auth/otp', { body: { email: email.trim() } }));
      setCode('');
      setStep('code');
    });

  const verify = (signup?: Schemas['SignupIn']) =>
    run(async () => {
      try {
        const pair = await unwrap(
          api.POST('/api/v1/auth/verify', { body: { email: email.trim(), code, signup: signup ?? null } }),
        );
        await tokens.set({ access: pair.access, refresh: pair.refresh });
        onDone();
      } catch (e) {
        if (e instanceof ApiError && e.code === 'SIGNUP_REQUIRED') {
          setStep('signup');
          return;
        }
        if (e instanceof ApiError && e.code === 'OTP_INVALID') {
          setStep('code'); // 가입 정보를 쓰는 동안 코드가 만료됐으면 다시 받는다
        }
        throw e;
      }
    });

  if (step === 'signup') {
    return <Signup busy={busy} error={error} onBack={() => setStep('code')} onSubmit={verify} />;
  }
  if (step === 'code') {
    return (
      <Screen
        title="인증 코드 입력"
        onBack={() => {
          setError(null);
          setStep('email');
        }}
        footer={<Button label="확인" disabled={busy || code.length !== 6} onPress={() => verify()} />}
      >
        <Body>{email.trim()}로 보낸 6자리 숫자를 입력해 주세요.</Body>
        <Field
          label="인증 코드"
          value={code}
          onChangeText={t => setCode(t.replace(/\D/g, '').slice(0, 6))}
          keyboardType="number-pad"
          autoComplete="one-time-code"
          maxLength={6}
        />
        <ErrorText>{error}</ErrorText>
        <Button label="코드 다시 받기" tone="plain" disabled={busy} onPress={requestCode} />
      </Screen>
    );
  }
  return (
    <Screen
      title="나는 쏠로싸피"
      footer={<Button label="인증 코드 받기" disabled={busy || !email.includes('@')} onPress={requestCode} />}
    >
      <Body>이메일로 로그인해요. 처음이면 가입으로 이어져요.</Body>
      <Field
        label="이메일"
        value={email}
        onChangeText={setEmail}
        keyboardType="email-address"
        autoCapitalize="none"
        autoComplete="email"
        autoCorrect={false}
      />
      <ErrorText>{error}</ErrorText>
    </Screen>
  );
}

function Signup({
  busy,
  error,
  onBack,
  onSubmit,
}: {
  busy: boolean;
  error: string | null;
  onBack: () => void;
  onSubmit: (signup: Schemas['SignupIn']) => void;
}) {
  const [name, setName] = useState('');
  const [campus, setCampus] = useState<Campus | null>(null);
  const [classGroup, setClassGroup] = useState('');
  const [generation, setGeneration] = useState('');
  const [gender, setGender] = useState<Gender | null>(null);
  const [birthYear, setBirthYear] = useState('');
  const [terms, setTerms] = useState(false);
  const [privacy, setPrivacy] = useState(false);
  const [showPrivacy, setShowPrivacy] = useState(false);
  const [policy, setPolicy] = useState(false);

  const filled =
    name.trim() &&
    campus &&
    classGroup.trim() &&
    generation &&
    gender &&
    birthYear.length === 4 &&
    terms &&
    privacy &&
    policy;

  const submit = () => {
    if (campus && gender) {
      onSubmit({
        real_name: name.trim(),
        campus,
        class_group: classGroup.trim(),
        generation: Number(generation),
        gender,
        birth_year: Number(birthYear),
        terms_agreed: terms,
        privacy_agreed: privacy,
        community_policy_agreed: policy,
      });
    }
  };

  return (
    <Screen
      title="가입 정보"
      onBack={onBack}
      footer={<Button label="가입하기" disabled={busy || !filled} onPress={submit} />}
    >
      <Field
        label="이름"
        hint="매칭 카드에 실명으로 보여요. 나중에 바꿀 수 없어요."
        value={name}
        onChangeText={setName}
        maxLength={50}
      />
      <Group label="캠퍼스">
        <Choice options={CAMPUSES} value={campus} onChange={setCampus} />
      </Group>
      <Field
        label="반"
        hint="같은 반을 추천에서 빼는 데만 쓰고 다른 사람에게 보이지 않아요."
        value={classGroup}
        onChangeText={setClassGroup}
        maxLength={20}
      />
      <Field
        label="기수"
        value={generation}
        onChangeText={t => setGeneration(t.replace(/\D/g, '').slice(0, 2))}
        keyboardType="number-pad"
      />
      <Group label="성별">
        <Choice options={GENDERS} value={gender} onChange={setGender} />
      </Group>
      <Field
        label="태어난 해"
        placeholder="예: 2000"
        value={birthYear}
        onChangeText={t => setBirthYear(t.replace(/\D/g, '').slice(0, 4))}
        keyboardType="number-pad"
      />
      <Group label="필수 동의">
        <Check label="이용약관에 동의해요" value={terms} onChange={setTerms} />
        <Check label="개인정보 처리방침에 동의해요" value={privacy} onChange={setPrivacy} />
        <Button
          label={showPrivacy ? '개인정보 처리방침 닫기' : '개인정보 처리방침 보기'}
          tone="plain"
          onPress={() => setShowPrivacy(!showPrivacy)}
        />
        {showPrivacy && <PrivacyText />}
        <Check label="커뮤니티 운영정책에 동의해요" value={policy} onChange={setPolicy} />
      </Group>
      <Hint>연애 매칭은 선택이에요. 가입해도 바로 추천에 나오지 않아요.</Hint>
      <ErrorText>{error}</ErrorText>
    </Screen>
  );
}

/** 개인정보 처리방침 전문 (app/src/content/privacy.ts = docs/policies/privacy-policy.md). */
export function PrivacyText() {
  return (
    <Card>
      {privacyBlocks().map((b, i) =>
        b.kind === 'h1' || b.kind === 'h2' ? (
          <Title key={i}>{b.text}</Title>
        ) : (
          <Body key={i}>{b.kind === 'li' || b.kind === 'row' ? `· ${b.text}` : b.text}</Body>
        ),
      )}
    </Card>
  );
}
