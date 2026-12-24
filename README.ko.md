# webapp7

**코딩 에이전트가 만드는 웹앱이 쓰는 동안에도 제대로 움직이게 하는 스킬입니다.** 새 판을 배포한 뒤에도,
네트워크가 느려도, 글을 쓰다 말았어도 그렇습니다. Claude Code, Codex, Antigravity CLI에서 씁니다.

[English](README.md) · [바뀐 점](CHANGELOG.md) · [v0.7.2](https://github.com/Technoetic/webapp7/releases/tag/v0.7.2) · [MIT](LICENSE) · [![CI](https://github.com/Technoetic/webapp7/actions/workflows/ci.yml/badge.svg)](https://github.com/Technoetic/webapp7/actions/workflows/ci.yml)

## 무엇이 달라지나

한 에이전트에게 요구서 두 가지로 웹앱을 만들게 했습니다. 요구서마다 webapp7을 쓴 것 3개, 쓰지 않은 것 3개입니다.
프로그램이 앱 12개를 브라우저에서 써 보았고, 같은 모델의 다른 세션 12개가 어느 쪽인지 모른 채 코드를 읽고 점수를
매겼습니다.

<!-- numbers: short -->
| 앱 12개, 같은 에이전트 | webapp7 0.7.0 있음 | 없음 |
|---|---:|---:|
| 열려 있던 탭이 다음 화면에서 새 판으로 바뀜 | **6/6** | 3/6 |
| 되돌리면 다음 화면에서 옛 판으로 돌아감 | **6/6** | 2/6 |
| 쓰던 글이 화면 이동·배포·저장 실패에도 남음 | **6/6** | 3/6 |
| 저장 중에 화면을 옮겨도 앱이 저장 결과를 받음 | **6/6** | 4/6 |
| 불러오기에 실패하면 ‘다시 시도’가 나옴 | **6/6** | 0/6 |
| 심사 점수: 종합(1–5점) | **4.35** | 4.10 |
| 심사 점수: 크기에 맞게 단순함 | 3.78 | **4.41** |
| 에이전트가 쓴 시간 | 5.0–14.9분 | **3.3–8.4분** |
<!-- /numbers -->

앱이 문제 상황을 더 잘 견딥니다. 대신 만드는 시간이 길고, 심사자는 코드가 덜 단순하다고 봅니다. 0.7.0으로 만든 앱
6개에는 어떤 질문도 묻지 않았던 결함이 똑같이 있습니다. 파일로 가는 링크와 브라우저가 보내는 폼이 ‘이 주소에는 화면이
없습니다’로 끝납니다. 0.7.1에서 안내서를 고쳤습니다. 그것으로 만든 앱 6개는 이 둘도, 위의 다섯 줄도 모두 제대로 합니다.
코드는 0.7.0의 앱보다 5분의 1쯤 길고, 심사 점수는 매기지 않았습니다. [결과 전체](#측정-결과) · [잰 방법과 원자료(영문)](evals/README.md)

## 설치

**Claude Code**

```sh
claude plugin marketplace add Technoetic/webapp7
claude plugin install webapp7@technoetic-webapp7
```

**Codex**

```sh
codex plugin marketplace add Technoetic/webapp7
codex plugin add webapp7@technoetic-webapp7
```

**Antigravity CLI**

```sh
agy plugin install https://github.com/Technoetic/webapp7/tree/v0.7.2/plugins/webapp7
```

Claude Code와 Codex에서 이 판에 머물려면 첫 줄에 `Technoetic/webapp7@v0.7.2`라고 적습니다.
플러그인은 텍스트 파일 13개와 아이콘 1개입니다. 실행하는 프로그램이 없고, 패키지나 계정이 필요 없으며, 어디로도
아무것도 보내지 않습니다.

## 쓰는 법

평소처럼 웹앱을 부탁하면 됩니다. 웹앱을 만들거나 고치거나 검토하는 부탁이면 스킬이 스스로 시작합니다. 확실히
쓰게 하려면 이름을 부릅니다.

| 에이전트 | 예 |
|---|---|
| Claude Code | `/webapp7:webapp7 설비 점검 웹앱을 만들어 줘` |
| Codex | `$webapp7:webapp7 이 앱의 라우팅을 검토만 하고 고치지는 마` |
| Antigravity CLI | `/webapp7 열려 있는 탭이 새 판을 알아차리게 해 줘` |

작은 수정에는 [한 쪽](plugins/webapp7/skills/webapp7/SKILL.md)만 읽습니다. 새 앱이면 에이전트가
[돌아가는 코드](plugins/webapp7/skills/webapp7/references/starter.md)를 가져다 씁니다. 화면 3개짜리 앱의 주요
파일입니다. [앱 전체](examples/starter/)는 패키지 없이 500줄쯤입니다. `examples/starter`에서 `node build.mjs`에 이어
`node server.mjs`를 실행하고 http://127.0.0.1:3000 을 엽니다.

## 일곱 가지 규칙

| | 규칙 | 쓰는 사람에게 |
|---|---|---|
| 1 | JavaScript는 책임별 모듈로, HTML은 뼈대만 | 고칠 때 적게 바뀐다 |
| 2 | 스타일은 토큰·기본·부품 층으로 | 어느 화면이나 모양이 같다 |
| 3 | 화면마다 클래스 하나, 서버 API에 하나 | 새 화면이 옛 화면을 망가뜨리지 않는다 |
| 4 | 불러오기마다 불러오는 중, 내용, 없음, ‘다시 시도’가 있는 오류 | 빈 화면도, 끝없는 대기 표시도 없다 |
| 5 | 화면마다 주소 | 링크, 새로고침, 뒤로 가기가 된다 |
| 6 | 배포가 이미 열려 있는 탭에도 닿는다 | 옛 판에서 일하는 사람도, 글을 잃는 사람도 없다 |
| 7 | 선택: 아이폰과 안드로이드에 설치 | 홈 화면 아이콘이 새 판을 가리지 않는다 |

규칙은 프로젝트를 따릅니다. 프레임워크가 있으면 에이전트는 그 라우터와 컴포넌트와 스타일을 그대로 두고,
[프레임워크가 이미 해 주는 것](plugins/webapp7/skills/webapp7/references/frameworks.md)부터 씁니다.

### 열려 있던 탭이 새 판을 받는 방법

<img src="docs/art/open-tab.ko.gif" width="440" alt="예제 앱의 네 장면. 1: 1.0.0 판에서 메모를 쓰는 중. 2: 1.1.0 판을 배포해도 열린 탭은 그대로이고, 새 판이 준비되었다는 글이 아래에 나옴. 3: 다음 화면인 Summary는 1.1.0 판. 4: 티켓으로 돌아오면 1.1.0 판이고, 저장하지 않은 글이 그대로 있음.">

```mermaid
flowchart TD
    A[다른 화면을 연다] --> B[화면의 자료를 부르면서 서버의 판도 묻는다]
    B -- 다른 판이고 저장 중이 아님 --> C[가려던 주소를 페이지로 연다]
    B -- 같은 판, 0.3초 안에 답 없음, 또는 저장 중 --> D[화면을 보여 주고 다음 이동에서 다시 묻는다]
    C --> E[쓰던 글을 제자리에 돌려놓는다]
```

옛 판도 다른 판이므로 되돌리기도 똑같이 닿습니다. 강제 새로고침도, ‘F5를 눌러 주세요’도 없습니다. 예제 앱은 맨 아래에
한 줄을 적을 뿐입니다. [확인 목록](plugins/webapp7/skills/webapp7/references/webapp-principles.md#acceptance-checks)에
자기 앱에서 손으로 해 보는 방법이 있습니다.

## 측정 결과

심사자가 1점부터 5점까지 매긴 점수입니다.

<!-- numbers: scores -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/art/scores-dark.ko.svg">
  <img src="docs/art/scores-light.ko.svg" width="560" alt="심사자 12명의 점수, webapp7 있음 / 없음: 문제 상황에 강함 4.48 / 3.88; 고치고 더하기 쉬움 4.45 / 3.86; 요구를 지킴 4.66 / 4.65; 읽기 쉬움 4.19 / 4.23; 크기에 맞게 단순함 3.78 / 4.41; 종합 4.35 / 4.10.">
</picture>

종합은 webapp7 쪽이 0.12–0.36점 앞서고, ‘크기에 맞게 단순함’은 0.51–0.75점 뒤집니다.
둘 다 심사자 12명의 95% 구간입니다.
<!-- /numbers -->

맨 위 표에 없는 측정값입니다.

<!-- numbers: full -->
| 앱 12개, 같은 에이전트 | webapp7 0.7.0 있음 | 없음 |
|---|---:|---:|
| 없는 주소는 상태 404로 답함 | **6/6** | 0/6 |
| 페이지에 `ETag`가 있음 | **6/6** | 0/6 |
| 배포한 뒤에도 이전 판의 파일이 남음 | **6/6** | 3/6 |
| 5 MB짜리 요청을 413으로 거절함 | **6/6** | 5/6 |
| 스스로 돌리는 검사가 딸려 있음 | **6/6** | 2/6 |
| 버전 응답이 3초 걸릴 때 가장 느린 화면 이동 | 0.33초 | 묻지 않음 |
| 작은 앱: 시간, 토큰값(정가) | 5.0–5.7분, $0.72–0.79 | 3.3–3.4분, $0.79–0.86 |
| 작은 앱: 시험을 뺀 코드 줄 수 | 499–526 | 473–565 |
| 큰 앱: 시간, 토큰값(정가) | 9.1–14.9분, $1.44–1.69 | 7.5–8.4분, $1.37–1.77 |
| 큰 앱: 시험을 뺀 코드 줄 수 | 922–1,077 | 1,022–1,161 |
<!-- /numbers -->

스킬이 있든 없든 모든 앱이 화면마다 주소로 바로 열렸고, 늦게 온 답을 버렸고, 두 번 눌러도 한 번만 저장했고, 없는
파일에 404로 답했고, 서버를 다시 띄워도 저장한 내용이 남았습니다.

**이 수치로 알 수 없는 것.** 앱 12개, 모델 하나(Claude Opus 5.6), 언어 하나, 프레임워크 없음입니다. 프로그램이 던진
질문은 이 스킬의 규칙에서 나왔습니다. 심사자는 사람이 아니라 같은 모델의 다른 세션이고, 12개 가운데 10개는 맡은 앱 넷 중
둘이 닮은 것을 알아보았습니다. 구간은 심사자끼리 얼마나 다른지를 말할 뿐, 앱을 더 만들면 어떨지는 말해 주지 않습니다.
첫 시도는 우리가 정한 단순함 기준에 못 미쳤고, 이것은 두 번째입니다. [두 번의 시도와 알고 있는 약점 전부(영문)](evals/README.md).

## 배포하기 전에 확인하기

[`cachekit`](cachekit/README.md)은 배포 절차에 넣는 별도 프로그램입니다(설명서는 영문). 지금 쓰는 판과 다음 판을 시험
서버에서 비교한 뒤, 실제 브라우저에서 탭을 열어 둔 채 배포와 되돌리기를 그대로 해 봅니다. 열린 탭이 바뀌는지, 쓰던
글이 남는지, 진행 중인 저장이 끝나는지 봅니다. 답은 종료 코드 0 또는 막힌 까닭입니다.

```yaml
- uses: Technoetic/webapp7@v0.7.2
  with:
    before: before.json
    after: after.json
    rollback: http://127.0.0.1:4103
```

Python 3.11, Node.js 22, 그리고 Chrome·Edge·Firefox·Safari 가운데 하나가 필요합니다. GitHub Actions의 실행기에는
모두 들어 있습니다. 예제 앱으로 만든 앱은 고치지 않고 통과합니다. [따라 해 보기(영문)](cachekit/README.md#all-steps-with-the-starter-app)

## 다른 것이 나은 때

| 하려는 일 | 더 나은 것 |
|---|---|
| SvelteKit, Nuxt, Next.js의 갱신 | 이미 있는 기능을 켭니다. [정리한 글](plugins/webapp7/skills/webapp7/references/frameworks.md)에 설정 이름과 남는 빈틈이 있습니다 |
| Vercel·Netlify에서 열린 탭이 쓰는 옛 파일 보존 | 그곳의 skew protection(Vercel은 유료 요금제). 규칙 6과 함께 씁니다 |
| 네트워크 없이 쓰는 앱 | [Workbox](https://developer.chrome.com/docs/workbox)나 번들러의 PWA 플러그인. 규칙 7로 확인합니다 |
| 보기 좋은 디자인 | 디자인 스킬. webapp7은 취향을 다루지 않습니다 |
| 브라우저에서 하는 일반 시험 | [Playwright](https://playwright.dev/). `cachekit`은 배포만 압니다 |

## 한계와 안전

- 스킬은 조언입니다. 에이전트가 규칙을 빠뜨릴 수 있으니 확인 목록을 돌리게 하고 보고를 읽으세요.
- 예제 앱으로 만든 앱은 Chrome·Edge 123, Firefox 124, Safari 17.5부터 제대로 돌아갑니다. 로그인이 없고, 두 사람이 같은
  기록을 고치면 나중에 저장한 글만 남습니다. 알림은 없고, 내 글을 저장하지 않은 채 다시 열 때만 두 글을 함께 보여 줍니다.
- 프레임워크와 호스팅에 관한 글은 2026-12-23에 확인한 것이고, 시간이 지나면 낡습니다.
- `cachekit`은 다른 지역의 CDN, 휴대전화, 로그인한 세션을 보지 못합니다. 앱의 코드를 실행하므로 믿는 코드에만
  쓰세요. [자세히(영문)](SECURITY.md)

## 개발

CI가 시험을 Linux·Windows·macOS에서 Python 3.11–3.15, Node.js 22–26으로, 배포 시험을 Chrome·Edge·Firefox·Safari에서
돌립니다. Linux에서는 프로그램을 250번 넘게 일부러 망가뜨리고 시험이 알아차리는지도 봅니다.
[명령(영문)](CONTRIBUTING.md#checks) · [행동 강령(영문)](CODE_OF_CONDUCT.md)

| 폴더 | 내용 |
|---|---|
| [`plugins/webapp7`](plugins/webapp7/) | 플러그인. 세 에이전트가 같은 폴더를 씁니다 |
| [`examples/starter`](examples/starter/) | 안내서에 나오는 예제 앱 |
| [`cachekit`](cachekit/) | 배포 확인 프로그램 |
| [`evals`](evals/) | 비교 자료: 요구서, 프로그램, 원자료 |

`tools/build_cache_release.py`로 만든 배포 파일은 어느 컴퓨터에서나 바이트까지 같습니다. 내려받은 파일은
`gh release verify-asset v0.7.2 파일 --repo Technoetic/webapp7`과
`gh attestation verify 파일 --repo Technoetic/webapp7 --source-ref refs/tags/v0.7.2`로 확인합니다.

## 출처와 라이선스

규칙 1–6은 [Technoetic/agentic-vault](https://github.com/Technoetic/agentic-vault) v0.56.0(MIT)에서 왔습니다. 규칙 7은
v0.3.0에서 더했고, webapp7이라는 이름은 v0.4.0부터입니다. [MIT](LICENSE).
