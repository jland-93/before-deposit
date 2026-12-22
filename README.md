# 입금 전 대조표

AI가 추천한 코인 거래소가 금융정보분석원 신고 명부에 있는지 대조하는 휴대폰 웹 화면입니다.

- 서비스: https://jland-93.github.io/before-deposit/
- 시연 영상: https://youtu.be/WyHtUsU-ELM
- GenRank.com 개발·영상 공모전 2027 개발 트랙 출품작입니다.

## 누가 언제 여는가

처음 코인을 사 보려는 사람이 AI에게 "초보자에게 좋은 거래소"를 물어본 날 밤, 추천받은 곳에 가입하고 원화를 넣기 직전에 엽니다. AI 답에 나온 이름을 누르면 그 거래소가 신고 명부에 있는지, 있으면 법인명과 사업자등록번호가 무엇인지 나오고, 입금 전에 확인할 항목으로 이어집니다.

## 이 화면이 하는 일

GenRank.com은 매주 AI 서비스 여섯 곳에 같은 질문을 하고 답에 나온 브랜드를 모읍니다. 이 화면은 그중 암호화폐 거래소 질문의 답을 받아, 답에 나온 거래소를 하나씩 금융정보분석원의 「가상자산사업자 신고에 관한 정보공개 현황」과 맞춰 봅니다.

2026-12-20 주 측정에서는 이렇게 나왔습니다.

- AI 여섯 곳이 질문 4개에 거래소를 154번 댔고, 그중 87번은 신고 명부에서 확인되지 않았습니다.
- 답에 나온 거래소 23곳 중 명부에 있는 곳은 5곳입니다.
- 「가장 신뢰받는 암호화폐 거래소는?」에 Gemini가 댄 4곳 중 명부에 있는 곳은 없었습니다.
- AI는 「코빗」이라고 부르지만 명부에는 「디지털엑스」로 올라 있습니다.

숫자는 빌드할 때 API 응답에서 다시 셉니다. 위 숫자는 이 문서를 쓴 주의 값입니다.

## 쓰는 GenRank.com API 경로

| 경로 | 쓰는 곳 |
|---|---|
| `GET /runs?language=ko` | 측정이 끝난 가장 최근 주 찾기 |
| `GET /categories/services-financial-crypto/questions?language=ko` | 대조할 질문 목록 |
| `GET /questions/{slug}/results?language=ko&week=…` | AI별 답에 나온 거래소와 순서, 최근 4주 언급 횟수 |

화면의 거래소 이름, 순서, 횟수는 모두 이 응답에서 만듭니다. 화면마다 그 데이터가 나온 GenRank.com 질문 페이지와 브랜드 페이지로 가는 링크와 측정 주를 답니다.

## 엮은 공공 데이터

금융정보분석원 공지사항의 「가상자산사업자 신고에 관한 정보공개 현황」 엑셀입니다. `data/fiu-vasp-2026-11-30.xlsx` 가 원본이고 `scripts/registry.py` 가 `data/registry.json` 으로 바꿉니다. 명부는 매달 새로 올라오며, 새 파일을 받아 같은 명령으로 갱신합니다.

AI 답 속 이름과 명부의 줄을 짝지은 근거는 `data/aliases.json` 에 한 줄씩 적었습니다. 이름이 같다는 이유만으로 짝짓지 않고, 서비스명이 바뀐 곳은 그 서비스 누리집의 표기를 확인했습니다. 확인하지 못한 곳은 「확인 필요」로 따로 표시합니다.

## 이 화면이 말하지 않는 것

명부에 이름이 있는지만 대조합니다. 명부에 없다는 것이 위법이라는 판단은 아니고, 그 판단은 금융당국이 합니다. AI가 댄 순서는 품질이나 거래량 순위가 아닙니다. 투자 권유가 아닙니다.

## 실행

Python 3.9 이상과 Pillow 가 필요합니다. API 키는 환경변수 `GENRANK_API_KEY` 로 줍니다. 저장소에는 키가 없습니다.

```
pip install pillow
python scripts/registry.py data/fiu-vasp-2026-11-30.xlsx 2026-11-30 data/registry.json
GENRANK_API_KEY=grk_... python scripts/fetch.py
SITE_URL=http://localhost:8000 python scripts/build.py
python -m http.server 8000 --directory site
```

- `scripts/fetch.py` 는 받은 응답을 `data/genrank/{주}/` 에 저장하고, 이미 받은 주는 다시 부르지 않습니다. 한도에 걸리면 `Retry-After` 만큼 기다렸다 다시 부릅니다.
- `scripts/build.py` 는 저장된 응답과 명부로 `site/` 에 정적 HTML 을 만듭니다. 화면 내용이 첫 HTML 에 모두 들어 있고, 질문과 거래소마다 주소, 제목, 설명, 미리보기 그림이 따로 있습니다.
- GitHub Actions 가 한국 시간 월요일 아침마다 새 주 결과를 받아 다시 빌드하고 배포합니다.

## 받지 못했을 때와 결과가 없을 때

| 상황 | 화면에서 보이는 것 | 코드 |
|---|---|---|
| GenRank.com API 가 오류를 내거나 응답이 늦어 새 주를 받지 못함 | 모든 화면 위에 "새 결과를 받지 못했습니다. 마지막으로 받은 주의 결과를 보여 줍니다" 안내가 뜨고, 저장해 둔 마지막 주로 빌드합니다 | `scripts/fetch.py` 의 `main()` 이 `data/genrank/status.json` 에 실패를 적고, `scripts/build.py` 의 `notice()` 가 읽습니다 |
| 한도(429)에 걸림 | `Retry-After` 만큼 기다려 세 번까지 다시 부릅니다. 그래도 안 되면 위와 같이 처리합니다 | `scripts/fetch.py` 의 `get()` |
| 새 주 측정이 10일 넘게 올라오지 않음 | "며칠 전 측정인 결과를 보여 줍니다" 안내 | `notice()` |
| 어떤 AI 의 답에 거래소가 없음 | 그 AI 칸에 "이번 주에는 이 AI의 답에서 거래소 이름을 찾지 못했습니다" | `answers_block()` |
| 아직 아무 거래소도 고르지 않음 | "아직 고른 곳이 없습니다" | `picker()` |
| 찾는 이름이 명부와 AI 답 어디에도 없음 | 없는 이름이라고 알리고 명부 원문 링크를 줍니다 | `picker()` 의 검색 |
| 자바스크립트가 꺼져 있음 | 대조 기능이 멈췄다는 안내. 질문별·거래소별 화면은 정적 HTML 이라 그대로 보입니다 | `picker()` 의 `noscript` |
| 없는 주소 | `404.html` 에서 첫 화면으로 안내 | `main()` |

## 주간 갱신과 지난주 비교

`.github/workflows/pages.yml` 의 `schedule: cron: "0 21 * * 0"`(한국 시간 월요일 06시)이 `scripts/fetch.py` 를 돌려 최근 4주 결과를 `data/genrank/{주}/` 에 저장하고 커밋한 뒤 다시 빌드해 배포합니다. 이미 받은 주는 다시 부르지 않습니다. 첫 화면의 「지난주와 달라진 것」은 저장된 주끼리 견줘 새로 나온 거래소, 빠진 거래소, 명부에서 확인되지 않은 횟수의 변화를 적습니다(`history_block()`).

## 페이지별 제목과 미리보기

`scripts/build.py` 의 `page()` 가 화면마다 `title`, `meta description`, `canonical`, `og:image` 를 따로 씁니다. 미리보기 그림은 `og()` 가 화면별로 `site/og/` 에 만듭니다(첫 화면 1장, 질문 4장, 거래소 23장). `build_question()` 과 `build_entity()` 가 질문과 거래소마다 주소를 만들고 `sitemap.xml` 에 모두 넣습니다.

## 휴대폰 화면

휴대폰에서 먼저 쓰도록 만들었습니다. 한 줄 본문 폭, 손가락으로 누르는 선택 칸, 좁은 화면에서 AI 이름과 추천 목록을 위아래로 쌓는 배치(`@media (max-width:560px)`)를 `build.py` 의 `CSS` 에 두었습니다.

## 주소

| 주소 | 내용 |
|---|---|
| `/` | 이번 주 집계, 내가 추천받은 곳 대조하기, 찾은 것, 질문 목록 |
| `/q/{질문}/` | 질문 하나의 AI별 추천과 명부 대조 |
| `/e/{거래소}/` | 거래소 하나의 명부 대조 결과, 입금 전 확인 항목, 어느 AI가 어디서 댔는지 |
| `/feed.xml` | 주간 결과 피드 |

## 쓴 것

- 데이터: GenRank.com API v2, 금융정보분석원 가상자산사업자 신고에 관한 정보공개 현황
- 글꼴: Pretendard (길형진, SIL Open Font License 1.1). 미리보기 그림용 파일은 `assets/fonts/`, 라이선스는 `assets/fonts/OFL.txt`
- 라이브러리: Pillow (미리보기 그림)
- AI 도구: Claude Code(Anthropic Claude)로 자료 조사, 화면 설계, 코드와 문구 작성을 했습니다. 출품자는 방향을 정하고 진행을 승인했습니다.

출처: GenRank.com
