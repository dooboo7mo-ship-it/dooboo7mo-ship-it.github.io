#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
생활과 패밀리카 노트 — 정적 블로그 생성기 (GitHub Pages 배포용)

사용법
  python3 build.py          # _src/ 내용으로 사이트 전체 생성
  python3 build.py --clean  # 생성물을 지우고 다시 생성

구조
  _src/posts/*.md   글 (파일 맨 위 front matter + 본문 마크다운)
  _src/pages/*.md   고정 페이지 (about, contact, privacy ...)
  assets/           css, 이미지, 파비콘 (직접 관리)
  생성물            index.html, posts/*.html, about.html, contact.html,
                    privacy.html, disclaimer.html, posts.html, sitemap.xml,
                    robots.txt, rss.xml, ads.txt(애드센스 게시자 ID 입력 시)
"""
import html
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "_src"
POSTS_DIR = SRC / "posts"
PAGES_DIR = SRC / "pages"

SITE = {
    "name": "생활과 패밀리카 노트",
    "tagline": "40대 직장인·가족 생활·자동차·가전 정보관",
    "description": (
        "40대 직장인이 아이와 가족과 함께 사는 집에서 실제로 쓰는 자동차·가전·생활 정보를 "
        "공식 자료 기준으로 정리합니다. 겨울철 차량 관리, 패밀리카 유지비, 집안 가전 점검처럼 "
        "돈과 안전이 걸린 문제를 표와 체크리스트로 풀어 씁니다."
    ),
    "url": "https://moreinfolab.kr",  # 저장소·도메인이 바뀌면 여기만 수정
    "author": "생활과 패밀리카 노트 편집실",
    "email": "dooboo7mo@gmail.com",  # 문의·개인정보처리방침 담당 연락처
    "lang": "ko",
    "locale": "ko_KR",
    "og_image": "/assets/images/og-default.jpg",
    # 애드센스: 승인 후 아래 두 값을 채우면 광고 코드가 자동 삽입됩니다.
    "adsense_client": "ca-pub-6220378340656809",  # 2026-12-27 애드센스 사이트 소유권 확인·검토 요청용 (pub-6220378340656809)
    "adsense_slots": {"top": "", "mid": "", "bottom": ""},
    # 선택: 구글 애널리틱스(GA4) 측정 ID. 비워 두면 스크립트를 넣지 않습니다(속도 우선).
    "ga4": "",
    # Microsoft Clarity 프로젝트 ID (moreinfolab.kr). 비워 두면 스크립트를 넣지 않습니다.
    "clarity_id": "zv8w47v2pf",
    # 구글 서치콘솔 소유 확인: 메타태그 content 값과 인증 파일 이름
    "gsc_verification": "laQ5vLT5wUXf4g3AGI1ToZznUiIE_gjTJGajQG4w0U4",
    "gsc_file": "googleb181b422c60ae896.html",
    # 네이버 서치어드바이저 소유 확인: 메타태그 content 값
    "naver_verification": "e1909ce1120dcf4a98ac64d453510116542101c3",
}

NAV = [
    ("/", "홈"),
    ("/posts.html", "글 전체"),
    ("/tools.html", "계산기 모음"),
    ("/about.html", "블로그 소개"),
    ("/contact.html", "문의"),
    ("/privacy.html", "개인정보처리방침"),
    ("/disclaimer.html", "면책조항"),
]

POSTS_PER_PAGE = 20


# ---------------------------------------------------------------- front matter
def parse_front_matter(text: str):
    """아주 단순한 YAML 프런트매터 파서 (key: value / key: [a, b] / faq 블록)."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    raw = text[3:end].strip("\n")
    body = text[end + 4:].lstrip("\n")
    meta, key = {}, None
    for line in raw.split("\n"):
        if not line.strip():
            continue
        if re.match(r"^\s+-\s+", line) and key:  # 리스트 항목
            meta.setdefault(key, [])
            meta[key].append(line.strip()[2:].strip())
            continue
        if re.match(r"^\s+(q|a):", line) and key:  # faq 항목(q/a 줄)
            meta.setdefault(key, [])
            meta[key].append(line.strip())
            continue
        if ":" in line:
            key, _, value = line.partition(":")
            key, value = key.strip(), value.strip()
            if value.startswith("[") and value.endswith("]"):
                meta[key] = [v.strip() for v in value[1:-1].split(",") if v.strip()]
            elif value == "":
                meta[key] = []
            else:
                meta[key] = value
    # faq: "- q: ... / a: ..." 형태를 dict 리스트로 정리
    if "faq" in meta and isinstance(meta["faq"], list):
        items, cur = [], None
        for entry in meta["faq"]:
            if isinstance(entry, str) and entry.startswith("q:"):
                cur = {"q": entry[2:].strip(), "a": ""}
                items.append(cur)
            elif isinstance(entry, str) and entry.startswith("a:"):
                if cur is not None:
                    cur["a"] = entry[2:].strip()
            elif isinstance(entry, str) and entry:
                if cur is not None and cur["a"]:
                    cur["a"] += " " + entry
                elif cur is not None:
                    cur["a"] += entry
        meta["faq"] = items
    return meta, body


# ---------------------------------------------------------------- markdown
def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)",
                  r'<img src="\2" alt="\1" loading="lazy" decoding="async">', text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    return text


def md_to_html(md: str) -> str:
    lines = md.split("\n")
    out, i = [], 0
    list_stack = []  # (tag, indent)

    def close_lists(level=0):
        while len(list_stack) > level:
            out.append(f"</{list_stack.pop()[0]}>")

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # 표: | ... | 로 시작하고 다음 줄이 구분선
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|?\s*$", lines[i + 1].strip()):
            close_lists()
            header = [c.strip() for c in stripped.strip("|").split("|")]
            rows, j = [], i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append([c.strip() for c in lines[j].strip().strip("|").split("|")])
                j += 1
            out.append('<div class="table-wrap"><table>')
            out.append("<thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in header) + "</tr></thead><tbody>")
            for row in rows:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>")
            out.append("</tbody></table></div>")
            i = j
            continue

        if not stripped:
            close_lists()
            i += 1
            continue

        # 원시 HTML 블록 (callout 등) 은 그대로 통과
        if stripped.startswith("<"):
            close_lists()
            out.append(line)
            i += 1
            continue

        m = re.match(r"^(#{2,4})\s+(.*)$", stripped)
        if m:
            close_lists()
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue

        if stripped in ("---", "***"):
            close_lists()
            out.append("<hr>")
            i += 1
            continue

        # 목록
        m = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        if m:
            indent = len(m.group(1))
            if not list_stack or indent > list_stack[-1][1]:
                out.append("<ul>")
                list_stack.append(("ul", indent))
            item = m.group(2)
            if item.startswith("[ ] "):
                out.append(f'<li class="check">☐ {inline(item[4:])}</li>')
            elif re.match(r"^\[[xX]\] ", item):
                out.append(f'<li class="check">☑ {inline(item[4:])}</li>')
            else:
                out.append(f"<li>{inline(item)}</li>")
            i += 1
            continue
        m = re.match(r"^(\s*)(\d+)\.\s+(.*)$", line)
        if m:
            indent = len(m.group(1))
            if not list_stack or indent > list_stack[-1][1]:
                out.append("<ol>")
                list_stack.append(("ol", indent))
            out.append(f"<li>{inline(m.group(3))}</li>")
            i += 1
            continue
        close_lists()

        if stripped.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote><p>{inline(' '.join(quote))}</p></blockquote>")
            continue

        out.append(f"<p>{inline(stripped)}</p>")
        i += 1

    close_lists()
    return "\n".join(out)


# ---------------------------------------------------------------- helpers
def esc(s: str) -> str:
    return html.escape(s, quote=True)


def ko_date(d: str) -> str:
    try:
        dt = datetime.strptime(d, "%Y-%m-%d")
    except ValueError:
        return d
    return f"{dt.year}년 {dt.month}월 {dt.day}일"


def reading_minutes(text: str) -> int:
    # 한글은 분당 약 500자, 공백 제외 글자수 기준
    n = len(re.sub(r"\s", "", text))
    return max(1, round(n / 500))


def ad_slot(position: str) -> str:
    client = SITE["adsense_client"]
    slot = SITE["adsense_slots"].get(position, "")
    if client and slot:
        return (
            f'<div class="ad-slot"><ins class="adsbygoogle" style="display:block" '
            f'data-ad-client="{client}" data-ad-slot="{slot}" '
            f'data-ad-format="auto" data-full-width-responsive="true"></ins>'
            f'<script>(adsbygoogle = window.adsbygoogle || []).push({{}});</script></div>'
        )
    # 승인 전: 자리만 확보(화면에는 보이지 않음). 승인 후 위 값 채우면 자동 노출.
    return f'<!-- 애드센스 자리: {position} / build.py 의 SITE["adsense_client"], SITE["adsense_slots"]["{position}"] 채우면 활성화 -->\n<div class="ad-slot" data-ad-position="{position}" hidden></div>'


def analytics_head() -> str:
    if not SITE["ga4"]:
        return "<!-- GA4 사용 시 build.py 의 SITE[\"ga4\"] 에 측정 ID 입력 -->"
    return (
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={SITE["ga4"]}"></script>'
        f'<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}'
        f'gtag(\'js\',new Date());gtag(\'config\',\'{SITE["ga4"]}\');</script>'
    )


def adsense_head() -> str:
    client = SITE["adsense_client"]
    if not client:
        return ('<!-- 애드센스 승인 후 아래 한 줄의 주석을 풀고 ca-pub-... 값을 채우세요.\n'
                '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-XXXXXXXXXXXXXXXX" '
                'crossorigin="anonymous"></script> -->')
    return (
        f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={client}" '
        f'crossorigin="anonymous"></script>'
    )


def clarity_head() -> str:
    pid = SITE.get("clarity_id", "")
    if not pid:
        return "<!-- Clarity 사용 시 build.py 의 SITE[\"clarity_id\"] 에 프로젝트 ID 입력 -->"
    return (
        '<script type="text/javascript">'
        "(function(c,l,a,r,i,t,y){"
        "c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};"
        "t=l.createElement(r);t.async=1;t.src=\"https://www.clarity.ms/tag/\"+i;"
        "y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);"
        f"}})(window, document, \"clarity\", \"script\", \"{pid}\");"
        "</script>"
    )


def page_shell(*, title, description, canonical, content, og_type="website",
               og_image=None, extra_head="", body_class="", jsonld="", og_title=None,
               twitter_title=None):
    image = SITE["url"] + (og_image or SITE["og_image"])
    og_title = og_title or title
    twitter_title = twitter_title or og_title
    current = canonical.replace(SITE["url"], "")
    nav = "".join(
        f'<a href="{href}"' + (' aria-current="page"' if href == current else '') + f'>{esc(label)}</a>'
        for href, label in NAV
    )
    return f"""<!DOCTYPE html>
<html lang="{SITE['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="robots" content="index,follow,max-image-preview:large">
{('<meta name="google-site-verification" content="' + SITE["gsc_verification"] + '">') if SITE.get("gsc_verification") else ''}
{('<meta name="naver-site-verification" content="' + SITE["naver_verification"] + '">') if SITE.get("naver_verification") else ''}
<link rel="canonical" href="{canonical}">
<meta name="theme-color" content="#16697a">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/assets/images/apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="{esc(SITE['name'])} RSS" href="/rss.xml">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{esc(SITE['name'])}">
<meta property="og:locale" content="{SITE['locale']}">
<meta property="og:title" content="{esc(og_title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{image}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="675">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(twitter_title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{image}">
<link rel="stylesheet" href="/assets/css/style.css?v=20261227-cartax">
{adsense_head()}
{analytics_head()}
{clarity_head()}
{jsonld}
{extra_head}
</head>
<body class="{body_class}">
<a class="skip" href="#main">본문으로 바로가기</a>
<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="/">
      <img src="/assets/favicon.svg" alt="" width="30" height="30">
      <span class="brand-text"><strong>{esc(SITE['name'])}</strong><small>{esc(SITE['tagline'])}</small></span>
    </a>
    <nav class="site-nav" aria-label="주 메뉴">{nav}</nav>
  </div>
</header>
<main id="main">
{content}
</main>
<footer class="site-footer">
  <div class="wrap">
    <p class="footer-brand"><strong>{esc(SITE['name'])}</strong> — {esc(SITE['tagline'])}</p>
    <nav class="footer-nav" aria-label="바닥 메뉴">
      <a href="/">홈</a><a href="/posts.html">글 전체</a><a href="/tools.html">계산기 모음</a><a href="/about.html">블로그 소개</a>
      <a href="/contact.html">문의</a><a href="/privacy.html">개인정보처리방침</a><a href="/disclaimer.html">면책조항</a><a href="/rss.xml">RSS</a>
    </nav>
    <p class="footer-note">본 블로그의 글은 공식 자료와 제조사 안내를 확인해 정리한 정보이며, 차량·가전의 최종 판단은 차종별 취급설명서와 전문 정비사 확인을 우선하세요.</p>
    <p class="copy">© {datetime.now().year} {esc(SITE['name'])}. All rights reserved.</p>
  </div>
</footer>
<script src="/assets/js/calc-tools.js?v=20261219" defer></script>
</body>
</html>
"""


# ---------------------------------------------------------------- posts
def load_posts():
    posts = []
    for path in sorted(POSTS_DIR.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        slug = meta.get("slug") or path.stem
        posts.append({
            "slug": slug,
            "title": meta.get("title", slug),
            "date": meta.get("date", "2026-01-01"),
            "updated": meta.get("updated", meta.get("date", "2026-01-01")),
            "description": meta.get("description", ""),
            "image": meta.get("image", SITE["og_image"]),
            "image_alt": meta.get("image_alt", ""),
            "tags": meta.get("tags", []) if isinstance(meta.get("tags"), list) else [],
            "faq": meta.get("faq", []) if isinstance(meta.get("faq"), list) else [],
            "notice": meta.get("notice") or (
                f"이 글은 {ko_date(meta.get('date', '2026-01-01'))} 기준 공식 자료를 확인해 정리했습니다. "
                "상태와 조건은 개별 차이에 따라 달라질 수 있으니 최종 판단은 해당 제품의 취급설명서와 "
                "전문가 점검을 우선하세요."
            ),
            "body": body,
            "path": path,
            "minutes": reading_minutes(body),
            "url": f"/posts/{slug}.html",
        })
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


def faq_html(faq):
    if not faq:
        return ""
    items = "".join(
        f'<h3>{inline(f["q"])}</h3>\n<p>{inline(f["a"])}</p>\n' for f in faq if f.get("q")
    )
    return f'<h2 id="faq">자주 묻는 질문(FAQ)</h2>\n{items}'


def post_jsonld(post):
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BlogPosting",
                "headline": post["title"],
                "description": post["description"],
                "datePublished": post["date"] + "T09:00:00+09:00",
                "dateModified": post["updated"] + "T09:00:00+09:00",
                "inLanguage": "ko-KR",
                "author": {"@type": "Organization", "name": SITE["author"]},
                "publisher": {
                    "@type": "Organization",
                    "name": SITE["name"],
                    "logo": {"@type": "ImageObject", "url": SITE["url"] + "/assets/favicon.svg"},
                },
                "image": [SITE["url"] + post["image"]],
                "mainEntityOfPage": {"@type": "WebPage", "@id": SITE["url"] + post["url"]},
                "keywords": ", ".join(post["tags"]),
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE["url"] + "/"},
                    {"@type": "ListItem", "position": 2, "name": "글 전체", "item": SITE["url"] + "/posts.html"},
                    {"@type": "ListItem", "position": 3, "name": post["title"], "item": SITE["url"] + post["url"]},
                ],
            },
        ],
    }
    if post["faq"]:
        data["@graph"].append({
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": f["q"],
                 "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                for f in post["faq"] if f.get("q")
            ],
        })
    import json
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


def card(post, featured=False):
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in post["tags"])
    cls = "card card--featured" if featured else "card"
    return f"""<article class="{cls}">
  <a class="card-media" href="{post['url']}">
    <img src="{post['image']}" alt="{esc(post['image_alt'] or post['title'])}" loading="lazy" decoding="async" width="1200" height="675">
  </a>
  <div class="card-body">
    <div class="card-meta"><time datetime="{post['date']}">{ko_date(post['date'])}</time><span>·</span><span>약 {post['minutes']}분</span></div>
    <h2 class="card-title"><a href="{post['url']}">{esc(post['title'])}</a></h2>
    <p class="card-desc">{esc(post['description'])}</p>
    <div class="card-tags">{tags}</div>
  </div>
</article>"""


# ---------------------------------------------------------------- 크몽 판매 중 템플릿 연결
# 2026-12-19 라이브 확인(kmong.com/gig/<id>, HTTP 200·구매 버튼·판매중 표시)을 마친
# 판매중 6건만 등록한다. 승인 전 상품·추정 URL은 절대 넣지 않는다.
KMONG_PRODUCTS = {
    "elementary-bundle": {
        "url": "https://kmong.com/gig/911605",
        "name": "예비초등 숫자·한글·연산 3종 합본 워크북",
        "price": "오픈특가 5,000원",
        "summary": "숫자사고력·한글 낱말·덧셈뺄셈 연산을 7일씩 3권(37쪽 PDF)으로 묶은 인쇄용 워크북입니다.",
    },
    "elementary-numbers": {
        "url": "https://kmong.com/gig/911299",
        "name": "예비초등 숫자사고력 7일 완성 워크북 (만 6~7세)",
        "price": "5,000원",
        "summary": "만 6~7세 예비초등 자녀가 숫자 비교·패턴·수 감각을 7일 동안 차근차근 익히는 인쇄용 워크북 PDF입니다.",
    },
    "elementary-hangul": {
        "url": "https://kmong.com/gig/911486",
        "name": "예비초등 한글 낱말 7일 완성 워크북 (만 6~7세)",
        "price": "5,000원",
        "summary": "만 6~7세 예비초등 자녀가 낱말 읽기와 쓰기를 7일 동안 연습하는 인쇄용 워크북 PDF입니다.",
    },
    "elementary-math": {
        "url": "https://kmong.com/gig/911497",
        "name": "예비초등 덧셈뺄셈 연산 7일 완성 워크북 (만 6~7세)",
        "price": "5,000원",
        "summary": "만 6~7세 예비초등 자녀가 10 이내·20 이내 덧셈뺄셈을 7일 동안 익히는 인쇄용 워크북 PDF입니다.",
    },
    "budget-excel": {
        "url": "https://kmong.com/gig/911466",
        "name": "2026 가계부·교육비·연말정산 자동계산 엑셀",
        "price": "오픈특가 5,000원",
        "summary": "수입·지출 가계부와 교육비, 연말정산 공제를 한 파일에서 자동 합계로 관리하는 엑셀 템플릿입니다.",
    },
    "office-lead-kit": {
        "url": "https://kmong.com/gig/911682",
        "name": "직장인 팀장 간트차트·예산안·주간보고·회의록 세트",
        "price": "오픈특가 8,000원",
        "summary": "간트차트, 사업 예산안, 주간업무보고, 회의록 서식을 한 세트로 묶은 직장인 실무 문서 패키지입니다.",
    },
}

# 글(슬러그)별로 가장 자연스럽게 이어지는 판매중 상품 1개와 소개 문구.
KMONG_CTA = {
    "before-elementary-school-winter-desk-setup-2027": {
        "product": "elementary-bundle",
        "lead": "직접 표로 관리하고 싶으신 분을 위해, 초등 입학 전 겨울방학에 하루 7일씩 풀어 보는 예비초등 실전 워크북도 준비해 두었습니다.",
    },
    "boiler-heating-bill-settings-2026": {
        "product": "budget-excel",
        "lead": "줄인 난방비를 기록으로 이어 가고 싶으신 분을 위해, 매달 나가는 공과금과 생활비를 자동 합계로 관리하는 가계부 템플릿도 준비해 두었습니다.",
    },
    "winter-family-car-battery-tire-2026": {
        "product": "budget-excel",
        "lead": "정비비·보험료처럼 한 번에 나가는 차량 유지비를 기록으로 관리하고 싶으신 분을 위해, 항목별 자동 합계 가계부 템플릿도 준비해 두었습니다.",
    },
    "winter-humidity-humidifier-2026": {
        "product": "budget-excel",
        "lead": "가습기 소모품비·전기요금처럼 매달 조금씩 나가는 생활비를 비교해 보고 싶으신 분을 위해, 자동 합계 가계부 템플릿도 준비해 두었습니다.",
    },
    "winter-wiper-washer-defog-2026": {
        "product": "budget-excel",
        "lead": "와이퍼·워셔액 같은 차량 소모품비를 빠짐없이 챙기고 싶으신 분을 위해, 항목별로 기록하는 가계부 템플릿도 준비해 두었습니다.",
    },
    "water-meter-freeze-prevention-2026": {
        "product": "budget-excel",
        "lead": "수도요금처럼 계절마다 출렁이는 공과금을 한눈에 비교하고 싶으신 분을 위해, 자동 합계 가계부 템플릿도 준비해 두었습니다.",
    },
    "winter-car-heater-warmup-fuel-2026": {
        "product": "budget-excel",
        "lead": "겨울철 주유비·연료비를 아껴 기록하고 싶으신 분을 위해, 월별 지출을 자동 합계로 보여 주는 가계부 템플릿도 준비해 두었습니다.",
    },
    "auto-insurance-renewal-discounts-2026": {
        "product": "budget-excel",
        "lead": "보험료 할인액과 연말정산 공제를 함께 정리하고 싶으신 분을 위해, 가계부·교육비·연말정산 자동계산 엑셀 템플릿도 준비해 두었습니다.",
    },
    "electric-heater-power-bill-2026": {
        "product": "budget-excel",
        "lead": "늘어난 전기요금을 다음 달 가계부에 바로 반영하고 싶으신 분을 위해, 자동 합계 가계부 템플릿도 준비해 두었습니다.",
    },
    "sme-youth-tax-reduction-2026": {
        "product": "budget-excel",
        "lead": "경정청구로 돌려받은 세액과 연말정산 내역을 정리하고 싶으신 분을 위해, 가계부·교육비·연말정산 자동계산 엑셀 템플릿도 준비해 두었습니다.",
    },
    "ktx-vs-car-travel-cost-2026": {
        "product": "budget-excel",
        "lead": "가족 여행 경비를 항목별로 비교해 기록하고 싶으신 분을 위해, 자동 합계 가계부 템플릿도 준비해 두었습니다.",
    },
    "winter-condensation-dehumidifier-2026": {
        "product": "budget-excel",
        "lead": "제습기 전기요금까지 매달 생활비로 정리하고 싶으신 분을 위해, 자동 합계 가계부 템플릿도 준비해 두었습니다.",
    },
}


def pick_kmong_cta(post):
    """글 슬러그 표에 있으면 그 상품을, 없으면 제목·태그 키워드로 판매중 상품 1개를 고른다."""
    cta = KMONG_CTA.get(post["slug"])
    if cta:
        return cta
    hay = " ".join([post["title"], post["description"], " ".join(post["tags"])])
    default_lead = "직접 표로 관리하고 싶으신 분을 위해 실전 체크리스트/템플릿도 준비해 두었습니다."
    if any(k in hay for k in ("예비초등", "초등 입학", "입학 준비", "워크북", "받아쓰기", "한글 낱말")):
        return {"product": "elementary-bundle", "lead": default_lead}
    if any(k in hay for k in ("팀장", "간트", "주간보고", "회의록", "사업 예산", "직장인")):
        return {"product": "office-lead-kit", "lead": default_lead}
    return {"product": "budget-excel", "lead": default_lead}


def kmong_cta_html(post):
    cta = pick_kmong_cta(post)
    if not cta or cta.get("product") not in KMONG_PRODUCTS:
        return ""
    prod = KMONG_PRODUCTS[cta["product"]]
    return f"""<aside class="kmong-cta" aria-label="함께 준비한 템플릿">
      <p class="kmong-cta-label">직접 만들어 크몽에서 판매 중인 실용 템플릿</p>
      <p class="kmong-cta-name">{esc(prod['name'])} <span class="kmong-cta-price">{esc(prod['price'])}</span></p>
      <p class="kmong-cta-desc">{esc(cta['lead'])} {esc(prod['summary'])}</p>
      <p class="kmong-cta-action"><a class="btn btn--primary" href="{esc(prod['url'])}" target="_blank" rel="noopener sponsored nofollow">크몽에서 템플릿 보기 →</a></p>
      <p class="kmong-cta-note">크몽(kmong.com)의 판매 중인 상품 페이지로 연결됩니다.</p>
    </aside>"""


def build_post(post):
    body = md_to_html(post["body"])
    content = f"""<article class="post">
  <div class="wrap wrap--narrow">
    <nav class="breadcrumb" aria-label="위치"><a href="/">홈</a> <span>/</span> <a href="/posts.html">글 전체</a> <span>/</span> <span>{esc(post['tags'][0] if post['tags'] else '생활 정보')}</span></nav>
    <header class="post-head">
      <h1>{esc(post['title'])}</h1>
      <div class="post-meta"><time datetime="{post['date']}">{ko_date(post['date'])}</time><span>·</span><span>약 {post['minutes']}분 분량</span><span>·</span><span>{esc(SITE['author'])}</span></div>
      <p class="post-lead">{esc(post['description'])}</p>
    </header>
  </div>
  <figure class="post-hero wrap wrap--narrow">
    <img src="{post['image']}" alt="{esc(post['image_alt'] or post['title'])}" width="1200" height="675">
  </figure>
  <div class="wrap wrap--narrow">
    {ad_slot('top')}
    <div class="post-body">
{body}
    </div>
    {ad_slot('mid')}
    {faq_html(post['faq'])}
    {kmong_cta_html(post)}
    {ad_slot('bottom')}
    <div class="post-foot">
      <p class="tags">{''.join(f'<span class="tag">{esc(t)}</span>' for t in post['tags'])}</p>
      <p class="notice">{post['notice']}</p>
      <p><a class="btn" href="/posts.html">다른 글 더 보기</a></p>
    </div>
  </div>
</article>"""
    title = post["title"] + " | " + SITE["name"]
    return page_shell(
        title=title, description=post["description"],
        canonical=SITE["url"] + post["url"], content=content,
        og_type="article", og_image=post["image"], body_class="is-post",
        jsonld=post_jsonld(post), og_title=post["title"],
    )


def build_index(posts):
    latest = posts[0] if posts else None
    rest = posts[1:]
    cards = "\n".join(card(p) for p in rest)
    featured = card(latest, featured=True) if latest else ""
    content = f"""<section class="hero">
  <div class="wrap">
    <p class="eyebrow">{esc(SITE['tagline'])}</p>
    <h1>{esc(SITE['name'])}</h1>
    <p class="hero-desc">{esc(SITE['description'])}</p>
    <p class="hero-links"><a class="btn btn--primary" href="/posts.html">글 전체 보기</a> <a class="btn" href="/about.html">블로그 소개</a></p>
  </div>
</section>
<section class="wrap section">
  <h2 class="section-title">최신 글</h2>
  {ad_slot('top')}
  {featured}
  <div class="cards">{cards}</div>
  {'' if posts else '<p class="empty">아직 글이 없습니다. <code>_src/posts/</code> 에 첫 글을 추가하세요.</p>'}
</section>"""
    jsonld = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"Blog",'
              f'"name":"{SITE["name"]}","description":"{SITE["description"]}","url":"{SITE["url"]}/",'
              f'"inLanguage":"ko-KR","publisher":{{"@type":"Organization","name":"{SITE["name"]}"}}}}</script>')
    return page_shell(
        title=f"{SITE['name']} — {SITE['tagline']}",
        description=SITE["description"],
        canonical=SITE["url"] + "/", content=content, jsonld=jsonld,
    )


def build_posts_page(posts):
    cards = "\n".join(card(p) for p in posts)
    content = f"""<div class="wrap section">
  <h1 class="page-title">글 전체</h1>
  <p class="page-desc">자동차·가전·집안 살림처럼 돈과 안전이 걸린 문제를 표와 체크리스트로 정리한 글 모음입니다.</p>
  {ad_slot('top')}
  <div class="cards">{cards}</div>
</div>"""
    return page_shell(
        title=f"글 전체 | {SITE['name']}",
        description="생활과 패밀리카 노트의 전체 글 목록입니다.",
        canonical=SITE["url"] + "/posts.html", content=content,
    )


def build_404(posts):
    content = """<div class="wrap wrap--narrow section">
  <h1 class="page-title">페이지를 찾을 수 없습니다 (404)</h1>
  <p class="page-desc">주소가 바뀌었거나 글이 이동했을 수 있습니다. 아래에서 다시 찾아보세요.</p>
  <p><a class="btn btn--primary" href="/">홈으로</a> <a class="btn" href="/posts.html">글 전체 보기</a></p>
</div>"""
    return page_shell(
        title=f"페이지를 찾을 수 없습니다 | {SITE['name']}",
        description="요청한 페이지를 찾을 수 없습니다.",
        canonical=SITE["url"] + "/404.html", content=content,
    )


# ---------------------------------------------------------------- 계산기 모음
# 계산기 위젯은 각 가이드 글 본문에 한 번만 적고(단일 원본),
# 모음 페이지는 그 HTML 블록을 글에서 그대로 추출해 같은 계산기를 보여 준다.
CALC_SOURCES = [
    {
        "id": "heating-calc",
        "post": "2026-12-12-boiler-heating-bill-settings.md",
        "num": "1",
        "title": "보일러 난방비 절약 계산기",
        "desc": (
            "지난겨울 월평균 가스비와 현재·목표 설정온도를 넣으면 예상 절감률, 월 절약액, "
            "겨울 4개월 절약액과 도시가스 캐시백까지 계산합니다."
        ),
        "link": "/posts/boiler-heating-bill-settings-2026.html",
        "link_title": "겨울철 가정용 보일러 난방비 절약 설정 — 외출 모드와 온도 유지",
    },
    {
        "id": "humidity-calc",
        "post": "2026-12-12-winter-humidity-humidifier.md",
        "num": "2",
        "title": "가습기 3종 유지비 비교 계산기",
        "desc": (
            "하루 가동 시간과 전기요금 누진 구간, 제품 소비전력과 필터값·교체 주기를 넣어 "
            "초음파식·가열식·기화식의 월 전기요금, 월 필터비, 겨울 4개월 총 유지비를 비교합니다."
        ),
        "link": "/posts/winter-humidity-humidifier-2026.html",
        "link_title": "겨울철 실내 적정 습도 40~50%와 가습기 3종 비교 — 세척과 유지비",
    },
    {
        "id": "water-calc",
        "post": "2026-12-13-water-meter-freeze-prevention.md",
        "num": "3",
        "title": "수도 동파 방지 · 누수 감면 계산기",
        "desc": (
            "동파 방지로 물을 틀어 두는 날·시간에 따른 추가 수도요금과, 동파·지하 누수 때 "
            "직전 3개월 평균 초과분의 감면 예상액(무안군 조례 50%)을 계산합니다."
        ),
        "link": "/posts/water-meter-freeze-prevention-2026.html",
        "link_title": "겨울철 수도계량기 동파 예방 — 채우기·틀기·녹이기와 수도요금 감면",
    },
    {
        "id": "warmup-calc",
        "post": "2026-12-14-winter-car-heater-warmup-fuel.md",
        "num": "4",
        "title": "겨울철 공회전 예열 · 연료비 손실 계산기",
        "desc": (
            "하루 예열 시간과 예열하는 날 수, 냉간 공회전 연료 소모량, 유가를 넣으면 버려지는 "
            "연료비와 한 달·겨울 4개월 손실액을 계산합니다. 히터·열선시트·열선 사용 비용도 함께 비교합니다."
        ),
        "link": "/posts/winter-car-heater-warmup-fuel-2026.html",
        "link_title": "겨울철 패밀리카 히터·열선시트 연비 차이 — 공회전 예열 5분 vs 주행 예열",
    },
    {
        "id": "insurance-calc",
        "post": "2026-12-15-auto-insurance-renewal-discounts.md",
        "num": "5",
        "title": "자동차보험 특약 예상 절약 계산기",
        "desc": (
            "할인 전 보험료와 연간 주행거리, 운전자 범위를 넣고 마일리지 환급·티맵 안전운전·블랙박스·"
            "자녀·첨단안전장치 할인을 골라 적용하면 예상 납부액과 절약액이 곱연산으로 나옵니다."
        ),
        "link": "/posts/auto-insurance-renewal-discounts-2026.html",
        "link_title": "자동차보험 갱신 전 꼭 챙길 특약 5가지 — 마일리지·티맵·블랙박스·자녀할인 비교",
    },
    {
        "id": "car-tax-calc",
        "post": "2026-12-27-car-tax-prepay-discount-calculator-2027.md",
        "num": "6",
        "title": "2027 자동차세 연납 할인 계산기",
        "desc": (
            "차종(일반·전기차), 배기량, 최초 등록연도를 넣으면 차령 경감을 반영한 2027년 연세액과 "
            "1월·3월·6월·9월 연납 공제액, 최종 납부액을 바로 계산합니다. 결과 복사·공유 버튼도 있습니다."
        ),
        "link": "/posts/car-tax-prepay-discount-calculator-2027.html",
        "link_title": "2027 자동차세 연납 할인 계산기 — 내 차 얼마 아낄까?",
    },
    {
        "id": "housing-savings-calc",
        "post": "2026-12-31-housing-subscription-savings-calculator.md",
        "num": "7",
        "title": "주택청약통장 소득공제·인정액 도달 계산기",
        "desc": (
            "월 납입금액과 총급여, 기존 납입인정액, 목표 납입인정액, 과세표준 구간을 넣으면 "
            "연 소득공제액과 세율별 절감액, 월 10만 원·25만 원 도달 기간, 청약통장 이자와 "
            "정기예금 이자의 차이를 계산합니다."
        ),
        "link": "/posts/housing-subscription-savings-calculator-2026.html",
        "link_title": "주택청약통장 월 25만 원, 몇 년이면 당첨될까?",
    },
]
CALC_SLUGS = {"boiler-heating-bill-settings-2026", "winter-humidity-humidifier-2026",
              "water-meter-freeze-prevention-2026", "winter-car-heater-warmup-fuel-2026",
              "auto-insurance-renewal-discounts-2026", "car-tax-prepay-discount-calculator-2027",
              "housing-subscription-savings-calculator-2026"}


def extract_calc(post_file: str, calc_id: str) -> str:
    """글 본문에서 계산기 블록(<div class="calc-box" id="..."> ~ </script>)을 추출한다."""
    text = (POSTS_DIR / post_file).read_text(encoding="utf-8")
    start = text.find(f'<div class="calc-box" id="{calc_id}">')
    if start == -1:
        raise RuntimeError(f"계산기 블록을 찾지 못했습니다: {post_file} #{calc_id}")
    end = text.find("</script>", start)
    if end == -1:
        raise RuntimeError(f"계산기 스크립트 끝을 찾지 못했습니다: {post_file} #{calc_id}")
    return text[start:end + len("</script>")]


def build_tools_page(posts):
    index = "".join(
        f'<a href="#{c["id"]}">{c["num"]}. {esc(c["title"])}</a>' for c in CALC_SOURCES
    )
    sections = []
    for c in CALC_SOURCES:
        sections.append(f"""<section class="calc-sec">
  <h2>{c['num']}. {esc(c['title'])}</h2>
  <p class="calc-desc">{esc(c['desc'])}</p>
{extract_calc(c['post'], c['id'])}
  <p class="calc-src">계산 근거와 공식 자료는 가이드 글에서 확인하세요: <a href="{c['link']}">{esc(c['link_title'])}</a></p>
</section>""")
    content = f"""<div class="wrap section">
  <h1 class="page-title">계산기 모음</h1>
  <p class="page-desc">생활에 바로 쓰는 계산기 7종입니다. 숫자를 움직이면 그 자리에서 결과가 바뀝니다. 보일러 난방비 절약, 가습기 3종 유지비, 수도 동파·누수 감면, 공회전 예열 연료비, 자동차보험 특약 절약, 2027년 자동차세 연납 할인, 주택청약통장 소득공제·인정액 도달 기간까지 계산에 쓴 공식과 근거는 각 계산기 아래의 가이드 글에 정리해 두었습니다.</p>
  <nav class="calc-index" aria-label="계산기 바로가기">{index}</nav>
  {''.join(sections)}
  <p class="calc-note" style="margin-top:26px">계산 결과는 입력한 조건에 따른 참고치입니다. 전기요금·수도요금 단가는 우리 집 고지서와 관할 사업소 요금표로, 자동차세는 위택스와 관할 시·군·구 고지서로 확인하고, 기기 설정은 제품 취급설명서를 우선하세요.</p>
</div>"""
    jsonld = (
        '<script type="application/ld+json">{"@context":"https://schema.org","@type":"CollectionPage",'
        '"name":"계산기 모음","description":"보일러 난방비·가습기 유지비·수도 동파 감면·공회전 예열 연료비·자동차보험 특약 절약·자동차세 연납 할인·주택청약통장 소득공제·인정액 도달 계산기 모음",'
        f'"url":"{SITE["url"]}/tools.html","inLanguage":"ko-KR",'
        f'"isPartOf":{{"@type":"WebSite","name":"{SITE["name"]}","url":"{SITE["url"]}/"}}}}</script>'
    )
    return page_shell(
        title=f"계산기 모음 — 난방비·가습기·수도 동파·예열 연료비·자동차보험·자동차세 연납·청약통장 계산기 | {SITE['name']}",
        description=(
            "보일러 난방비 절약, 가습기 3종 유지비, 수도계량기 동파 방지·누수 감면, 겨울철 공회전 예열 연료비, "
            "자동차보험 갱신 특약 절약, 2027년 자동차세 연납 할인, 주택청약통장 소득공제·인정액 도달 기간까지 7가지 계산기를 한곳에서 바로 계산하는 도구 모음입니다."
        ),
        canonical=SITE["url"] + "/tools.html", content=content, jsonld=jsonld,
    )


def build_static_page(path: Path, posts):
    meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
    slug = meta.get("slug") or path.stem
    out_name = f"{slug}.html"
    content = f"""<div class="wrap wrap--narrow section">
  <h1 class="page-title">{esc(meta.get('title', slug))}</h1>
  <p class="page-desc">{esc(meta.get('description', ''))}</p>
  {md_to_html(body)}
</div>"""
    return out_name, page_shell(
        title=f"{meta.get('title', slug)} | {SITE['name']}",
        description=meta.get("description", ""),
        canonical=f"{SITE['url']}/{out_name}", content=content,
    ), meta


# ---------------------------------------------------------------- feeds
def write_sitemap(posts, pages):
    today = datetime.now().strftime("%Y-%m-%d")
    urls = [(SITE["url"] + "/", today)]
    urls.append((SITE["url"] + "/posts.html", posts[0]["updated"] if posts else "2026-01-01"))
    calc_updated = max((p["updated"] for p in posts if p["slug"] in CALC_SLUGS), default=today)
    urls.append((SITE["url"] + "/tools.html", calc_updated))
    for slug, meta in pages.items():
        urls.append((f"{SITE['url']}/{slug}.html", meta.get("updated", meta.get("date", datetime.now().strftime("%Y-%m-%d")))))
    for p in posts:
        urls.append((SITE["url"] + p["url"], p["updated"]))
    items = "".join(
        f'  <url><loc>{esc(u)}</loc><lastmod>{d}</lastmod></url>\n' for u, d in urls
    )
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + items + "</urlset>\n")
    (ROOT / "sitemap.xml").write_text(xml, encoding="utf-8")


def write_robots():
    txt = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /_src/\n"
        "Disallow: /build.py\n"
        "Disallow: /.git/\n"
        "\n"
        f"Sitemap: {SITE['url']}/sitemap.xml\n"
    )
    (ROOT / "robots.txt").write_text(txt, encoding="utf-8")


def write_ads_txt():
    """애드센스 ads.txt — 게시자 ID(SITE["adsense_client"])가 있을 때만 실제 레코드를 배포한다.

    승인·발급 전에는 레코드 없는 주석 전용 파일을 두지 않고 ads.txt를 배포하지 않는다(404가 정상).
    애드센스 화면에서 받은 게시자 ID를 SITE["adsense_client"]에 넣고 다시 빌드하면
    google.com, pub-…, DIRECT, f08c47fec0942fa0 한 줄이 생성된다.
    """
    client = SITE.get("adsense_client", "")
    pub = client[3:] if client.startswith("ca-") else client
    path = ROOT / "ads.txt"
    if not pub:
        path.unlink(missing_ok=True)
        return
    path.write_text(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")


def write_rss(posts):
    now = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")

    def rfc822(d):
        dt = datetime.strptime(d, "%Y-%m-%d")
        return dt.strftime("%a, %d %b %Y") + " 09:00:00 +0900"

    items = []
    for p in posts:
        items.append(
            "    <item>\n"
            f"      <title>{esc(p['title'])}</title>\n"
            f"      <link>{SITE['url']}{p['url']}</link>\n"
            f"      <guid isPermaLink=\"true\">{SITE['url']}{p['url']}</guid>\n"
            f"      <pubDate>{rfc822(p['date'])}</pubDate>\n"
            f"      <description>{esc(p['description'])}</description>\n"
            "    </item>\n"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{esc(SITE['name'])}</title>\n"
        f"    <link>{SITE['url']}/</link>\n"
        f"    <description>{esc(SITE['description'])}</description>\n"
        f"    <language>ko</language>\n"
        f"    <lastBuildDate>{now}</lastBuildDate>\n"
        f'    <atom:link href="{SITE["url"]}/rss.xml" rel="self" type="application/rss+xml"/>\n'
        + "".join(items) +
        "  </channel>\n"
        "</rss>\n"
    )
    (ROOT / "rss.xml").write_text(xml, encoding="utf-8")


# ---------------------------------------------------------------- main
def main():
    if "--clean" in sys.argv:
        keep = {ROOT / SITE["gsc_file"]} if SITE.get("gsc_file") else set()
        for p in list(ROOT.glob("*.html")) + [ROOT / "sitemap.xml", ROOT / "rss.xml"]:
            if p in keep:
                continue
            p.unlink(missing_ok=True)
        shutil.rmtree(ROOT / "posts", ignore_errors=True)

    posts = load_posts()
    (ROOT / "posts").mkdir(exist_ok=True)

    for post in posts:
        (ROOT / post["url"].lstrip("/")).write_text(build_post(post), encoding="utf-8")

    (ROOT / "index.html").write_text(build_index(posts), encoding="utf-8")
    (ROOT / "posts.html").write_text(build_posts_page(posts), encoding="utf-8")
    (ROOT / "tools.html").write_text(build_tools_page(posts), encoding="utf-8")
    (ROOT / "404.html").write_text(build_404(posts), encoding="utf-8")

    pages = {}
    for path in sorted(PAGES_DIR.glob("*.md")):
        out_name, html_text, meta = build_static_page(path, posts)
        (ROOT / out_name).write_text(html_text, encoding="utf-8")
        pages[meta.get("slug", path.stem)] = meta

    # 정적 파일
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")
    if SITE.get("gsc_file"):
        (ROOT / SITE["gsc_file"]).write_text(
            f"google-site-verification: {SITE['gsc_file']}\n", encoding="utf-8"
        )
    write_sitemap(posts, pages)
    write_robots()
    write_rss(posts)
    write_ads_txt()

    print(f"빌드 완료: 글 {len(posts)}개, 페이지 {len(pages)+1}개(계산기 모음 포함)")
    for p in posts:
        print(f"  · {p['date']}  {p['title']}  →  {p['url']}")


if __name__ == "__main__":
    main()
