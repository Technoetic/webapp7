# webapp7

**webapp7은 배포 중에도 사용자가 쓰던 글을 지키도록 웹앱을 설계하는 코딩 에이전트용 스킬입니다.** 열어 둔 탭은 다음 화면으로 이동할 때 새 버전을 불러오고, 저장에 실패해도 초안이 남습니다. Claude Code, Codex, Antigravity CLI에서 사용할 수 있습니다.

[English](README.en.md) · [바뀐 점](CHANGELOG.md) · [v0.7.2](https://github.com/Technoetic/webapp7/releases/tag/v0.7.2) · [MIT](LICENSE) · [![CI](https://github.com/Technoetic/webapp7/actions/workflows/ci.yml/badge.svg)](https://github.com/Technoetic/webapp7/actions/workflows/ci.yml)

<!-- md-viz:start:open-tab-demo -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/art/mdviz.ko.open-tab-demo-dark.svg">
  <img src="docs/art/mdviz.ko.open-tab-demo.svg" width="640" alt="배포 중 열린 탭에서 T-1 초안이 새 버전까지 유지되는 흐름. examples/starter에서 v1.0.0의 /tickets/T-1 화면에 메모를 입력하면 sessionStorage의 draft:ticket:T-1에 저장된다. v1.1.0 배포 뒤 강제 새로고침 없이 /version.json으로 변경을 0.3초 한도로 감지하고, /summary로 이동할 때 v1.1.0으로 전환한 뒤 복귀하면 초안을 복원한다">
</picture>
<!-- md-viz:end:open-tab-demo -->

[무엇이 달라지나](#무엇이-달라지나) · [설치](#설치) · [쓰는 법](#쓰는-법) · [일곱 가지 규칙](#일곱-가지-규칙) · [측정 결과](#측정-결과) · [배포 전 확인](#배포하기-전에-확인하기) · [다른 대안](#다른-것이-나은-때) · [한계와 안전](#한계와-안전) <a name="what-changes"></a>

## 무엇이 달라지나

한 에이전트에게 두 가지 웹앱을 각각 여섯 번씩(webapp7 있음 3회, 없음 3회) 만들게 한 뒤, 12개 앱을 브라우저로 자동 검사하고 같은 모델의 별도 세션 12개에 스킬 사용 여부를 알리지 않고 코드 평가를 맡겼습니다.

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

webapp7을 적용한 앱 6개는 위 다섯 가지 동작 검사에 모두 통과했지만 개발 시간은 더 길고 간결성 점수는 낮았습니다. 다만 0.7.0 앱 6개 모두 파일 링크를 열거나 브라우저 기본 방식으로 폼을 제출하면 ‘이 주소에는 화면이 없습니다’ 오류가 났습니다. 처음에는 이 두 동작을 검사하지 않았고, 0.7.1에서 안내서를 수정한 뒤 새로 만든 앱 6개는 일곱 가지 동작을 모두 통과했습니다(코드 약 20% 증가, 별도 코드 평가 없음). [측정 결과](#측정-결과) · [측정 방법과 원자료(영문)](evals/README.md) <a name="install"></a>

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

Claude Code와 Codex에서는 첫 번째 명령의 저장소 이름에 `Technoetic/webapp7@v0.7.2`를 지정하면 이 버전으로 고정할 수 있습니다. 플러그인은 텍스트 파일 13개와 아이콘 1개로 구성됩니다. 별도 실행 프로그램·패키지·계정이 필요 없고 플러그인 자체는 데이터를 전송하지 않습니다. <a name="use"></a>

## 쓰는 법

웹앱 제작·수정·검토를 요청하면 에이전트가 스킬을 자동으로 선택합니다. 직접 지정하려면 아래처럼 스킬 이름을 붙이세요.

| 에이전트 | 예 |
|---|---|
| Claude Code | `/webapp7:webapp7 설비 점검 웹앱을 만들어 줘` |
| Codex | `$webapp7:webapp7 이 앱의 라우팅을 검토만 하고 고치지는 마` |
| Antigravity CLI | `/webapp7 열려 있는 탭이 새 판을 알아차리게 해 줘` |

작은 수정은 [스킬 안내서](plugins/webapp7/skills/webapp7/SKILL.md)만 참고하면 됩니다. 새 웹앱을 만들 때는 화면이 세 개인 [예제의 주요 코드](plugins/webapp7/skills/webapp7/references/starter.md)를 활용합니다. [전체 예제](examples/starter/)는 약 500줄이며 외부 패키지 없이 실행됩니다. `examples/starter`에서 `node build.mjs`와 `node server.mjs`를 차례로 실행한 뒤 http://127.0.0.1:3000 을 여세요. <a name="the-seven-rules"></a>

## 일곱 가지 규칙

| | 규칙 | 사용자가 체감하는 변화 |
|---|---|---|
| 1 | JavaScript는 기능별 모듈로 나누고 HTML은 구조만 담당 | 특정 기능을 고쳐도 다른 기능에 미치는 영향이 작다 |
| 2 | 스타일을 디자인 토큰·기본 스타일·컴포넌트로 구분 | 어느 화면에서나 디자인이 일관된다 |
| 3 | 화면별 클래스와 서버 API 전용 클래스 분리 | 새 화면을 추가해도 기존 화면의 동작을 유지하기 쉽다 |
| 4 | 로딩 중·결과 있음·결과 없음·오류 상태를 구분 | 빈 화면 대신 현재 상태를 확인하고 오류가 나면 다시 시도할 수 있다 |
| 5 | 화면마다 고유 주소 부여 | 링크 공유, 새로고침, 뒤로 가기가 가능하다 |
| 6 | 열려 있는 탭에도 새 버전 반영 | 쓰던 글을 유지하면서 다음 화면에서 새 버전으로 전환한다 |
| 7 | 필요할 때 iPhone·Android 홈 화면에 설치 지원 | 홈 화면에서 실행해도 새 버전을 사용할 수 있다 |

기존 프로젝트에서는 라우터, 컴포넌트, 스타일을 유지하고 [프레임워크가 제공하는 기능](plugins/webapp7/skills/webapp7/references/frameworks.md)을 먼저 활용합니다. <a name="how-an-open-tab-gets-the-new-version"></a>

### 열려 있던 탭이 새 판을 받는 방법

<img src="docs/art/open-tab.ko.gif" width="440" alt="1.0.0에서 메모를 작성하던 중 1.1.0이 배포됩니다. 다음 화면으로 이동하면 새 버전이 적용되고, 돌아오면 저장하지 않은 메모가 그대로 남습니다.">

```mermaid
flowchart TD
    A[다른 화면으로 이동] --> B[화면 데이터와 서버 버전을 동시에 요청]
    B -- 버전이 다르고 저장 중이 아님 --> C[이동할 주소에서 새 버전을 불러옴]
    B -- 같은 버전이거나 0.3초 안에 응답이 없거나 저장 중 --> D[현재 버전으로 화면을 표시하고 다음 이동 때 다시 확인]
    C --> E[작성 중이던 글을 복원]
```

이전 버전으로 되돌릴 때도 같은 방식으로 작동합니다. 예제 앱은 새 버전이 준비되면 화면 아래에 알림을 표시하며, 사용자가 직접 새로고침할 필요는 없습니다. [직접 확인하는 방법](plugins/webapp7/skills/webapp7/references/webapp-principles.md#acceptance-checks) <a name="measured"></a>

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

<!-- md-viz:start:eval-pass -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/art/mdviz.ko.eval-pass-dark.svg">
  <img src="docs/art/mdviz.ko.eval-pass.svg" width="640" alt="0.7.1은 기본 10개와 파일·폼 검사 모두 100%. 통과율(%), 길수록 좋음 · 그룹당 앱 6개(총 18개). 기본 10개 검사: 0.7.1 60/60, 0.7.0 60/60, 없음 22/60; 파일 링크 열기: 0.7.1 6/6, 0.7.0 0/6, 없음 1/6; 브라우저 폼 제출: 0.7.1 6/6, 0.7.0 0/6, 없음 6/6">
</picture>
<!-- md-viz:end:eval-pass -->

<details>
<summary>서버 응답·코드량·비용 세부 측정표 (앱 12개)</summary>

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

</details>

12개 앱 모두 주소로 각 화면을 바로 열 수 있었고, 뒤늦게 도착한 응답은 무시했으며, 저장 버튼을 두 번 눌러도 한 번만 저장했고, 없는 파일 요청은 404를 반환했으며, 서버 재시작 뒤에도 저장한 내용이 남았습니다.

**결과를 해석할 때 유의할 점:** 프레임워크 없이 한 언어와 한 모델(Claude Opus 5.6)로 만든 앱 12개를 비교했습니다. 검사 항목은 이 스킬의 규칙에서 뽑았습니다. 같은 모델로 코드를 평가한 12개 세션 중 10개는 맡은 앱 네 개 중 두 개가 비슷하다는 점을 알아차렸습니다. 위 구간은 평가자 간 편차를 나타내며, 새 앱에서도 같은 결과가 나온다고 보장하지 않습니다. 첫 번째 시도에서는 미리 정한 간결성 기준을 충족하지 못했고 위 표는 두 번째 결과입니다. [두 차례의 평가와 한계(영문)](evals/README.md) <a name="check-a-deployment-before-it-goes-live"></a>

## 배포하기 전에 확인하기

[`cachekit`](cachekit/README.md)은 배포 절차에 추가할 수 있는 별도 검증 도구입니다. 시험 서버에서 현재 버전과 다음 버전을 비교하고, 실제 브라우저 탭을 열어 둔 채 배포와 롤백을 재현합니다. 탭의 버전 전환, 작성 중인 글의 보존, 진행 중인 저장의 완료를 확인해 통과하면 종료 코드 0을, 실패하면 원인을 반환합니다.

<!-- md-viz:start:cachekit-flow -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/art/mdviz.ko.cachekit-flow-dark.svg">
  <img src="docs/art/mdviz.ko.cachekit-flow.svg" width="640" alt="cachekit 배포 전 4단계 검증. gate.py pin: 로컬 JS·CSS 해시 고정, 최대 1,000개; HTTP 정책 대조: no-cache·ETag·이전 판 보존, 서버 3대; 실제 브라우저 리허설: 갱신·롤백·초안·저장·3초 지연, 11+7 검사; gate.py verify">
</picture>
<!-- md-viz:end:cachekit-flow -->

```yaml
- uses: Technoetic/webapp7@v0.7.2
  with:
    before: before.json
    after: after.json
    rollback: http://127.0.0.1:4103
```

Python 3.11, Node.js 22와 Chrome·Edge·Firefox·Safari 중 하나가 필요합니다. GitHub Actions 실행 환경에서 예제 앱을 그대로 시험할 수 있습니다. [예제 앱으로 따라 하기(영문)](cachekit/README.md#all-steps-with-the-starter-app) <a name="when-to-use-something-else"></a>

## 다른 것이 나은 때

| 하려는 일 | 더 나은 것 |
|---|---|
| SvelteKit, Nuxt, Next.js의 갱신 | 이미 있는 기능을 켭니다. [정리한 글](plugins/webapp7/skills/webapp7/references/frameworks.md)에 설정 이름과 남는 빈틈이 있습니다 |
| Vercel·Netlify에서 열린 탭이 쓰는 옛 파일 보존 | 그곳의 skew protection(Vercel은 유료 요금제). 규칙 6과 함께 씁니다 |
| 네트워크 없이 쓰는 앱 | [Workbox](https://developer.chrome.com/docs/workbox)나 번들러의 PWA 플러그인. 규칙 7로 확인합니다 |
| 보기 좋은 디자인 | 디자인 스킬. webapp7은 취향을 다루지 않습니다 |
| 브라우저에서 하는 일반 시험 | [Playwright](https://playwright.dev/). `cachekit`은 배포만 압니다 |
<a name="limits-and-safety"></a>

## 한계와 안전

- 에이전트가 규칙을 빠뜨릴 수 있습니다. 확인 목록을 실행하도록 요청하고 결과를 검토하세요.
- 예제 앱은 Chrome·Edge 123, Firefox 124, Safari 17.5부터 지원합니다. 로그인 기능은 없습니다. 두 사람이 같은 기록을 수정하면 별도 알림 없이 마지막 저장 내용이 남습니다. 저장하지 않은 초안이 있는 상태에서 기록을 다시 열 때만 두 글을 함께 보여 줍니다.
- 프레임워크와 호스팅 정보의 확인일은 2026-12-23입니다. 이후 변경 사항은 반영되지 않았을 수 있습니다.
- `cachekit`은 다른 지역의 CDN, 모바일 기기, 로그인한 세션까지 검사하지 않습니다. 앱의 코드를 실행하므로 신뢰할 수 있는 코드에만 사용하세요. [자세한 내용(영문)](SECURITY.md) <a name="develop"></a>

## 개발

CI는 Linux·Windows·macOS에서 Python 3.11–3.15, Node.js 22–26으로 테스트하고 Chrome·Edge·Firefox·Safari에서 배포를 검증합니다. Linux에서는 코드에 의도적으로 결함을 넣고 테스트가 이를 감지하는지 250번 넘게 확인합니다. [테스트 명령(영문)](CONTRIBUTING.md#checks) · [행동 강령(영문)](CODE_OF_CONDUCT.md)

| 폴더 | 내용 |
|---|---|
| [`plugins/webapp7`](plugins/webapp7/) | 플러그인. 세 에이전트가 같은 폴더를 씁니다 |
| [`examples/starter`](examples/starter/) | 안내서에 나오는 예제 앱 |
| [`cachekit`](cachekit/) | 배포 확인 프로그램 |
| [`evals`](evals/) | 비교 자료: 요구서, 프로그램, 원자료 |

`tools/build_cache_release.py`는 실행 환경이 달라도 바이트 단위로 동일한 배포 파일을 만듭니다. 내려받은 파일은 `gh release verify-asset v0.7.2 파일 --repo Technoetic/webapp7`과 `gh attestation verify 파일 --repo Technoetic/webapp7 --source-ref refs/tags/v0.7.2`로 확인합니다. <a name="origin-and-license"></a>

## 출처와 라이선스

규칙 1–6은 [Technoetic/agentic-vault](https://github.com/Technoetic/agentic-vault) v0.56.0(MIT)에서 왔습니다. 규칙 7은 v0.3.0에서 추가했고 webapp7이라는 이름은 v0.4.0부터 사용했습니다. [MIT 라이선스](LICENSE)
