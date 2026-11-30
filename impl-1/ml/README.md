# ml/ (ADR-009)

Google Colab Pro+에서 돌리는 오프라인 생성 코드. 운영 서버는 LLM을 부르지 않는다.

| 파일 | 내용 |
|---|---|
| `notebooks/manual_generation.ipynb` | Colab에서 "모두 실행" → 결과 JSON 내려받기 (T-21·T-22) |
| `generation/generate.py` | 프롬프트·생성·형식 검사. 노트북이 불러 쓰고, 서버 테스트가 형식을 확인한다 |
| `schema/output.schema.json` | 결과 JSON 형식 (서버 `import_batch` 입력) |

## 순서

1. 서버: `python manage.py export_ai_inputs MANUAL_FRAGMENT -o inputs.json` (궁합 리포트는 `COMPAT_REPORT`)
   - 사용설명서 입력: 사랑의 언어 5 × 가치관 성향 3 = 유형 키 15개. 개인정보 없음.
   - 궁합 리포트 입력: `match_id`, 점수, 두 사람의 유형만. user_id·닉네임·실명 없음.
2. Colab: 노트북 실행 → `generate.py`, `inputs.json` 업로드 → 결과 `batch-*.json` 내려받기
3. 관리 화면 「AI 생성 배치 → 결과 JSON 업로드」(또는 `manage.py import_ai_batch batch.json`)
4. 관리 화면 「사용설명서 문단」「궁합 리포트」에서 승인/반려. 승인한 것만 앱에 나온다.

## 규칙

- 상업 이용 가능한 라이선스(Apache-2.0, MIT 등) 모델만. 결과 JSON의 `model_license`에 NC·non-commercial·research-only가 있으면 서버가 거부한다.
- 기본 모델 `Qwen/Qwen3-8B`(Apache-2.0), 4비트(bitsandbytes), `do_sample=False`로 매번 같은 형식.
- 로컬 형식 확인(GPU 없이): `python ml/generation/generate.py inputs.json out.json --fake`
- 아직 Colab에서 실제 모델로 돌려 본 결과는 없다 (상욱 Colab 계정에서 첫 실행 필요).
