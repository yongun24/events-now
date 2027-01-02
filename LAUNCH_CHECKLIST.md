# 지금 행사 — 출시 체크리스트 (Google Play · 앱인토스)

> 한 장 요약. 앱 이름 **지금 행사** · 웹 <https://yongun24.github.io/events-now/> · 문의 `yongun2437@gmail.com`
> 개인정보처리방침 <https://yongun24.github.io/events-now/privacy.html> · 이용약관 <https://yongun24.github.io/events-now/terms.html>
> 최종 갱신 2027-01-02

---

## 1. Google Play Data safety 답안 요약

앱이 실제로 하는 일(회원가입·로그인 없음, 로컬 저장만, 위치는 버튼을 눌렀을 때만 기기에서 1회 처리)과 1:1로 맞춘 답안입니다.

| 질문 | 답 | 근거 |
| --- | --- | --- |
| 앱이 사용자 데이터를 수집하거나 공유하나요? | **아니요 (수집·공유하는 데이터 없음)** | 서버 없음. `events.json`(GitHub Pages)만 내려받고, 개인 식별 정보를 받지 않음 |
| 수집하는 데이터 유형 (위치·개인정보·금융·메시지·사진·연락처·ID 등) | **모두 선택 안 함** | 이름·이메일·전화번호·주소·계정 ID·기기 ID 수집 0건 |
| 위치 | **수집 안 함** — 앱 내 기능에서만 기기에서 일회성 처리 | ‘내 주변 → 현재 위치 사용하기’를 눌렀을 때만 1회 `getCurrentPosition` 요청, 거리 계산에만 사용, 서버 전송·저장 없음. 페이지 열 때 자동 요청 없음 |
| 데이터 공유(제3자 제공) | **없음** | 판매·대여·제공 없음. 주소 검색어만 OpenStreetMap Nominatim으로 전송(개인정보 아님) |
| 보안 (전송 중 암호화 등) | **해당 없음** (수집 데이터 없음) | HTTPS 정적 페이지 |
| 데이터 삭제 요청 | **계정 없음 → 서버에 지울 데이터 없음** | 기기 안 저장값(찜·스탬프·관심사·등록 위치)은 앱 데이터/브라우저 사이트 데이터 삭제로 즉시 삭제 |
| 앱에 광고가 포함되어 있나요? | **아니요 (현재 광고 없음)** | `AD` 배지는 `sponsored: true` 항목에만 표시(현재 지정 항목 0건). 추후 광고 도입 시 Data safety·방침 갱신 |
| 앱 내 구매 | 없음 (현재 무료, 광고 제거 유료 옵션은 미도입) | — |
| 만 14세 미만 아동 대상 | 아니요 | 개인정보 자체를 수집하지 않음 |

> 앱 권한: 위치(선택, ‘내 주변’에서 탭할 때만). 알림·카메라·마이크·연락처 권한 없음.

---

## 2. 스토어 제출용 문구

### 짧은 설명 (80자, 55자)
```
전시·박람회·축제·공연·팝업·스타 일정을 한눈에! 지금 열리는 행사를 기간·장소·지도로 찾아보세요.
```

### 긴 설명 (1문단)
```
지금 행사는 전국에서 열리는 전시·박람회·축제·공연·팝업스토어·스타 일정(팬미팅·무대인사·시사회 등)을 한곳에 모아 보여 주는 무료 행사 정보 앱입니다. 오늘 기준으로 지금 볼 수 있는 행사만 기간·장소·요금과 함께 보여 주고, 월간 캘린더 날짜 필터, 내 주변(현재 위치·주소 검색) 거리순 찾기, 목록·지도 보기 전환, 행사별 포스터와 상세 정보(출연진·시간·주차·문의)를 제공합니다. 마음에 드는 행사는 하트로 저장하고 구글 캘린더·아이폰 캘린더(.ics)에 바로 담을 수 있으며, 다녀온 행사는 스탬프 카드로 모아 공유할 수 있습니다. 관심 주제·키워드·지역을 저장해 두면 ‘내 관심사’ 필터로 맞는 행사만 골라 볼 수 있습니다. 한국관광공사 TourAPI, KOPIS, 서울시, KINTEX, COEX 등 공개 데이터를 매일 갱신합니다.
```

### 키워드
```
전시, 박람회, 축제, 공연, 팝업스토어, 팝업, K-pop, 콘서트, 팬미팅, 무대인사, 시사회, 가볼만한곳, 나들이, 주말, 데이트, 아이랑
```

### 자산 경로 (저장소 `yongun24/events-now` · `main` → `docs/`)
| 용도 | 경로 | 크기 |
| --- | --- | --- |
| 앱 아이콘 512×512 (Play 스토어 등록용 원본) | `docs/assets/icon-512.png` | 512×512 PNG |
| 앱 아이콘 192×192 (PWA 매니페스트) | `docs/assets/icon-192.png` | 192×192 PNG |
| 공유·피처 이미지 (1200×630) | `docs/assets/og-image.png` | 1200×630 PNG |
| 애플 터치 아이콘 | `docs/assets/apple-touch-icon.png` | 180×180 PNG |
| 파비콘 | `docs/assets/favicon-32.png` | 32×32 PNG |
| 타이틀줄 브랜드 마크 | `docs/assets/brand-mark.png` | 64×64 PNG |
| 개인정보처리방침 (Play 필수 URL) | `docs/privacy.html` → <https://yongun24.github.io/events-now/privacy.html> | 라이브 200 |
| 이용약관 | `docs/terms.html` → <https://yongun24.github.io/events-now/terms.html> | 라이브 200 |
| 웹/PWA 진입점 | `docs/index.html` → <https://yongun24.github.io/events-now/> | 라이브 200 |
| 매니페스트 | `docs/manifest.webmanifest` | — |

> Play 콘솔: 스토어 등록정보 → 개인정보처리방침 URL에 위 `privacy.html` 주소를 넣습니다. 앱 안(목록·공유 랜딩 푸터)에도 `개인정보처리방침 · 이용약관` 링크가 있고, 피클 미니앱은 같은 내용을 푸터의 `개인정보처리방침 · 이용약관` 버튼 → 안내 시트로 보여 줍니다(외부 링크 없이 페이지 안에서 표시).

---

## 3. 실제 출시 직전 수동 입력 3곳

출시 커밋 직전에 아래 세 값만 바꿉니다. 셋 다 `work/events-now/docs/index.html` 안의 한 줄 상수입니다(미니앱은 `work/event-app-api-4sources/index.template.html`의 `PLATFORM_DEFAULT` 한 줄).

- [ ] **① `STORE_URLS`** — `docs/index.html`
  ```js
  const STORE_URLS = {
    googlePlay: '', // ← 'https://play.google.com/store/apps/details?id=<패키지명>'
    toss: ''        // ← 앱인토스 미니앱 주소 (예: 'https://toss.im/...')
  };
  ```
  채우면 설치 배너 버튼이 `설치 준비중` → `앱 열기`로 바뀌며 Android는 `googlePlay`, 그 외는 `toss`로 연결됩니다. 비워 두면 `출시 준비 중` 토스트.

- [ ] **② `GA_MEASUREMENT_ID`** — `docs/index.html`
  ```js
  const GA_MEASUREMENT_ID = ''; // ← 'G-XXXXXXXXXX' (비공개 방문 통계를 켤 때만)
  ```
  빈 값이면 `gtag.js`를 아예 불러오지 않습니다(쿠키·트래킹 0건). 값을 넣으면 첫 로드에서 `https://www.googletagmanager.com/gtag/js?id=…` 로드 + 기본 `page_view` 1건이 자동 전송됩니다. 넣은 뒤에는 `privacy.html` 5번 항목(방문 통계)도 함께 고칩니다.

- [ ] **③ `PLATFORM_DEFAULT`** — `docs/index.html`(`'web'`) · `index.template.html`(`'pickle'`)
  ```js
  const PLATFORM_DEFAULT = 'web'; // 'web' | 'play' | 'toss' (미니앱 템플릿 기본은 'pickle')
  ```
  `'toss'`면 푸시 알림 스위치·안드로이드 출시 안내를 숨기고 **`내 관심 분야 저장`**(내 관심사 필터용 주제·키워드·지역 저장)으로 문구가 바뀝니다. `'web' | 'play' | 'pickle'`이면 기존 관심 분야 알림 설정 UI 그대로입니다.
  웹은 배포 없이 주소에 `?platform=toss` / `?platform=play`를 붙여 전환 확인도 됩니다. 미니앱(앱인토스용)을 만들 때는 템플릿의 한 줄을 `'toss'`로 바꿔 빌드·업로드합니다.

- [ ] (확인) 출시 커밋 후 `python3 test_web.py` · `python3 test_app.py` 모두 통과, 라이브 `index.html`·`privacy.html`·`terms.html` HTTP 200.

---

## 4. P0-2 — 미니앱 데이터 동기화 안내 (현재는 로컬 수동 빌드)

무인 자동 갱신은 웹(`docs/events.json`)까지만 닿습니다. **미니앱(`e45e8f52-d1a2-4c15-b940-483a91664ffe`) 안에는 데이터가 인라인**되어 있어, 갱신된 `events.json`을 넣으려면 아래를 손으로 한 번 돌립니다. **정기 액션 등록은 하지 않았습니다**(추후 자동화 후보).

```bash
cd /workspace
# 1) 웹이 매일 07:00 KST에 갱신해 둔 events.json을 미니앱 폴더로 복사
cp work/events-now/docs/events.json mini-apps/events-now/events.json
# 2) 이미지 중계 화이트리스트(image_map.py)와 페이지(index.html)를 다시 빌드
cd work/event-app-api-4sources
python3 build_image_map.py
python3 build_app.py
python3 test_app.py
# 3) 최신 seen 확인 후 업로드 (index.html 의존 파일: index.html·app.py·image_map.py·events.json)
cd /workspace
mini-app list          # e45e8f52-… 의 seen 값 확인
mini-app update e45e8f52-d1a2-4c15-b940-483a91664ffe --file mini-apps/events-now/index.html --seen <seen>
```

- 지금 상태(2027-01-02): 로컬 수동 빌드. 정기 실행(매일 07:20 KST 등) 등록은 **하지 않음**.
- 추후 자동화 메모: ① 위 명령을 한 파일로 묶은 `sync_miniapp.sh`를 로컬 정기 실행으로 매일 07:20 KST에 돌리거나, ② 워크플로에서 `mini-app update`를 호출(CLI 인증이 GitHub Actions에 없어 현재 불가)하거나, ③ 미니앱이 GitHub Pages의 `events.json`을 직접 fetch하도록 전환(웹뷰 네트워크 허용 여부 확인 필요). ①이 가장 안전합니다.
- `mini-app update`를 돌려도 `localStorage`에 저장된 사용자 값(찜·스탬프·관심사·등록 위치)은 그대로 유지됩니다.
- 데이터 갱신 없이 코드만 바꿀 때는 2)~3)만 돌리면 됩니다(① 생략).
