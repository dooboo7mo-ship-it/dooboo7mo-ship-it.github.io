# 생활과 패밀리카 노트

40대 직장인·가족 생활·자동차·가전 정보관. GitHub Pages(`https://moreinfolab.kr`, 저장소 `dooboo7mo-ship-it/dooboo7mo-ship-it.github.io`)로
운영하는 정적 블로그입니다. 서버·데이터베이스·외부 스크립트 없이 **생성기 + 마크다운**만으로 돌아갑니다.

## 글 추가하는 방법 (3단계)

1. `_src/posts/` 에 마크다운 파일을 만듭니다. 파일명 규칙: `YYYY-MM-DD-슬러그.md`
2. 파일 맨 위에 아래 형식의 머리말(front matter)을 넣고 본문을 씁니다.
3. `python3 build.py` 실행 → `git add -A && git commit -m "글: 제목" && git push` 하면 1~2분 뒤 사이트에 반영됩니다.

```markdown
---
title: 글 제목 (검색에 노출될 제목)
slug: url-slug                 # /posts/url-slug.html
date: 2026-12-12
updated: 2026-12-12
description: 검색 결과에 나올 80~150자 요약
image: /assets/images/파일명.jpg   # 16:9, 1200x675 권장
image_alt: 이미지 설명 (접근성·SEO)
tags: [태그1, 태그2]
faq:
  - q: 자주 묻는 질문
    a: 한 줄 답변 (FAQ 구조화 데이터로도 사용)
---

## 질문형 소제목

본문. **굵게**, [링크](https://...), 표, 목록, `코드`를 쓸 수 있습니다.

| 항목 | 값 |
| --- | --- |
| 예시 | 12.4V |

- [ ] 체크리스트 항목 (☐로 렌더링)
- [x] 완료 항목 (☑로 렌더링)
```

> 본문의 `## 자주 묻는 질문(FAQ)` 절과 FAQPage 구조화 데이터는 머리말의 `faq:` 값으로 자동 생성됩니다.
> 본문에 같은 FAQ를 손으로 또 쓰지 마세요.

## 구성 파일

| 경로 | 설명 |
| --- | --- |
| `build.py` | 생성기. 사이트 설정(SITE), 머리말 해석, 마크다운 변환, HTML·sitemap·rss 생성 |
| `_src/posts/*.md` | 글 원본 |
| `_src/pages/*.md` | 고정 페이지(about, contact, privacy, disclaimer). `slug`가 파일명이 됨 |
| `assets/css/style.css` | 반응형 스타일(외부 라이브러리 없음) |
| `assets/images/` | 글 이미지, `og-default.jpg`, `apple-touch-icon.png` |
| `assets/favicon.svg` | 사이트 아이콘 |

## 생성물

`index.html`, `posts.html`, `posts/<slug>.html`, `about.html`, `contact.html`, `privacy.html`,
`disclaimer.html`, `sitemap.xml`, `robots.txt`, `rss.xml`, `.nojekyll`
(`ads.txt`는 애드센스 게시자 ID를 `SITE["adsense_client"]`에 넣었을 때만 생성됩니다)

## 애드센스 켜는 방법

`build.py` 맨 위 `SITE`에서 두 곳을 채우면 광고 코드가 자동 삽입됩니다.

```python
"adsense_client": "ca-pub-1234567890123456",
"adsense_slots": {"top": "1234567890", "mid": "2345678901", "bottom": "3456789012"},
```

자리(슬롯)는 글 상단·본문 중간·본문 하단 3곳이며, 채우지 않으면 `hidden` 상태로 출력되지 않습니다.
`adsense_client`를 채우고 빌드하면 `ads.txt`에 애드센스가 안내하는 한 줄(`google.com, pub-..., DIRECT, f08c47fec0942fa0`)이 자동 생성됩니다. 승인 전(값이 비어 있을 때)에는 레코드 없는 `ads.txt`를 배포하지 않습니다.

## 확인 명령

```bash
python3 build.py --clean      # 생성물 지우고 재생성
python3 -m http.server 8000   # 로컬 미리보기 (http://localhost:8000)
```

도메인을 연결하면 `build.py`의 `SITE["url"]`만 새 주소로 바꾸고 다시 빌드하면 됩니다
(canonical·sitemap·rss·OG 주소가 모두 여기서 나옵니다).
