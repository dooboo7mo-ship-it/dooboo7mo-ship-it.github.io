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
import json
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
    "ga4": "G-9ZYT36X0BW",  # 2027-01-01 GA4 측정 ID (moreinfolab.kr)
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
                  lambda m: picture_tag(m.group(2), m.group(1), *_image_dims(m.group(2)),
                                        sizes=POST_IMG_SIZES, loading="lazy"), text)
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
    """GA4 명령 큐(dataLayer·gtag('config'))만 head에 즉시 남긴다.

    2027-01-02 LCP 미세조정: 외부 gtag.js(약 186KB gzip)는 페이지 로드가 끝난 뒤
    analytics_loader()가 내려받는다. 측정 ID·config 명령·dataLayer 큐는 기존과 완전히
    같아서 gtag.js가 도착하는 즉시 그대로 처리되어 GA4 계측(페이지뷰)은 유지된다.
    """
    if not SITE["ga4"]:
        return "<!-- GA4 사용 시 build.py 의 SITE[\"ga4\"] 에 측정 ID 입력 -->"
    return (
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


def analytics_loader() -> str:
    """GA4 gtag.js·Clarity 스크립트를 페이지 로드 완료(또는 첫 상호작용) 뒤로 늦춰 내려받는다.

    - 애드센스(adsbygoogle.js)는 소유권 확인·심사 영향이 없도록 이 함수 대상에서 제외하고
      기존처럼 head에서 async로 즉시 로드한다.
    - 로드 이벤트가 아주 늦어도 6초 타이머로 반드시 내려받으므로 계측이 누락되지 않는다.
    - 스크롤·터치·키 입력이 먼저 생기면 그 즉시 내려받는다.
    """
    ga = SITE.get("ga4", "")
    pid = SITE.get("clarity_id", "")
    if not ga and not pid:
        return ""
    inject = []
    if ga:
        inject.append(
            "(function(){var g=document.createElement('script');g.async=true;"
            f"g.src='https://www.googletagmanager.com/gtag/js?id={ga}';document.head.appendChild(g);}})();"
        )
    if pid:
        inject.append(
            "(function(c,l,a,r,i,t,y){c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};"
            "t=l.createElement(r);t.async=1;t.src='https://www.clarity.ms/tag/'+i;"
            "y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);"
            f"}})(window,document,'clarity','script','{pid}');"
        )
    return (
        "<script>(function(){var done=false;function load(){if(done)return;done=true;"
        + "".join(inject) +
        "}function afterLoad(){if(window.requestIdleCallback){window.requestIdleCallback(load,{timeout:2000});}else{setTimeout(load,1);}}"
        "if(document.readyState==='complete'){afterLoad();}"
        "else{window.addEventListener('load',afterLoad,{once:true});}"
        "['pointerdown','keydown','touchstart','scroll'].forEach(function(e){"
        "window.addEventListener(e,load,{once:true,passive:true});});"
        "setTimeout(load,6000);})();</script>"
    )


# ---------------------------------------------------------------- 성능(LCP) 최적화
# 2027-01-02: PageSpeed 모바일 LCP 3.7s 개선 — WebP picture + LCP 이미지 preload/fetchpriority,
# 렌더 차단 CSS 제거(소형 style.css를 문서에 인라인), 모든 이미지에 width/height 명시.
# 2027-01-02 (2차): ① LCP preload <link>를 <head> 맨 앞(뷰포트 메타 바로 뒤)으로 이동
#   ② sizes를 모든 브레이크포인트에서 실제 카드 폭과 정확히 일치 ③ .calc-box 없는 페이지는
#   calc-tools.js 미로드 ④ GA4 gtag.js·Clarity는 로드 완료/첫 상호작용 뒤로 지연(애드센스는 그대로).
IMG_DIR = ROOT / "assets" / "images"
STYLE_PATH = ROOT / "assets" / "css" / "style.css"
# sizes는 모든 구간에서 카드가 실제로 차지하는 폭과 일치시킨다(2027-01-02 미세조정).
#  - 홈 대표 카드: ≥1080 뷰포트는 1044px×(1.15/2.15)=558px, 700~1079는 (100vw-36px)×0.535=53.5vw-19px
#  - 일반 카드(2열, gap 18px): 700~1079는 (100vw-36px-18px)/2=50vw-27px
#  - 글 대표 이미지(.wrap--narrow 720px, 패딩 18px×2): ≥720px는 684px
CARD_IMG_SIZES = "(min-width:1080px) 513px, (min-width:700px) calc(50vw - 27px), calc(100vw - 36px)"
FEATURED_IMG_SIZES = "(min-width:1080px) 558px, (min-width:700px) calc(53.5vw - 19px), calc(100vw - 36px)"
POST_IMG_SIZES = "(min-width:720px) 684px, calc(100vw - 36px)"


def _load_image_manifest():
    p = IMG_DIR / "image-manifest.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


IMAGE_MANIFEST = _load_image_manifest()


def _image_dims(src):
    """이미지 경로(/assets/images/x.jpg)의 실제 (width, height). 모르면 (None, None)."""
    name = src.rsplit("/", 1)[-1]
    dims = IMAGE_MANIFEST.get(name)
    if dims and len(dims) == 2:
        return int(dims[0]), int(dims[1])
    p = ROOT / src.lstrip("/")
    if p.exists():
        try:
            from PIL import Image
            with Image.open(p) as im:
                return im.width, im.height
        except Exception:
            pass
    return None, None


def _webp_srcset(src):
    """같은 이름의 .webp(원본 폭)와 -800w.webp가 있으면 srcset 문자열, 없으면 빈 문자열."""
    if not src.lower().endswith((".jpg", ".jpeg")):
        return ""
    stem = src.rsplit(".", 1)[0]
    webp = stem + ".webp"
    if not (ROOT / webp.lstrip("/")).exists():
        return ""
    w, _ = _image_dims(src)
    mobile = f"{stem}-800w.webp"
    if w and w > 800 and (ROOT / mobile.lstrip("/")).exists():
        return f"{mobile} 800w, {webp} {w}w"
    return webp


def picture_tag(src, alt_html, width=None, height=None, sizes=None,
                loading=None, decoding="async", fetchpriority=None):
    """WebP <picture> + 원본 JPG 폴백 <img>. alt_html은 이미 HTML 이스케이프된 값."""
    attrs = [f'src="{src}"', f'alt="{alt_html}"']
    if width and height:
        attrs.append(f'width="{width}" height="{height}"')
    if loading:
        attrs.append(f'loading="{loading}"')
    if decoding:
        attrs.append(f'decoding="{decoding}"')
    if fetchpriority:
        attrs.append(f'fetchpriority="{fetchpriority}"')
    img = f'<img {" ".join(attrs)}>'
    srcset = _webp_srcset(src)
    if srcset:
        sizes_attr = f' sizes="{sizes}"' if sizes else ""
        return f'<picture><source type="image/webp" srcset="{srcset}"{sizes_attr}>{img}</picture>'
    return img


def preload_link(src, sizes):
    """LCP 이미지 <link rel="preload"> — picture가 고를 WebP 후보와 같은 리소스를 지정한다."""
    srcset = _webp_srcset(src)
    if srcset:
        webp = src.rsplit(".", 1)[0] + ".webp"
        return (f'<link rel="preload" as="image" href="{webp}" type="image/webp" '
                f'imagesrcset="{srcset}" imagesizes="{sizes}" fetchpriority="high">')
    return f'<link rel="preload" as="image" href="{src}" fetchpriority="high">'


def inline_css() -> str:
    """렌더 차단 외부 CSS 요청을 없애기 위해 style.css를 문서에 인라인한다(내용은 동일)."""
    css = STYLE_PATH.read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = "\n".join(line.strip() for line in css.split("\n") if line.strip())
    return f"<style>\n{css}\n</style>"


def page_shell(*, title, description, canonical, content, og_type="website",
               og_image=None, extra_head="", body_class="", jsonld="", og_title=None,
               twitter_title=None, preload_image=""):
    image = SITE["url"] + (og_image or SITE["og_image"])
    og_title = og_title or title
    twitter_title = twitter_title or og_title
    current = canonical.replace(SITE["url"], "")
    nav = "".join(
        f'<a href="{href}"' + (' aria-current="page"' if href == current else '') + f'>{esc(label)}</a>'
        for href, label in NAV
    )
    # 계산기 위젯(.calc-box)이 없는 페이지에서는 calc-tools.js를 아예 내려받지 않는다(스크립트는 .calc-box가 없으면 아무 일도 하지 않음).
    calc_tools_js = ('<script src="/assets/js/calc-tools.js?v=20261219" defer></script>\n'
                     if 'class="calc-box' in content else '')
    return f"""<!DOCTYPE html>
<html lang="{SITE['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{preload_image}
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="robots" content="index,follow,max-image-preview:large">
{('<meta name="google-site-verification" content="' + SITE["gsc_verification"] + '">') if SITE.get("gsc_verification") else ''}
{('<meta name="naver-site-verification" content="' + SITE["naver_verification"] + '">') if SITE.get("naver_verification") else ''}
<link rel="canonical" href="{canonical}">
<meta name="theme-color" content="#16697a">
<link rel="icon" href="/favicon.ico" sizes="32x32">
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
{inline_css()}
{adsense_head()}
{analytics_head()}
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
{calc_tools_js}{analytics_loader()}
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


def card(post, featured=False, priority=False):
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in post["tags"])
    cls = "card card--featured" if featured else "card"
    sizes = FEATURED_IMG_SIZES if featured else CARD_IMG_SIZES
    img_html = picture_tag(
        post["image"], esc(post["image_alt"] or post["title"]),
        width=1200, height=675, sizes=sizes,
        loading=None if priority else "lazy",
        fetchpriority="high" if priority else None,
    )
    return f"""<article class="{cls}">
  <a class="card-media" href="{post['url']}">
    {img_html}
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


# 2027-01-01 애드센스 심사 중: 승인 전까지 본문에 크몽 등 상업·홍보 링크(CTA)를 노출하지 않는다.
# (2027-01-01 대열님 "애드센스 승인 후 링크 거는 것으로" 확정) 승인 후 이 값을 True로 되돌리면
# 글별 KMONG_CTA/KMONG_PRODUCTS 연결 박스가 다시 붙는다.
KMONG_CTA_ENABLED = False


def kmong_cta_html(post):
    if not KMONG_CTA_ENABLED:
        return ""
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
    hero_img = picture_tag(
        post["image"], esc(post["image_alt"] or post["title"]),
        width=1200, height=675, sizes=POST_IMG_SIZES, fetchpriority="high",
    )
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
    {hero_img}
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
        preload_image=preload_link(post["image"], POST_IMG_SIZES),
    )


def build_index(posts):
    latest = posts[0] if posts else None
    rest = posts[1:]
    cards = "\n".join(card(p) for p in rest)
    featured = card(latest, featured=True, priority=True) if latest else ""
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
        preload_image=preload_link(latest["image"], FEATURED_IMG_SIZES) if latest else "",
    )


def build_posts_page(posts):
    cards = "\n".join(card(p, priority=(i == 0)) for i, p in enumerate(posts))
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
        preload_image=preload_link(posts[0]["image"], CARD_IMG_SIZES) if posts else "",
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
# 모음 페이지는 _src/posts 전체를 자동으로 훑어
#   · <div class="calc-box" id="..."> 위젯이 있는 글 → 카테고리별 '계산기' 섹션(위젯 그대로 추출)
#   · 위젯 없이 체크리스트(- [ ])만 있는 글 → 같은 카테고리의 '점검 체크리스트' 카드
# 로 빠짐없이 싣는다. 수동 고정 목록이 아니므로 새 글을 추가하면 다음 빌드에 자동 반영된다.

TOOL_CATEGORIES = [
    {
        "key": "money",
        "emoji": "💰",
        "label": "금융·세금",
        "tab": "금융·세금",
        "desc": "월급·연말정산·세금 감면·연금·대출·청약처럼 돈이 오가는 계산기",
    },
    {
        "key": "car",
        "emoji": "🚗",
        "label": "자동차·교통",
        "tab": "자동차",
        "desc": "자동차세·보험·유류비·통행료·정비처럼 차와 이동에 드는 비용 계산기",
    },
    {
        "key": "life",
        "emoji": "🏠",
        "label": "생활·가전·육아",
        "tab": "생활",
        "desc": "난방·전기요금·가전 유지비·초등 입학·육아휴직처럼 집안살림 계산기",
    },
]

# 카테고리 자동 분류 키워드 — 제목·태그·계산기 제목·슬러그·설명에서 점수를 매겨 가장 높은 곳에 넣는다.
TOOL_CATEGORY_KEYWORDS = {
    "car": [
        "자동차", "차량", "패밀리카", "타이어", "배터리", "와이퍼", "워셔액", "김서림", "성에",
        "공회전", "예열", "연비", "주유", "유가", "휘발유", "경유", "하이브리드", "가솔린",
        "자동차세", "취득세", "통행료", "ktx", "srt", "교통비", "주차", "운전", "열선",
        "시동", "엔진", "부동액", "스노우체인", "블랙박스", "마일리지", "자동차보험", "주행",
    ],
    "money": [
        "소득세", "세액", "세금", "감면", "연말정산", "소득공제", "월급", "실수령", "연봉",
        "최저임금", "퇴직금", "실업급여", "구직급여", "대출", "금리", "대환", "중도상환",
        "국민연금", "연금", "전세", "보증보험", "보증료", "청약", "납입인정액", "예금",
        "적금", "이자", "신용카드", "체크카드", "현금영수증", "재테크", "환급", "경정청구",
        "카드 소득공제",
    ],
    "life": [
        "가습기", "제습기", "건조기", "전기요금", "전기세", "누진", "난방", "보일러", "가스비",
        "도시가스", "수도", "동파", "결로", "습도", "환기", "가전", "전열", "전기장판",
        "온수매트", "전기히터", "초등", "입학", "예비초등", "육아", "육아휴직", "출산", "아이",
        "책상", "살림", "세탁", "냉장고", "에어컨", "공기청정기", "정수기", "청소",
    ],
}

# 계산기 모음에 보여 줄 한 줄 기능 설명 (슬러그 기준). 없는 새 글은 글 설명에서 자동으로 뽑는다.
TOOL_SUMMARIES = {
    "boiler-heating-bill-settings-2026": "지난겨울 월평균 가스비와 현재·목표 설정온도를 넣으면 예상 절감률, 월 절약액, 겨울 4개월 절약액과 도시가스 캐시백을 계산합니다.",
    "winter-humidity-humidifier-2026": "하루 가동 시간·누진 구간·소비전력·소모품값을 넣어 초음파식·가열식·기화식 가습기의 월 전기요금·필터비·겨울 4개월 유지비를 비교합니다.",
    "water-meter-freeze-prevention-2026": "물을 틀어 두는 세기·시간으로 동파 방지 추가 수도요금을, 직전 3개월 평균 대비 초과 사용량으로 누수 감면 예상액을 계산합니다.",
    "winter-car-heater-warmup-fuel-2026": "하루 예열 시간·예열 일수·유가를 넣어 버려지는 공회전 연료비(1회·월·겨울 4개월)와 히터·열선시트·열선 사용 비용을 계산합니다.",
    "auto-insurance-renewal-discounts-2026": "할인 전 보험료·주행거리·운전자 범위를 넣고 마일리지·티맵·블랙박스·자녀·첨단안전장치 할인을 골라 예상 납부액과 절약액을 계산합니다.",
    "car-tax-prepay-discount-calculator-2027": "차종·배기량·최초 등록연도를 넣으면 차령 경감을 반영한 2027년 자동차세 연세액과 1·3·6·9월 연납 공제액·최종 납부액을 계산합니다.",
    "housing-subscription-savings-calculator-2026": "월 납입액·총급여·납입인정액·한계세율을 넣어 연 소득공제액과 절감 세액, 월 10만·25만 원 도달 기간, 청약통장과 정기예금 이자 차이를 계산합니다.",
    "electric-heater-power-bill-2026": "기기 종류·소비전력·가동률·하루 사용 시간과 평소 사용량을 넣어 전기장판·온수매트·전기히터의 한 달 추가 전기요금(누진 반영)을 계산합니다.",
    "sme-youth-tax-reduction-2026": "생년월일·최초 취업일·병역 기간으로 청년 요건을 판정하고 취업 시기별 감면율·한도로 중소기업 청년 소득세 감면액(5년 누적 포함)을 계산합니다.",
    "ktx-vs-car-travel-cost-2026": "구간·KTX 운임·자차 거리·연비·통행료·주차비·다자녀 할인을 넣어 4인 가족의 KTX 왕복비와 자차 왕복비 중 유리한 쪽을 가려줍니다.",
    "winter-condensation-dehumidifier-2026": "제습기 소비전력·하루 가동 시간·가동률·평소 사용량을 넣어 하루·한 달 추가 전기요금(12월 누진 반영)을 계산합니다.",
    "elementary-school-prep-checklist-2027": "자녀 수·준비물 수준·돌봄 유형·사교육비·지자체 지원금을 넣어 입학 전 준비물 실부담, 월 돌봄·교육비, 1년 지출 예상액을 계산합니다.",
    "salary-net-pay-calculator-2027": "월 세전 급여나 시급·근로시간, 비과세·부양가족·자녀 수를 넣어 2027년 4대보험·소득세를 뺀 월 실수령액과 2026년 대비 차이를 계산합니다.",
    "card-tax-deduction-calculator-2026": "총급여·신용카드·체크카드·전통시장·대중교통 사용액을 넣어 25% 문턱, 예상 소득공제액·절세액과 12월 카드 선택(신용 vs 체크)을 판정합니다.",
    "severance-unemployment-calculator-2027": "3개월 평균 월급·근속연수·나이·고용보험 가입기간을 넣어 퇴직금과 2027년 1일 구직급여일액·소정급여일수·총 실업급여를 계산합니다.",
    "loan-refinance-breakeven-calculator-2026": "대출 잔액·기존·새 금리·중도상환수수료율·부대비용을 넣어 월 절감액, 초기 전환 비용, 손익분기 개월 수와 만기까지 순이익을 계산합니다.",
    "hybrid-vs-gasoline-tco-calculator-2026": "가격 차이·연 주행거리·보유 기간·연비·유가·배기량을 넣어 하이브리드와 가솔린의 유류비·자동차세 절감액, 손익분기 연수·주행거리를 계산합니다.",
    "clothes-dryer-electricity-cost-calculator-2026": "1회 소비전력량·건조 시간·주당 횟수·평소 사용량·계약 종류를 넣어 건조기 1회·월·연간 전기요금과 히트펌프·히터식 차액, 기기값 본전을 계산합니다.",
    "national-pension-early-delayed-calculator-2026": "출생연도·정상 연금액·수령 시기(조기·정상·연기)·물가상승률을 넣어 월 수령액, 손익분기 나이, 90세까지 누적 수령액, 피부양자 가능 여부를 계산합니다.",
    "multichild-car-tax-toll-discount-calculator-2026": "자녀 수·차량 가격·차종·연간 통행료·주말 이용 비중을 넣어 다자녀 취득세 감면액과 고속도로 통행료 할인, 첫해 총 절감액을 계산합니다.",
    "jeonse-deposit-insurance-calculator-2026": "공시가격·시세·선순위 채권·전세보증금·보증기관을 넣어 보증한도와 가입 가능 여부(부채비율), 적용 보증료율·할인 후 보증료를 계산합니다.",
    "parental-leave-pay-calculator-2026": "월 통상임금·제도(일반·6+6)·사용 기간·배우자 휴직 여부를 넣어 육아휴직 급여 총액과 육아기 근로시간 단축 급여·합산 소득을 계산합니다.",
    "health-insurance-dependent-2027": "관계·소득 항목·재산세 과세표준을 넣어 2027년 피부양자 세 관문(소득 2,000만 원·재산 5.4억/9억 원) 통과 여부와 탈락 시 지역보험료(건강보험 7.19%·장기요양 13.90%)를 계산합니다.",
    "employment-insurance-800k-calculator-2027": "근로자 신분·계속근로 기간·월 보수·다른 사업장 보수를 넣어 2027년 고용보험 가입 여부를 7단계로 판정하고 근로자·사업주 고용보험료(2027년 2.0%+고용안정 0.25~0.85%)와 최저임금 80만 원 최소 주 근무시간을 계산합니다.",
    "non-business-land-tax-2027-vs-2028": "양도가·취득가·필요경비·보유기간과 사업용 사용 기간을 넣어 비사업용 토지 여부를 가리고, 2027년(기본세율+10%p·장특공)과 2028년(기본세율+20%p·장특공 0%)의 양도세·지방소득세 총액과 차이를 비교합니다.",
    "annual-leave-hourly-split-calculator-2027": "올해 연차 일수·1일 소정근로시간·종일·반차·시간 단위 사용량을 넣어 잔여 연차(일·시간)와 2027년 반일 분할 한도(예고안 연 5일) 안의 남은 반차 횟수를 계산합니다.",
    "severance-pay-calculator-2027": "입사일·퇴사일·최근 3개월 급여·상여·연차수당·IRP 분할 기간을 넣어 1일 평균임금과 법정 퇴직금, 퇴직소득세·지방소득세·실수령액, IRP 연금 수령 시 줄어드는 세금을 계산합니다.",
}

CHECKLIST_SUMMARIES = {
    "before-elementary-school-winter-desk-setup-2027": "취학통지서 수령부터 책상 높이·조도 500lux·수납 3원칙까지, 입학 전 겨울방학에 확인할 준비 체크리스트 10항목.",
    "winter-family-car-battery-tire-2026": "한파 전 10분 점검 체크리스트 — 배터리 휴지 전압 12.4V, 타이어 공기압 +10%, 점프스타트 순서와 응급 대처.",
    "winter-wiper-washer-defog-2026": "출발 전 3분 시야 체크리스트 — 와이퍼 교체 신호, 영하 25℃ 워셔액, 성에 제거 순서와 김서림 10초 해결.",
}

TOOLS_TABS_JS = """<script>
(function () {
  var tabs = document.querySelectorAll('.tools-tab[data-tools-tab]');
  var cats = document.querySelectorAll('.tools-cat[data-cat]');
  if (!tabs.length || !cats.length) { return; }
  var list = document.getElementById('tools-list');
  function activate(key) {
    for (var i = 0; i < cats.length; i++) {
      cats[i].hidden = !(key === 'all' || cats[i].getAttribute('data-cat') === key);
    }
    for (var j = 0; j < tabs.length; j++) {
      var on = tabs[j].getAttribute('data-tools-tab') === key;
      tabs[j].classList.toggle('is-active', on);
      if (on) { tabs[j].setAttribute('aria-current', 'true'); }
      else { tabs[j].removeAttribute('aria-current'); }
    }
  }
  function tabFromHash() {
    var m = /^#cat-(money|car|life)$/.exec(window.location.hash);
    if (m) { activate(m[1]); }
  }
  for (var i = 0; i < tabs.length; i++) {
    tabs[i].addEventListener('click', function (ev) {
      ev.preventDefault();
      var key = this.getAttribute('data-tools-tab');
      activate(key);
      if (list) { list.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
      try {
        history.replaceState(null, '', key === 'all' ? window.location.pathname + window.location.search : '#cat-' + key);
      } catch (e) {}
    });
  }
  window.addEventListener('hashchange', tabFromHash);
  tabFromHash();
})();
</script>"""


def _plain(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def classify_tool_category(text: str) -> str:
    """키워드 점수로 카테고리를 자동 판정한다(점수가 모두 0이면 생활로 둔다)."""
    hay = (text or "").lower()
    scores = {
        key: sum(hay.count(word.lower()) for word in words)
        for key, words in TOOL_CATEGORY_KEYWORDS.items()
    }
    best = max(TOOL_CATEGORIES, key=lambda c: scores.get(c["key"], 0))
    return best["key"] if scores.get(best["key"], 0) > 0 else "life"


def _first_sentence(text: str, limit: int = 120) -> str:
    text = _plain(text)
    m = re.match(r"(.+?[.!?])(?:\s|$)", text)
    out = m.group(1) if m else text
    if len(out) > limit:
        out = out[:limit - 1].rstrip() + "…"
    return out


def _checklist_summary(post) -> str:
    if post["slug"] in CHECKLIST_SUMMARIES:
        return CHECKLIST_SUMMARIES[post["slug"]]
    for line in post["body"].split("\n"):
        m = re.match(r"^#{2,4}\s+(.+)$", line.strip())
        if m and "체크리스트" in m.group(1):
            return _plain(m.group(1))
    return _first_sentence(post["description"])


def discover_tool_entries(posts):
    """모든 글을 훑어 계산기/체크리스트 항목을 자동으로 만든다 (수동 고정 목록 없음)."""
    entries = []
    seen_calc_ids = {}
    for post in posts:
        body = post["body"]
        calc_match = re.search(r'<div class="calc-box"[^>]*\bid="([^"]+)"[^>]*>', body)
        has_checklist = bool(re.search(r"^\s*[-*]\s+\[[ xX]\]\s+", body, re.M))
        if calc_match:
            calc_id = calc_match.group(1)
            if calc_id in seen_calc_ids:
                raise RuntimeError(
                    f"계산기 id가 겹칩니다: {calc_id} ({seen_calc_ids[calc_id]}, {post['slug']})"
                )
            seen_calc_ids[calc_id] = post["slug"]
            end = body.find("</script>", calc_match.end())
            if end == -1:
                raise RuntimeError(f"계산기 스크립트 끝을 찾지 못했습니다: {post['slug']} #{calc_id}")
            block = body[calc_match.start():end + len("</script>")]
            widget_match = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S)
            widget_title = _plain(widget_match.group(1)) if widget_match else post["title"]
            kind = "calculator"
            summary = TOOL_SUMMARIES.get(post["slug"]) or _first_sentence(post["description"])
        else:
            calc_id, block, widget_title = None, None, post["title"]
            kind = "checklist" if has_checklist else "guide"
            summary = _checklist_summary(post)
        category = classify_tool_category(" ".join([
            post["slug"], post["title"], widget_title, " ".join(post["tags"]), post["description"],
        ]))
        entries.append({
            "kind": kind,
            "cat": category,
            "id": calc_id,
            "slug": post["slug"],
            "url": post["url"],
            "title": post["title"],
            "widget_title": widget_title,
            "summary": summary,
            "block": block,
            "date": post["date"],
            "updated": post["updated"],
            "has_checklist": has_checklist,
        })
    entries.sort(key=lambda e: (e["date"], e["slug"]), reverse=True)
    return entries


def build_tools_page(posts):
    entries = discover_tool_entries(posts)
    calculators = [e for e in entries if e["kind"] == "calculator"]
    checklists = [e for e in entries if e["kind"] != "calculator"]
    grouped = {c["key"]: {"calcs": [], "checklists": []} for c in TOOL_CATEGORIES}
    for e in entries:
        bucket = "calcs" if e["kind"] == "calculator" else "checklists"
        grouped[e["cat"]][bucket].append(e)
    num = 0
    for c in TOOL_CATEGORIES:
        for e in grouped[c["key"]]["calcs"]:
            num += 1
            e["num"] = num

    tabs = [
        f'<a class="tools-tab is-active" href="#tools-list" data-tools-tab="all" aria-current="true">'
        f'전체 <span class="tools-tab-count">{len(entries)}</span></a>'
    ]
    for c in TOOL_CATEGORIES:
        n = len(grouped[c["key"]]["calcs"]) + len(grouped[c["key"]]["checklists"])
        tabs.append(
            f'<a class="tools-tab" href="#cat-{c["key"]}" data-tools-tab="{c["key"]}">'
            f'{c["emoji"]} {esc(c["tab"])} <span class="tools-tab-count">{n}</span></a>'
        )

    sections = []
    for c in TOOL_CATEGORIES:
        calc_list = grouped[c["key"]]["calcs"]
        chk_list = grouped[c["key"]]["checklists"]
        if not calc_list and not chk_list:
            continue
        index = "".join(
            f'<a href="#{e["id"]}"><span class="calc-index-num">{e["num"]}</span>{esc(e["widget_title"])}</a>'
            for e in calc_list
        )
        index_html = (
            f'<nav class="calc-index" aria-label="{esc(c["label"])} 계산기 바로가기">{index}</nav>'
            if calc_list else ""
        )
        calc_html = []
        for e in calc_list:
            calc_html.append(f"""<section class="calc-sec">
  <h3 class="calc-sec-title"><span class="calc-sec-num">{e['num']}</span> {esc(e['widget_title'])}</h3>
  <p class="calc-desc">{esc(e['summary'])}</p>
{e['block']}
  <p class="calc-src">계산 근거와 공식 자료는 가이드 글에서 확인하세요: <a href="{e['url']}">{esc(e['title'])}</a></p>
</section>""")
        checklist_html = ""
        if chk_list:
            cards = "".join(f"""<a class="tools-card" href="{e['url']}">
      <span class="tools-card-kind">{c['emoji']} {esc(c['label'])} · {'체크리스트' if e['kind'] == 'checklist' else '가이드'}</span>
      <strong class="tools-card-title">{esc(e['title'])}</strong>
      <span class="tools-card-desc">{esc(e['summary'])}</span>
    </a>""" for e in chk_list)
            checklist_html = f"""
  <div class="tools-checklist">
    <h3 class="tools-subtitle">점검 체크리스트 <span class="tools-cat-count">{len(chk_list)}편</span></h3>
    <div class="tools-cards">{cards}</div>
  </div>"""
        count_text = f"계산기 {len(calc_list)}개" + (f" · 체크리스트 {len(chk_list)}편" if chk_list else "")
        sections.append(f"""<section class="tools-cat" id="cat-{c['key']}" data-cat="{c['key']}" aria-labelledby="cat-{c['key']}-title">
  <header class="tools-cat-head">
    <h2 class="tools-cat-title" id="cat-{c['key']}-title">{c['emoji']} {esc(c['label'])} <span class="tools-cat-count">{count_text}</span></h2>
    <p class="tools-cat-desc">{esc(c['desc'])}</p>
  </header>
  {index_html}
  {''.join(calc_html)}
  {checklist_html}
</section>""")

    intro = (
        f"생활에 바로 쓰는 계산기 <strong>{len(calculators)}종</strong>"
        + (f"과 점검 체크리스트 <strong>{len(checklists)}편</strong>" if checklists else "")
        + "을 한곳에 모았습니다. 위 카테고리 탭에서 골라 보거나 전체 목록을 한 번에 볼 수 있습니다. "
        "숫자를 움직이면 그 자리에서 결과가 바뀌고, 계산에 쓴 공식과 근거는 각 계산기 아래의 가이드 글에 정리해 두었습니다."
    )
    content = f"""<div class="wrap section tools-page">
  <h1 class="page-title">계산기 모음</h1>
  <p class="page-desc">{intro}</p>
  <nav class="tools-tabs" aria-label="계산기 카테고리 탭">{''.join(tabs)}</nav>
  <div id="tools-list" class="tools-list">
{''.join(sections)}
  </div>
  <p class="calc-note" style="margin-top:26px">계산 결과는 입력한 조건에 따른 참고치입니다. 전기요금·수도요금 단가는 우리 집 고지서와 관할 사업소 요금표로, 자동차세는 위택스와 관할 시·군·구 고지서로 확인하고, 기기 설정은 제품 취급설명서를 우선하세요.</p>
</div>
{TOOLS_TABS_JS}"""
    meta_desc = (
        f"금융·세금, 자동차·교통, 생활·가전·육아 계산기 {len(calculators)}종"
        + (f"과 점검 체크리스트 {len(checklists)}편" if checklists else "")
        + "을 한곳에서 바로 계산하는 도구 모음입니다. 월급 실수령액·연말정산·자동차세·보험·난방비·전기요금·육아휴직 급여까지 공식 자료 기준 계산기와 가이드 글로 연결합니다."
    )
    jsonld = '<script type="application/ld+json">' + json.dumps({
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "계산기 모음",
        "description": meta_desc,
        "url": SITE["url"] + "/tools.html",
        "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": SITE["name"], "url": SITE["url"] + "/"},
    }, ensure_ascii=False) + "</script>"
    return page_shell(
        title=f"계산기 모음 — 금융·세금·자동차·생활 계산기 {len(calculators)}종 | {SITE['name']}",
        description=meta_desc,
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
    # 계산기 모음(tools.html)은 이제 모든 글을 자동으로 싣는다 → 전체 글의 최신 수정일
    calc_updated = max((p["updated"] for p in posts), default=today)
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
