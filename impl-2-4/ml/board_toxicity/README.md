# 게시판 유해 표현 분류 모델 (구현점 4, T4-01)

익명 게시판 2차 검증용 한국어 다중 레이블 분류 모델 PoC. 기준: 기능명세서 v3 F4-03·F4-04, 작업명세서 v3 T4-01.

## 실행

1. `T4-01_toxicity_poc.ipynb`를 Colab Pro+에서 연다(GPU: A100 권장).
2. 1번 셀 표의 데이터 라이선스를 원본 저장소에서 직접 확인하고 `LICENSE_OK`를 바꾼다. 확인 전에는 학습이 멈춘다.
3. `data/team_synthetic.csv`를 Colab 작업 폴더의 `data/`에 올린다.
4. 전부 실행하면 Google Drive `solossafy/t4-01/`에 모델, `summary.csv`, `per_label.csv`, `thresholds.json`이 남는다.

## 팀 가상 예시 (`data/team_synthetic.csv`)

열: `text`, 레이블 8종(PROFANITY, INSULT, APPEARANCE, SEXUAL, HATE, HARASSMENT, THREAT, TARGETED, 0/1), `kind`.

`kind` 값: `normal`(정상 상담), `quote`(욕설 인용 상담), `evasion`(우회 표현), `harass`, `threat`, `targeted`.
공개 데이터에 거의 없는 괴롭힘·위협·특정인 공격과, 오탐 측정용 정상 상담 글을 유형마다 최소 200개 이상 쓰는 것을 목표로 한다.
실존 인물·실제 교육생 이름은 쓰지 않는다. 실제 이용자 원문은 별도 동의 없이 넣지 않는다.

## 산출물이 쓰이는 곳

선정된 ONNX INT8 모델과 `thresholds.json`은 T4-03에서 `ToxicityClassifier`로 워커 프로세스에 탑재한다.
