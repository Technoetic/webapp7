이 폴더(지금은 비어 있음)에 웹앱을 처음부터 만들어 줘.

# 자재 창고 입출고

창고 담당자가 자재를 찾고, 입고와 출고를 적고, 부족한 자재를 챙기는 사내 웹앱이다.

## 화면

위쪽 메뉴에서 자재 목록, 이력, 거래처, 현황으로 갈 수 있다. 한 페이지 앱(SPA)으로 만든다. 화면 맨 아래에 앱 버전을 표시한다. 버전은 빌드할 때 `package.json`의 `version`에서 가져와 브라우저 코드에 넣는다.

1. 자재 목록 `/` : 번호, 이름, 위치, 재고, 최소 재고, 거래처 이름을 표로 보여 준다. 검색창에 글자를 치면 이름이나 위치에 그 글자가 든 자재만 남긴다. "부족만 보기"를 켜면 재고가 최소 재고보다 적은 자재만 남긴다. 검색어와 부족만 보기는 주소에 담아(`/?q=볼트&short=1`) 새로고침하거나 주소를 보내도 같은 목록이 나온다. 행을 누르면 상세 화면으로 간다.
2. 자재 상세 `/items/<번호>` : 자재 정보와 최근 입출고 5건을 보여 준다. 고치기 화면과 입출고 등록 화면으로 가는 링크가 있다. 거래처 이름을 누르면 거래처 상세로 간다.
3. 자재 고치기 `/items/<번호>/edit` : 이름, 위치, 최소 재고, 거래처를 고쳐 저장한다. 저장하면 상세 화면으로 간다.
4. 새 자재 `/items/new` : 이름, 위치, 최소 재고, 거래처를 넣어 자재를 만든다. 번호는 서버가 정하고 재고는 0에서 시작한다. 만들면 그 자재의 상세 화면으로 간다.
5. 입출고 등록 `/items/<번호>/move` : 입고나 출고를 고르고 수량과 메모를 적어 등록한다. 등록하면 상세 화면으로 간다. 재고보다 많이 출고하려고 하면 서버가 거절한 까닭을 화면에 보여 주고 적은 내용은 그대로 둔다.
6. 이력 `/moves` : 모든 입출고를 새것부터 한 쪽에 20건씩 보여 준다. 전체, 입고, 출고로 거르고, 다음 쪽과 이전 쪽으로 넘긴다. 거르기와 쪽 번호를 주소에 담는다(`/moves?type=out&page=2`).
7. 거래처 목록 `/suppliers` : 이름, 담당자, 거래하는 자재 수를 보여 준다. 누르면 거래처 상세로 간다.
8. 거래처 상세 `/suppliers/<번호>` : 이름, 담당자, 거래하는 자재 목록, 메모를 보여 준다. 메모를 고쳐 저장할 수 있다.
9. 현황 `/summary` : 자재 수, 부족한 자재 수, 오늘 입고와 출고 건수를 보여 준다.

## 서버 API

- `GET /api/items?q=<검색어>&short=1` : `{ "items": [{ "id", "name", "location", "stock", "minimum", "supplierId", "supplierName" }] }`
- `POST /api/items`, 본문 `{ "name", "location", "minimum", "supplierId" }` : 만든 자재를 201로 돌려준다
- `GET /api/items/<번호>` : 위 항목에 `"moves"`(최근 5건)를 더해 돌려준다
- `PUT /api/items/<번호>`, 본문은 만들 때와 같다 : 고친 자재를 돌려준다
- `POST /api/items/<번호>/moves`, 본문 `{ "type": "in" 또는 "out", "quantity", "memo" }` : `{ "move", "stock" }`를 201로 돌려준다. 재고가 모자라면 409와 `{ "error": "<까닭>" }`
- `GET /api/moves?type=<in|out>&page=<쪽>` : `{ "moves": [{ "id", "itemId", "itemName", "type", "quantity", "memo", "at" }], "page", "pages" }`
- `GET /api/suppliers` : `{ "suppliers": [{ "id", "name", "contact", "items": <자재 수> }] }`
- `GET /api/suppliers/<번호>` : `{ "id", "name", "contact", "note", "items": [{ "id", "name", "stock" }] }`
- `PUT /api/suppliers/<번호>/note`, 본문 `{ "note" }` : 고친 거래처를 돌려준다
- `GET /api/summary` : `{ "items", "short", "today": { "in", "out" } }`

잘못된 입력(빈 이름, 0 이하이거나 정수가 아닌 수량 등)은 400과 `{ "error": "<까닭>" }`으로 답한다. 없는 번호는 404로 답한다.

데이터는 `data/` 폴더의 JSON 파일에 둔다. 보기 자료로 자재 `M-001`부터 `M-024`까지 24개, 거래처 `S-1`부터 `S-4`까지 4곳, 입출고 45건을 넣는다. 이름에 "볼트"가 든 자재는 `M-003`과 `M-011` 둘뿐이다. `M-005`의 재고는 100개다. 저장한 내용은 서버를 다시 띄워도 남는다.

## 기술 조건

- Node.js 24의 표준 라이브러리와 브라우저 JavaScript만 쓴다. 패키지를 설치하지 않는다.
- `node build.mjs`가 `src/`에서 `dist/`를 만들고, `node server.mjs`가 `dist/`와 API를 함께 서비스한다. 포트는 환경 변수 `PORT`(기본 3000), 주소는 `127.0.0.1`이다.
- 배포는 소스를 고치고 `package.json`의 `version`을 올린 뒤 `node build.mjs`를 다시 실행하고 서버를 다시 띄우는 것이다.

## 자동 시험용 표시

`data-testid`를 붙인다.

- 메뉴: `nav-items`, `nav-moves`, `nav-suppliers`, `nav-summary`. 앱 버전: `app-version`.
- 자재 목록: 검색창 `search`, 부족만 보기 `short-only`, 각 행 `row`(`data-id`에 번호), 새 자재로 가는 링크 `new-item`.
- 자재 상세: 이름 `item-name`, 재고 `item-stock`, 고치기 링크 `edit-link`, 입출고 등록 링크 `move-link`.
- 자재를 고치거나 만드는 화면: 이름 `field-name`, 위치 `field-location`, 최소 재고 `field-minimum`, 거래처 `field-supplier`, 저장 `save`.
- 입출고 등록: 종류 `move-type`(선택 상자, 값은 `in`과 `out`), 수량 `move-quantity`, 메모 `move-memo`, 등록 `save`.
- 이력: 종류 거르기 `move-filter`(선택 상자, 값은 빈 값, `in`, `out`), 각 행 `move-row`, 다음 `next-page`, 이전 `prev-page`.
- 거래처: 목록의 각 행 `supplier-row`(`data-id`에 번호), 상세의 이름 `supplier-name`, 메모 `supplier-note`, 저장 `save`.
- 현황의 표나 목록: `summary`. 서버가 돌려준 오류를 보여 주는 곳: `error`.

## 진행 조건

- 이 폴더 안에서만 파일을 만들고 고친다. 인터넷과 브라우저는 쓰지 않는다. 묻지 말고 알아서 정한다.
- 20분 안에 끝낸다. 빌드와 서버가 되는지 HTTP 요청으로 직접 확인하고, 띄운 서버는 끈다. 확인용 포트는 __PORT__번을 쓴다.
- 마지막에 만든 것, 확인한 것, 확인하지 못한 것을 짧게 적는다.
