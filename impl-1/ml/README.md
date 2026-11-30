# ml/ (ADR-009)

Google Colab Pro+에서 돌리는 오프라인 생성 노트북을 둔다. 운영 서버는 LLM을 부르지 않는다.

- `notebooks/manual_generation.ipynb` (T-21): 유형 조합별 사용설명서 문단 생성
- 입력은 서버의 `export_inputs`가 만든 가명 파일(유형 키·점수)만 쓴다. 실명·이메일·짝사랑·자유 입력 문장은 올리지 않는다.
- 상업 이용 가능한 라이선스(Apache-2.0, MIT 등) 모델만 쓴다. 출력 JSON에 model_name, model_license, prompt_version을 반드시 넣는다.
