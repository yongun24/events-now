# events-now

피클 미니앱 **`지금 행사`(3호 앱)** 가 읽는 **전국 행사·팝업 데이터(`events.json`)** 를 매일 무인으로 모아 공개하는 저장소입니다.
서버비 0원 · 개인정보 0 · 공개 데이터만 담습니다.

- 공개 주소 (GitHub Pages): <https://yongun24.github.io/events-now/events.json>
- 안내 페이지(전체 행사 목록): <https://yongun24.github.io/events-now/>
- 공유 랜딩: <https://yongun24.github.io/events-now/?event=tour-4144229> — `?event=<id>`로 열면 그 행사 카드 한 장(지도 3사·캘린더·공식 링크·앱 설치 배너), 파라미터가 없으면 전체 목록
- 앱 설치 배너의 스토어 링크: `docs/index.html`의 `STORE_URLS = { googlePlay: '', toss: '' }` 두 값만 채우면 버튼이 바로 스토어로 연결됩니다(지금은 빈 값 → ‘설치 준비중’ 안내).
- 갱신: GitHub Actions, **매일 07:00 KST** (전날 22:00 UTC) + 수동 실행(`workflow_dispatch`)
- 브랜드 키트(2차 보완): 확정 아이콘은 파스텔 핑크 3D 풍선 3개(`downloads/events-now-balloons-1-pink.png`)이며 `make_brand_assets.py`로 `docs/assets/`의 `icon-512.png`·`icon-192.png`·`apple-touch-icon.png`(180)·`favicon-32.png`(32)·`brand-mark.png`(64, 상단 제목줄용)를 만듭니다. `og-image.png`(1200×630)는 손으로 고른 확정본(“이번 주말, 뭐 하지?” + “팝업 · 스타 · 공연 · 전시 한눈에!”, 파스텔 핑크 풍선)이 `docs/assets/`에 들어 있고, `make_brand_assets.py`는 기존 `og-image.png`가 있으면 덮어쓰지 않습니다(다시 만들 때만 `--force-og`). `docs/manifest.webmanifest`(name/short_name `지금 행사`, `start_url` `/events-now/`, `standalone`, theme/background `#FFD6DC`, icons 192/512)를 `docs/index.html` `<head>`에 연결하고 `og:image`·`twitter:image`(절대 URL, `summary_large_image`)도 넣었습니다.

## 웹 페이지 (`docs/index.html`)

피클 미니앱 `지금 행사`의 최신 기능을 그대로 담은 일반 웹 버전입니다. 데이터는 인라인하지 않고 `./events.json`을 매번 읽습니다.

- **내 주변**: 지역 칩 `내 주변` → 위치 권한(`navigator.geolocation`) 또는 주소·동네 검색. 검색은 브라우저에서 **OpenStreetMap Nominatim**을 직접 호출하고(`countrycodes=kr`, `accept-language=ko`), 실패·결과 없음이면 내장 150곳 지역 사전으로 폴백합니다. 반경 `3/5/10/20km/전체 거리`, 가까운 순 정렬, 거리 배지. 위치는 `localStorage`의 `loc.label/loc.lat/loc.lng/loc.radius`에 저장됩니다.
- **지도 보기(목록 ↔ 지도)**: **Leaflet 1.9.4 + leaflet.markercluster** 로컬 번들(`docs/vendor/`, 외부 CDN 없음).
  - 타일: 라이트 = `tile.openstreetmap.org`(기본), 다크 = Esri `Canvas/World_Dark_Gray_Base`. 기본 타일이 2번 실패하면 다른 제공자(라이트 → Esri `World_Street_Map`, 다크 → OSM)로 자동 폴백. 저작권 표기 `© OpenStreetMap · © Esri`.
  - 카테고리 컬러 `L.divIcon` 핀(터치 44px) + 가까운 핀 클러스터, 필터 변경 시 `fitBounds` 자동 줌, 내 위치 파란 핀 + 반경 원(`L.circle`), 핀을 누르면 지도 안쪽 하단에 플로팅 미리보기 카드(포스터·행사명·날짜·거리·`상세 보기`).
  - Leaflet pane 이 헤더·시트를 덮지 않도록 `.map-surface`에 `isolation: isolate; z-index: 1`, 헤더 `1200` · 오버레이 `2000` · 포스터 라이트박스 `2200`.
- **상세 시트**: 상단 포스터는 넓은 4:5 프레임(`.thumb.d-poster`, `object-fit: contain`, 배경 `var(--card)` — 다크모드 통일)이고 누르면 기존 전체화면 라이트박스. **사진이 없거나 로드에 실패하면** 거대한 빈 4:5 박스 대신 납작한 컴팩트 배너(`.thumb.d-poster.d-compact`, 높이 76px · 모서리 14px · 은은한 카테고리 그라데이션 + 모노그램 원형 1자 + 분류명 + `대표 사진 준비 중`)로 바뀌어 배지·제목·기간·장소가 첫 화면에 바로 올라옵니다(공유 랜딩 `?event=` 도 `.landing-poster.is-compact` 로 동일, 사진 로드 실패 `__evImgErr` → `__evPosterFail` 시에도 전환). 주차 줄은 단색 SVG `P` 아이콘(`.ico-park`) + `주차 가능`/`주차 불가`/본문 발췌, 주소 복사·지도 3사(네이버·카카오·구글) 아이콘, 구글 캘린더·`.ics` 저장, 공유(`navigator.share` → 클립보드 → 길게 눌러 복사), 관심 저장.
- **하트 저장(컴팩트)**: 카드 우측 상단 32×32(터치 44×44), `localStorage`의 `fav.<id>`.
- **뒷 화면 스크롤 잠금**: 시트·라이트박스가 열리면 `body.sheet-lock` + `top: -scrollY`, 닫을 때 원위치 복원.
- **컴팩트 헤더(미니앱 최신판과 동일)**: **브랜드 타이틀 줄(`.title-line` — 브랜드 마크·`지금 행사`·짧은 날짜 `1.2(토) · 진행중 172`·스탬프·알림 벨)이 맨 위**에 있고 일반 흐름이라 스크롤하면 자연스럽게 사라집니다. 그 아래 sticky 헤더 2줄(검색 38px + `필터` 버튼·활성 개수 배지 `#filterCount` + 아이콘형 `목록`/`지도` 세그먼트 38px, 카테고리 칩 1줄 32px)만 `top: 0` 에 고정됩니다. 상단 안전영역 inset 은 `.title-line` 이 맡고, 지도 모드처럼 타이틀 줄이 숨을 때는 `header.top` 이 도로 챙깁니다.
- **접이식 필터 드로어(`#filterDrawer`, 기본 접힘)**: 지역(`내 주변` 포함)·날짜·빠른 필터(`내 관심사`/`곧 마감`/`NEW`/`무료만`/`♡ 저장만`)·상황별 테마 칩을 `필터` 버튼으로 열고 `닫기`로 닫습니다. 지도 보기로 바꾸면 자동으로 접힙니다.
- **`내 관심사` 빠른 토글(`#interestOnly`)**: 저장된 관심 주제·직접 키워드가 있으면 켜기/끄기 필터(분류·지역·날짜·무료만·테마 칩과 AND, 요약 칩 `내 관심사 ✕`), 하나도 없으면 관심사 알림 설정 시트(`#alertOverlay`)를 먼저 띄웁니다. 시트에서 고르고 `맞는 행사 보기`를 누르면 `내 관심사` 필터가 켜진 목록으로 바로 전환됩니다.
- **관심 분야 알림 설정(`#alertOverlay`, 미니앱과 동일)**: 카테고리 전체 선택 대신 **관심 주제 18종**(반려동물·관상어·수족관·자동차·모빌리티·캠핑·아웃도어·육아·키즈·푸드·베이커리·뷰티·패션·리빙·인테리어·게임·애니·사진·미술·재테크·창업·K-POP·콘서트 + 팬미팅·사인회·무대인사·시사회 + 연극·뮤지컬·클래식·재즈·전통·국악·과학·IT·AI) 칩(현재 매칭 건수 배지, 0건 포함) + **직접 키워드**(2자 이상·최대 15개, 추가/삭제 칩, Enter 지원) + **지역**(다중 선택, 위치가 등록돼 있으면 `내 주변`). **관심 주제는 행사 제목(title)·장르(genre)에서만** 정확한 단어로 매칭하고(영문·숫자 키워드는 단어 경계), **직접 키워드는 제목·소개·프로그램·장소·분류·장르 글 전체**에서 찾되 `반려동물 탑승 제한`·`반려동물 출입 금지`처럼 금지·제한·불가가 바로 뒤에 붙은 부정 언급은 건너뜁니다. 지금 열린 행사 중 맞는 건수를 미리보기(`지금 열린 행사 중 N건이 조건에 맞아요`)와 `맞는 행사 보기` 버튼으로 보여줍니다. `K-POP·콘서트` 주제(id `kpop`, 저장 호환 유지)는 `대중음악` 키워드로 KOPIS 대중음악 공연(콘서트·아이돌·SF9·서은광·백지영 등 45건+)을 제목·장르만으로 모두 잡습니다(현재 데이터 기준 3건 → 48건). 저장 키는 `alert.topic.<id>`·`alert.keywords`+`alert.kw.<키워드>`·`alert.region.<지역>`·`alert.near`·`alert.on`(구버전 `alert.cat.*`는 무시). 시트는 **컴팩트**: 안내 팁은 한두 줄(`.notice p`, 패딩 8px 11px), 관심 주제 칩은 높이 34px·패딩 `0 10px 0 12px`·간격 6px 에 터치 영역 `::after` 44px 라 한 화면에 18개 주제가 다 보이고, 건수 배지는 11px 소형 알약(`.check .cnt`, 선택된 칩 위에서는 `on-key` 18% 반투명)입니다.
- **활성 필터 요약(`#activeFilters`)**: 켜진 필터만 `내 주변 10km ✕`·`실내만 ✕` 같은 요약 칩으로 보여 주고(2개 이상이면 `모두 지우기`), 탭하면 그 필터만 해제됩니다.
- **가로 스크롤 `›` 힌트(`.strip` + `.strip-more`)**: 카테고리 칩·활성 필터·드로어 안 칩 줄 오른쪽에 더 남은 항목이 있을 때만 페이드와 `›`가 뜨고, 탭하면 70%만큼 스무스 스크롤합니다.
- **지도 모드**: `body.map-mode`에서 타이틀·목록 머리·배너·알림 카드·푸터를 숨기고 지도 높이를 `calc(100dvh - 190px)`(최소 460px)로 넓힙니다. 핀 미리보기 카드의 닫기 `✕`는 `상세 보기`와 겹치지 않게 카드 우상단 바깥 원형 칩으로 띄웁니다.
- **`오늘 NEW` · `곧 마감(D-3)`** 필터·배지, **상황별 1탭 테마 칩**(`실내만` · `아이랑` · `주말 무료`), 날짜 필터(오늘·이번 주말·날짜 지정 미니 캘린더). `곧 마감`은 `곧 마감 D-1`(오늘까지면 `곧 마감 오늘까지`) 한 배지로 합쳐 보이고, `무료`는 틸 계열(`--teal`)로 `진행중`(초록)과 색을 나눈 배지입니다. 빈 썸네일 안에는 모노그램 1자(`.thumb-mono`)만 두고 카테고리명은 아래 `thumb-cat` 알약에만 보입니다. 텍스트 대비 보강을 위해 라이트 `--faint`는 `#6A7079`(흰 카드 대비 4.9:1), 다크는 `#8A909B`입니다.
- **공유 랜딩 `?event=<id>`**: 포스터·상세·3사 지도·캘린더 2버튼·`다른 행사 더 보기`, 행사 내용으로 OG/트위터 메타 갱신. 목록 화면과 상·하단 앱 설치 배너(`STORE_URLS`).
- **이미지**: 미니앱 웹뷰와 달리 브라우저이므로 공식 대표 이미지 `ev.imageUrl`을 원본 주소로 직접 불러옵니다(`referrerpolicy="no-referrer"`, 실패 시 카테고리 색 폴백).
- **카테고리 칩 인기순 배치 + `스타` 신설**: 칩 순서는 `전체 · 팝업 · 스타 · 전시 · 공연 · 축제 · 박람회 · 문화행사`. `스타`는 연예인 공식 홍보 일정(팬미팅·팬콘·하이터치·무대인사·GV·시사회·팬사인회·쇼케이스·포토월·제작발표회·북토크·토크쇼) 카테고리로, 전용 색상 토큰 `--c-스타`(라이트 `#e11d48` · 다크 `#fb7185`)이 칩 스와치·썸네일 폴백·핀·지도 범례·미리보기·상세에 자동 적용됩니다(미니앱과 동일). 아직 등록된 `스타` 일정이 없으면 스타 칩을 눌렀을 때 “아직 등록된 공식 스타 일정이 없어요 · 매일 오전 7시 후보함에서 새 스타 일정을 찾아 업데이트됩니다.” 안내를 보여 줍니다(목록·지도 모두).
- **푸터·스탬프 카드**: 출처 안내 아래 `행사 등록·제휴 문의` mailto 링크 1줄(`mailto:yongun2437@gmail.com?subject=[지금 행사] 행사 등록·제휴 문의`). 스탬프 공유 카드는 최근 5건을 넘으면 `외 N곳`을 표시하고, 하단에 파스텔 핑크(`#FFD6DC`) 브랜드 바(풍선 점 3개 · `지금 행사` · 주소)를 그립니다(외부 CDN 없음).
- 검증: `python3 test_web.py` (quickjs 하네스, 379개 체크).

## 수집원

| 출처 (`source`) | 내용 | 방법 |
| --- | --- | --- |
| `TourAPI` | 한국관광공사 TourAPI 축제·행사 (`eventStartDate=20270101`, `eventEndDate=20270331` → 창은 `collect.py`의 `WINDOW_START/END`) | `KorService2/searchFestival2` + `detailIntro2` (`DATA_GO_KR_API_KEY`) |
| `KOPIS` | 공연예술통합전산망 공연 (장르별 균등 샘플 — `KOPIS_QUOTA` 대중음악 100 · 뮤지컬 30 · 클래식 25 · 연극 20 …, 다음 갱신 때 대중음악이 45→100건으로 늘어남) | `kopis.or.kr/openApi/restful/pblprfr` 목록·상세 + 공연장(`prfplc`) (`KOPIS_API_KEY`) |
| `서울시` | 서울문화포털 문화행사 목록·상세 | `culture.seoul.go.kr` 목록 JSON + 상세 HTML (키 없음, HTTPS) |
| `KINTEX` | 킨텍스 공식 행사 일정 | 공식 엑셀(`downExcel.do`) + 캘린더 JSON + 목록 썸네일 |
| `COEX` | 코엑스 공식 행사 일정 | `coex.co.kr/event/full-schedules` HTML |
| `팝업큐레이션` | 팝업스토어 (언론 보도·주최 측 공식 안내로 기간·장소를 확인한 건) | `popup_curated.json` 수동 갱신 |
| `뉴스 검증(자동)` | 뉴스 기사로 확인된 팝업·스타(팬미팅·팬콘·하이터치·무대인사·GV·시사회·팬사인회·쇼케이스·포토월·제작발표회·북토크·토크쇼) 단기 행사 | `collect_popup_rss.py` 후보 → `enrich_rss_gemini.py`(무료 Gemini REST, `GEMINI_API_KEY`)가 기사 원문을 판정 → `docs/auto_rss_events.json` |

> 팝업스토어는 공식 오픈 API가 없습니다(popply·popga 등 민간 집계 사이트는 수집 대상에서 제외).
> 그래서 `팝업큐레이션`만 자동 수집이 아니라 **사람이 확인해 `popup_curated.json`에 적는 수동 큐레이션**입니다.
> 새 팝업을 넣을 때는 ① 기사 또는 주최 측 공식 안내로 `startDate`·`endDate`·`venue` 확인,
> ② 주소·좌표는 확인된 값만(모르면 `lat`/`lng`는 `null`), ③ `officialUrl`은 확인에 쓴 기사·공식 안내 링크를 적습니다.

### 자동 검증 파이프라인 (`뉴스 검증(자동)`)

매일 07:00 KST 무인 갱신은 `collect_popup_rss.py`(후보 수집) → `enrich_rss_gemini.py --merge-events`(검증·병합) 순서로 돕니다.

1. 후보(`docs/popup_candidates.json` — `popup`·`fanmeeting`·`star_event`) 중 **아직 판정 안 한 새 기사**를 `articleCount` 높은 순 → 최신순으로 1회 최대 **20건**만 골라 처리합니다(무료 티어 RPM 보호). 검색어는 25개 — `popup` 5 · `fanmeeting` 8(팬미팅·팬콘·하이터치, 티켓 오픈·예매) · `expo` 2 · `star_event` 10(영화 무대인사·무대인사 확정·관객과의 대화 GV·GV 시사회·쇼케이스 개최·팬사인회·북토크·토크쇼·제작발표회). `fanmeeting`·`star_event`는 일본·중화권·동남아·북미·유럽·아시아 투어와 `日`(일본) 표현, 이미 끝난 행사 후기(성료·폐막·종료), 취소·불참, 비공식 목격담·사생활·열애설을 거르고 같은 행사 기사는 `articleCount` 로 묶습니다.
2. Google News 리다이렉트 링크를 언론사 원문 URL로 풀고(batchexecute `Fbv4je`) 기사 본문을 발췌합니다. 본문을 못 불러오면 제목·언론사·발행일만으로 판정하되 모델이 고신뢰를 주지 않게 안내합니다.
3. Gemini REST (`generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`, `responseMimeType: application/json` + `responseSchema`)로 JSON 판정을 받습니다. 사용 모델은 자동 확인(무료 티어에서 실제로 200을 주는 flash 모델)하고 `docs/auto_rss_cache.json`의 `model`에 기록합니다(2027-01-02 실측: `gemini-3.5-flash-lite`).
4. **강제 안전 게이트** — `isRealEvent=true` + `isDomesticKorea=true` + `confidence="high"` + 유효한 `YYYY-MM-DD`(오늘 ≤ endDate, startDate ≤ endDate) + 구체적 `venue`(서울·미정·온라인·해외·지역 목록·전국 등 모호값 제외) + 행사명 존재. 하나라도 어기면 탈락을 캐시에 남깁니다.
   - **스타 다중 극장/도시 허용(2027-01-02 확장)**: `star_event`(무대인사·GV·시사회 등) 유형에 한해, 여러 극장·도시가 기사에 함께 나오면 `venue` 에는 기사에 먼저 나온 **대표 극장 1곳**(예: `메가박스 고양스타필드`)만 두고, 극장 이름 없이 도시만 나열된 경우에는 **대표 도시 1곳**(예: `서울`)을 둡니다. 대표 장소가 기사 본문에 실제로 있을 때만 통과(지어내기 0%)하고, 기사에 언급된 **전체 극장·도시·일정은 `description`** 에 남깁니다(빠지면 게이트가 전체 목록을 덧붙임). `전국 주요 극장`·`전국`·`각 지역`·`미정`·`온라인`·`해외`·빈 값은 `star_event` 도 계속 탈락이며, `fanmeeting` 등 다른 유형은 기존처럼 여러 지역 나열을 탈락시킵니다.
5. 통과분만 `docs/auto_rss_events.json`에 씩니다. `id`는 `rss-<sha1(링크)[:10]>` 고정, 만료(`endDate < 오늘`)된 건 자동 정리, 같은 행사 중복 기사·이미 다른 출처에 있는 행사는 합칩니다.
6. 좌표는 `venue`+`region`으로 보강합니다 — 내장 주요 장소 사전(더현대 서울·더현대 대구·성수·잠실·코엑스·용산 아이파크몰·현대백화점 판교점·롯데시네마 노원·롯데시네마 광복·스타필드 하남·마곡 원그로브 등) → Nominatim(`User-Agent: EventsNowGeocoder/1.0`, 1초 간격, 캐시) → 시·도 중심 좌표. (사전 매칭은 region 이 다르면 다른 매장으로 오인하지 않습니다.)
7. 상세 필드 — 같은 응답에서 **출연진(`cast`)·소개(`description`)·가격(`price`)·운영시간(`hours`)** 도 받아, `price`→`priceText`/`isFree`, `hours`→`timeText`, `cast`/`description` 그대로 넣습니다. 다만 **기사 본문과 대조해 본문에 없는 값은 버립니다**(`sanitize_extras` — 가격·시간·출연자 이름이 본문에 실제로 있어야 통과, 지어내기 0%).
8. 대표 사진 — 기사 원문의 `og:image`(https, 로고·기본 썸네일 제외)를 `imageUrl`로 저장합니다.
9. 같은 실행에서 `--merge-events`가 `docs/events.json`에 바로 병합해 그날 아침부터 `팝업`/`스타` 탭에 보입니다. `collect.py`도 다음 날 `docs/auto_rss_events.json`의 `endDate >= 오늘` 항목을 계속 합칩니다.
10. `--reverify` 는 이미 통과한 항목을 캐시에 적힌 후보 정보로 다시 검증합니다(프롬프트·스키마를 바꿈 뒤 1회). 재검증에서 더 좁은 날짜가 나오면 기사가 밝힌 넓은 기간(이전 판정)을 유지합니다. `--requeue-rejected [KIND ...]`(기본 `star_event`·`fanmeeting`)는 탈락 캐시 항목을 후보로 되살려 다시 검증하고, `--prefer-star` 는 스타 후보를 먼저 최신 기사 순으로 고릅니다.
11. `docs/auto_rss_cache.json`에 `link`(추적 파라미터 `?oc=` 제거) 기준 성공/탈락 판정을 기록해 이미 본 기사는 다시 부르지 않습니다(멱등·무료 호출 절약). `GEMINI_API_KEY`가 없으면 조용히 경고 후 `exit 0` — 본 `events.json` 갱신을 절대 깨지 않습니다.
12. 같은 행사 중복 판정(`dedupe_auto_events`)의 일반 낱말에 `극장판`·`영화`·`개봉`·`시사회`·`gv`·`팬콘`·`하이터치`·`북토크`·`토크쇼`를 포함해, 서로 다른 영화의 다중 극장 무대인사가 대표 극장이 겹친다는 이유만으로 합쳐지지 않게 했습니다.

## `events.json` 구조

```jsonc
{
  "updatedAt": "2027-01-02T08:33:00+09:00",   // 마지막 갱신 시각 (KST)
  "totalCount": 418,
  "sources": { "서울시": 186, "TourAPI": 37, "팝업큐레이션": 30, "KOPIS": 127, "COEX": 27, "KINTEX": 4, "뉴스 검증(자동)": 7 },
  "sourceCollected": { "TourAPI": 37, "KOPIS": 127, "서울시": 189, "KINTEX": 5, "COEX": 27, "팝업큐레이션": 30, "뉴스 검증(자동)": 7 },
  "categories": { "공연": 173, "전시": 100, "문화행사": 44, "축제": 39, "팝업": 34, "박람회": 25, "스타": 3 },
  "window": { "start": "2027-01-01", "end": "2027-03-31" },
  "events": [
    {
      "id": "popup-chiikawa-clinic",            // 행사별 고유 ID (출처-접미사)
      "title": "치이카와 클리닉 팝업스토어",
      "category": "팝업",                        // 팝업 | 스타 | 전시 | 공연 | 축제 | 박람회 | 문화행사 (칩 순서)
      "region": "서울",
      "venue": "더현대 서울 5층 웨이브서울",
      "address": "서울특별시 영등포구 여의대로 108",
      "startDate": "2026-11-27", "endDate": "2027-01-10",
      "priceText": "무료", "isFree": true,        // isFree: true | false | null(모름)
      "imageUrl": "",                             // 공식 대표 이미지 (없으면 빈 문자열 → 앱은 컬러 썸네일)
      "officialUrl": "https://...",               // 공식/기사 URL
      "source": "팝업큐레이션",
      "lat": 37.5258352, "lng": 126.9283528,      // 모르면 null
      "timeText": "월~목 10:30~20:00 ...",        // 있을 때만
      "targetText": "누구나",                     // 관람연령·이용대상
      "runtime": "1시간 30분",                    // KOPIS prfruntime / TourAPI 소요시간
      "cast": "홍길동, 김철수",                  // 출연진 (KOPIS prfcast 등)
      "crew": "연출 이영희",                     // 제작진 (KOPIS prfcrew)
      "organizer": "주최·기획",
      "contact": "02-1234-5678",                 // 문의 전화
      "program": "1부 ...",                      // TourAPI program
      "description": "상세 소개 (줄바꿈 유지)",     // KOPIS sty / TourAPI overview / 서울시 상세보기
      "parking": true,                           // 주차 가능 여부 true | false (명시 없으면 키 없음)
      "parkingText": "주차 가능 (유료)",          // 주차 안내 문구(원천 표기 또는 본문 발췌)
      "subway": "3호선 경복궁 ...",              // 서울시 지하철
      "bookingText": "인터파크 예매",           // TourAPI bookingplace
      "note": "..."                               // 있을 때만 (팝업 큐레이션 메모)
    }
  ]
}
```

- 상세 필드(`cast`·`crew`·`runtime`·`targetText`·`timeText`·`organizer`·`contact`·`description`·`program`·`subway`·`bookingText`·`parking`·`parkingText`)는 **원본에 값이 있을 때만** 들어갑니다(없으면 키 자체가 없음). 지어낸 값은 없습니다.
- 주차: KOPIS 공연장 시설정보(`parkinglot` Y/N), KINTEX·COEX(주차장 있음·유료)는 원천에 명시된 값이고, 서울시·TourAPI·팝업은 상세 본문에 `주차` 안내가 적혀 있을 때만 그 구절을 발췌합니다(`enrich_details.py`의 `text_parking`·`kopis_facility_parking`).

- 중복 제거: ① `(제목(숫자·기호 제거), 시작일)`이 같거나 ② 시작·종료일·지역이 같고 제목이 한쪽을 포함(4자 이상)·장소도 같은 권역(포함 또는 공통 접두 3자 이상)이면 중복으로 보고 우선순위 `팝업큐레이션 > 뉴스 검증(자동) > TourAPI > KOPIS > 서울시 > KINTEX > COEX` 한 건만 남깁니다(버린 쪽에만 있던 상세 필드는 남긴 쪽에 보강). `뉴스 검증(자동)`은 `apply_star_category`가 분류를 덮어쓰지 않습니다(Gemini 판정 유지).
- 스타 분류: 제목·장르에 `팬미팅`·`무대인사`·`팬사인회`·`쇼케이스`·`포토월`·`제작발표회`가 들어간 국내 공식 홍보 일정은 `collect.py`의 `apply_star_category`가 `category: "스타"`로 분류합니다. `뮤지컬 쇼케이스`·`온 에어/온 플로어 쇼케이스` 같은 공연 쇼케이스 오탐과 일본·도쿄·대만·베이징·북미·중남미·유럽·아시아 투어 등 해외 일정은 제외합니다(2027-01-02 기준 기존 411건 중 재분류 0건 — 유일한 키워드 매칭이 KOPIS 공연 `온 에어/온 플로어 쇼케이스`(장르 복합)라 오탐으로 제외).
- 날짜 창(`window`) 안의 행사만 담습니다. 이번 창은 `2027-01-01 ~ 2027-03-31` (새 분기가 시작되면 `collect.py`의 `WINDOW_START`/`WINDOW_END`를 바꿉니다).

## 스크립트

| 파일 | 역할 |
| --- | --- |
| `collect.py` | 6개 출처 수집 → 중복 제거 → `docs/events.json` (수집하며 상세 필드도 채움) |
| `enrich_details.py` | 캐시(`raw/`)에서 상세 필드 보강·집계 (KOPIS·서울시·TourAPI) |
| `enrich_images.py` | 서울시·KINTEX 대표 이미지 보강, 상대경로·배경이미지 같은 비-행사 이미지는 비움 |
| `enrich_addresses.py` | TourAPI·KOPIS·서울시 상세에서 도로명 주소·좌표 보강 |
| `popup_curated.json` | 팝업스토어 수동 큐레이션 목록 |
| `collect_popup_rss.py` | Google News RSS 후보 수집 → `docs/popup_candidates.json` (팝업·팬미팅·aT센터·공식 홍보 일정 후보만; `fanmeeting`·`star_event`는 일본·도쿄·대만·마카오·베이징·중국·북미·중남미·유럽·아시아 투어 등 해외 일정 제외, `events.json` 미변경) |
| `enrich_rss_gemini.py` | RSS 후보 기사를 무료 Gemini API로 무인 검증 → `docs/auto_rss_events.json` · `docs/auto_rss_cache.json` (`--merge-events` 면 `docs/events.json` 에 바로 병합) |

원본 응답 캐시는 `raw/`에만 쓰고 커밋하지 않습니다(`.gitignore`).

## 안전장치

- `DATA_GO_KR_API_KEY` · `KOPIS_API_KEY` · `GEMINI_API_KEY` 는 GitHub Repository Secret 으로만 보관하며 코드·로그·파일 어디에도 남기지 않습니다(스크립트는 환경변수로만 읽음).
- `raw/` 캐시와 `tmp/`는 저장소에 올리지 않습니다.

## 직접 실행

```bash
pip install -r requirements.txt
DATA_GO_KR_API_KEY=... KOPIS_API_KEY=... \
  EVENTS_OUT=docs/events.json EVENTS_JSON=docs/events.json \
  bash -c 'python3 collect.py && python3 enrich_details.py && python3 enrich_images.py && python3 enrich_addresses.py'
```

`EVENTS_OUT`/`EVENTS_JSON`을 주지 않으면 기본값(`docs/events.json` 기준 상대경로)으로 동작합니다.

```bash
# RSS 후보 자동 검증 (무료 Gemini) — 새 후보 최대 20건, 이미 본 기사는 캐시로 건넌다
GEMINI_API_KEY=... python3 enrich_rss_gemini.py --limit 10
# 검증 결과를 docs/events.json 에 바로 병합
GEMINI_API_KEY=... python3 enrich_rss_gemini.py --merge-events
# 이미 통과한 항목을 새 프롬프트·새 스키마로 다시 뽑기(출연진·소개·가격·시간·og:image 보강 등)
GEMINI_API_KEY=... python3 enrich_rss_gemini.py --reverify --limit 15 --merge-events
# 탈락했던 스타 항목(다중 극장 무대인사 등)을 되살려 최신 스타 후보 우선으로 다시 검증
GEMINI_API_KEY=... python3 enrich_rss_gemini.py --requeue-rejected star_event --prefer-star --limit 20 --merge-events
```

## 상세 필드 채움 현황 (2027-01-01 기준)

| 출처 | 건수 | 시간 | 대상/연령 | 러닝타임 | 출연진 | 제작진 | 주최/기획 | 문의 | 소개 | 기타 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| KOPIS | 127 | 127 | 127 | 120 | 74 | 44 | 114 | – | 9 | 분야 127 |
| 서울시 | 186 | 186 | 186 | – | 2 | – | 5 | 185 | 186 | 지하철 170 |
| TourAPI | 37 | 37 | 9 | – | – | – | 37 | 37 | 37 | 프로그램 36 · 지하철 2 |
| 팝업큐레이션 | 30 | 8 | – | – | – | – | – | – | 8 | – |
| KINTEX | 4 | – | – | – | – | – | 3 | – | – | – |
| COEX | 27 | – | – | – | – | – | – | – | – | – |

합계(411건): 시간 358 · 대상/연령 322 · 러닝타임 120 · 출연진 76 · 제작진 44 · 주최/기획 159 · 문의 222 · 소개 240 · 프로그램 36 · 지하철 172.

## 한계

- `뉴스 검증(자동)`은 보수적입니다(지어내기 0% 게이트: `confidence="high"` + 구체적 장소 + 확정 날짜만 통과). 여러 극장에서 열리는 스타(무대인사·GV·시사회 등) 일정은 2027-01-02부터 대표 극장 1곳(또는 대표 도시)으로 통과하고 전체 극장·일정은 `description` 에 담습니다(좌표·지도 핀은 그 대표 장소 기준). 팬미팅 등 다른 유형의 다중 지역 나열·모음 기사·기간 미정 행사는 계속 탈락합니다. 하루 최대 20건 새 후보만 처리하므로 후보가 많으면 며칠에 걸쳐 따라잡습니다.
- 팝업스토어(`팝업큐레이션`)는 자동 갱신이 아닙니다. `popup_curated.json`의 `updatedAt` 이후 새 팝업·기간 변경은 사람이 반영해야 합니다. 기간이 지난 팝업은 `collect.py`가 날짜 창 기준으로 자동 제외합니다.
- 팝업 대표 사진(`imageUrl`): `enrich_popup_images.py`가 각 항목의 `officialUrl` 기사에서 `og:image`/`twitter:image`를 뽑아 **https + 실제 내려받아 HTTP 200 + 이미지 시그니처(200B~4MB)** 를 확인한 것만 `popup_curated.json`(웹·미니앱 사본)과 `docs/events.json`에 채웁니다(30건 중 28건 확보, 인스타그램 2건은 로그인 벽이라 우회하지 않고 빈 값 유지 — 빈 값은 상세 시트에서 컴팩트 배너로 보입니다). 언론사 썸네일(`…/news/thumbnail/…_v150.jpg`)은 같은 사진의 원본(`…/news/photo/….jpg|png`)이 200이면 원본을 씁니다. 미니앱 이미지 중계 화이트리스트는 `work/event-app-api-4sources/build_image_map.py`의 `ALLOWED_HOSTS`.
- KOPIS는 1~3월 전체가 아니라 장르별 균등 샘플만 담습니다(상한 `KOPIS_QUOTA`: 대중음악 100 · 뮤지컬 30 · 클래식 25 · 연극 20 · 서커스/마술 12 · 국악 10 · 무용 6 · 복합 4). 2027-01-02 기준 적재분은 대중음악 상한 상향 전 데이터라 127건(대중음악 45건)이며, 다음 자동 갱신 때부터 대중음악이 최대 100건으로 늘어납니다.
- 서울 열린데이터광장 OpenAPI(`openapi.seoul.go.kr:8088`)는 http 전용이라 쓰지 않고, 같은 원천 데이터를 주는 서울문화포털(HTTPS)을 씁니다.
- COEX·KINTEX·일부 팝업은 공식 페이지에 요금이 없어 `priceText="요금 정보 없음"`, `isFree=null`입니다.
