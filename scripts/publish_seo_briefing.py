#!/usr/bin/env python3
"""Kevinshim 시장 데이터 일지 — 일일 공개 데이터 일지 발행 스크립트 (트랙 B + 트랙 C IndexNow).

기능
  1. 실측 스냅샷 기록(`history.jsonl` 5분 간격)의 **마지막 행**을 읽어 UTC 날짜의 일지 1장을 만든다.
  2. `briefings/YYYY-MM-DD/index.html`, `briefings/index.html`, `sitemap.xml`, `rss.xml` 를 갱신한다.
  3. 선택적으로 git commit/push(`--git-push`) 후 IndexNow(`api.indexnow.org`)로 새 URL을 핑한다.

공개 범위(자본시장법 안전선)
  - 1·2·3번: 공개 API·공개 스냅샷의 단순 사실 수치만 게시.
  - 4·5번: 지표 요약(통계), 유료 채널 전용 차트(PNG) 원문은 게시하지 않고 `🔒 채널 전용`으로 마스킹.
  - 시간 기준은 UTC만 사용.

사용 예
  python3 scripts/publish_seo_briefing.py                 # dry-run (기본, 파일 쓰기·네트워크 없음)
  python3 scripts/publish_seo_briefing.py --write         # 파일 쓰기만
  python3 scripts/publish_seo_briefing.py --write --indexnow
  python3 scripts/publish_seo_briefing.py --write --indexnow --git-push
  python3 scripts/publish_seo_briefing.py --write --force # 같은 날짜 일지 재생성
  python3 scripts/publish_seo_briefing.py --ping-only     # IndexNow 핑만 (최신 호 + 목록)

종료 코드: 0 = 발행/무변경/핑 성공, 1 = 오류.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

SITE = "https://gmtdanuri24.github.io/kevinshim-site"
FREE_LINK = "https://t.me/+9uzPZyR6TO9iY2E1"
PRO_LINK = "https://t.me/+bBbGcNDG9OYyNmJl"
INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
DEFAULT_HISTORY = "/workspace/scheduled-actions/🚨-시장-급변-실시간-무료-감시/state/history.jsonl"
KEYWORDS = (
    "BTC·ETH 자금흐름 데이터, 김치프리미엄·OI·펀딩비 일일 브리핑, 미국 국채·VIX·DXY 지표 요약, UTC 기준, "
    "BTC資金流, 宏觀數據, 加密貨幣日報, 美債殖利率, VIX, "
    "BTC资金流, 宏观数据, 加密货币日报, 美债收益率, VIX"
)
CSP = (
    "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; manifest-src 'self'; media-src 'none'; "
    "frame-src 'none'; base-uri 'self'; form-action 'none'; object-src 'none'; upgrade-insecure-requests"
)
SPECULATION = '{"prefetch":[{"where":{"href_matches":"/kevinshim-site/*"},"eagerness":"moderate"}]}'

BRAND_SVG = (
    '<svg viewBox="0 0 32 32" aria-hidden="true">'
    '<defs><linearGradient id="g-brand" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#34d399"/>'
    '</linearGradient></defs>'
    '<rect width="32" height="32" rx="9" fill="url(#g-brand)"/>'
    '<path d="M10.5 8v16M10.5 16.5l7.5-8.5M13.8 15.2L19 24" fill="none" stroke="#04121a" '
    'stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
THEME_SCRIPT = """<script>
(function () {
  var root = document.documentElement;
  var KEY = 'kevinshim-theme';
  var theme = 'dark';
  try { var s = localStorage.getItem(KEY); if (s === 'light' || s === 'dark') theme = s; } catch (e) {}
  var btn = document.getElementById('theme-toggle');
  function apply() {
    root.setAttribute('data-theme', theme);
    if (btn) btn.setAttribute('aria-label', theme === 'dark' ? '라이트 테마로 전환' : '다크 테마로 전환');
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', theme === 'dark' ? '#06060d' : '#f6f7fc');
  }
  if (btn) btn.addEventListener('click', function () {
    theme = theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem(KEY, theme); } catch (e) {}
    apply();
  });
  apply();
})();
</script>"""

THEME_BUTTON = (
    '<button type="button" class="theme-btn" id="theme-toggle" aria-label="테마 전환">'
    '<svg class="icon-sun" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4 1.4"/></svg>'
    '<svg class="icon-moon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M21 12.8A8.5 8.5 0 1 1 11.2 3a6.6 6.6 0 0 0 9.8 9.8z"/></svg>'
    '</button>'
)


# --------------------------------------------------------------------------- data
def load_rows(path: str) -> list[dict]:
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(r, dict) and isinstance(r.get("ts"), (int, float)):
                rows.append(r)
    rows.sort(key=lambda r: r["ts"])
    return rows


def utc(ts: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc)


def num(v, dec=2):
    return None if not isinstance(v, (int, float)) else round(float(v), dec)


def compute_issue(rows: list[dict]) -> dict:
    last = rows[-1]
    snap = utc(last["ts"])
    day = snap.date()
    day_rows = [r for r in rows if utc(r["ts"]).date() == day]

    ref = None
    target = last["ts"] - 86400.0
    cand = min(rows, key=lambda r: abs(r["ts"] - target))
    if abs(cand["ts"] - target) <= 7200:  # ±2h 안이면 24h 기준 스냅샷으로 사용
        ref = cand

    def chg(key, mode="pct"):
        a, b = last.get(key), (ref.get(key) if ref else None)
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or not b:
            return None
        return (a / b - 1.0) * 100.0 if mode == "pct" else (a - b)

    def rng(key):
        vals = [r[key] for r in day_rows if isinstance(r.get(key), (int, float))]
        return (min(vals), max(vals)) if vals else (None, None)

    data = {
        "date": day.isoformat(),
        "snapshot_utc": snap.strftime("%Y-%m-%d %H:%M UTC"),
        "ts": last["ts"],
        "day_first_utc": utc(day_rows[0]["ts"]).strftime("%H:%M UTC"),
        "day_count": len(day_rows),
        "ref_utc": utc(ref["ts"]).strftime("%Y-%m-%d %H:%M UTC") if ref else None,
        "fx": num(last.get("fx")),
        "btc_usd": num(last.get("btc_usd")),
        "eth_usd": num(last.get("eth_usd")),
        "btc_24h_pct": num(chg("btc_usd"), 2),
        "eth_24h_pct": num(chg("eth_usd"), 2),
        "btc_high": num(rng("btc_usd")[1]), "btc_low": num(rng("btc_usd")[0]),
        "eth_high": num(rng("eth_usd")[1]), "eth_low": num(rng("eth_usd")[0]),
        "btc_kimp": num(last.get("btc_kimp")), "eth_kimp": num(last.get("eth_kimp")),
        "btc_cbp": num(last.get("btc_cbp"), 3), "eth_cbp": num(last.get("eth_cbp"), 3),
        "btc_bn_vol": num(last.get("btc_bn_vol"), 0), "eth_bn_vol": num(last.get("eth_bn_vol"), 0),
        "btc_up_vol": num(last.get("btc_up_vol"), 0), "eth_up_vol": num(last.get("eth_up_vol"), 0),
        "btc_fr": num(last.get("btc_fr"), 5), "eth_fr": num(last.get("eth_fr"), 5),
        "btc_fr_low": num(rng("btc_fr")[0], 5), "btc_fr_high": num(rng("btc_fr")[1], 5),
        "eth_fr_low": num(rng("eth_fr")[0], 5), "eth_fr_high": num(rng("eth_fr")[1], 5),
        "btc_oi": num(last.get("btc_oi"), 0), "eth_oi": num(last.get("eth_oi"), 0),
        "btc_oi_24h_pct": num(chg("btc_oi"), 2), "eth_oi_24h_pct": num(chg("eth_oi"), 2),
        "btc_ls": num(last.get("btc_ls"), 2), "eth_ls": num(last.get("eth_ls"), 2),
        "us10y": num(last.get("us10y"), 3),
        "dxy": num(last.get("dxy")), "dxy_low": num(rng("dxy")[0]), "dxy_high": num(rng("dxy")[1]),
        "vix": num(last.get("vix")),
        "spx": num(last.get("eq_gspc")), "ndx": num(last.get("eq_ixic")),
        "kospi": num(last.get("eq_ks11")), "kosdaq": num(last.get("eq_kq11")),
        "fx_low": num(rng("fx")[0]), "fx_high": num(rng("fx")[1]),
    }
    return data


# --------------------------------------------------------------------------- format
def s(v, fmt="{:,.2f}", suffix=""):
    if v is None:
        return "미확인"
    return fmt.format(v) + suffix


def usd(v):
    return "미확인" if v is None else f"${v:,.2f}"


def pct(v, dec=2):
    return "미확인" if v is None else f"{v:+.{dec}f}%"


def fr(v):
    return "미확인" if v is None else f"{v:+.4f}%"


def cls(v):
    if v is None or v == 0:
        return ""
    return " up" if v > 0 else " down"


def krw_short(usd_v, fx):
    if usd_v is None or not fx:
        return "미확인"
    krw = usd_v * fx
    if krw >= 1e8:
        return f"{krw / 1e8:.2f}억 원"
    return f"{krw / 1e4:,.0f}만 원"


def bn_vol(v):
    return "미확인" if v is None else f"${v / 1e9:.2f}B"


def up_vol(v):
    return "미확인" if v is None else f"{v / 1e8:,.1f}억 원"


def oi_b(v):
    return "미확인" if v is None else f"${v / 1e9:.2f}B"


# --------------------------------------------------------------------------- HTML
def page_head(*, title, desc, canonical, css_href, icon_href, og_type, jsonld_list, issue_date=None, alternates=None):
    ld_blocks = "\n".join(
        f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False, separators=(",", ":"))}</script>'
        for x in jsonld_list
    )
    alt_links = "".join(
        f'<link rel="alternate" hreflang="{hl}" href="{href}">\n' for hl, href in (alternates or [])
    )
    return f"""<!DOCTYPE html>
<html lang="ko" data-theme="dark">
<head>
<meta charset="utf-8">
<!-- 규칙 20번 #4/#5: GitHub Pages 는 HTTP 헤더를 못 붙이므로 CSP·Referrer 를 meta 로 강제. 외부 스크립트·이미지·연결 0 (self + inline 만 허용) -->
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="no-referrer">
<meta name="author" content="Kevinshim">
<meta name="kevinshim-build" content="kevinshim-site briefings v1.0 · 2026-12-31">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{html.escape(desc, quote=True)}">
<meta name="keywords" content="{html.escape(KEYWORDS, quote=True)}">
<meta name="theme-color" content="#06060d">
<meta property="og:title" content="{html.escape(title, quote=True)}">
<meta property="og:description" content="{html.escape(desc, quote=True)}">
<meta property="og:type" content="{og_type}">
<meta property="og:url" content="{canonical}">
<meta property="og:site_name" content="Kevinshim 시장 데이터 일지">
<meta property="og:locale" content="ko_KR">
<meta property="og:locale:alternate" content="zh_TW">
<meta property="og:locale:alternate" content="zh_CN">
<meta property="og:locale:alternate" content="en_US">
<meta name="twitter:card" content="summary">
<title>{html.escape(title)}</title>
<link rel="canonical" href="{canonical}">
{alt_links}<link rel="icon" type="image/svg+xml" href="{icon_href}">
<link rel="alternate" type="application/rss+xml" title="Kevinshim RSS" href="{SITE}/rss.xml">
<link rel="stylesheet" href="{css_href}">
<script type="speculationrules">{SPECULATION}</script>
{ld_blocks}
</head>"""


def header_html(prefix: str, active: str) -> str:
    """prefix: '' for briefings/index (repo briefings dir root is ./), '../' for issue page? see callers."""
    cur_index = ' aria-current="page"' if active == "index" else ""
    return f"""<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="{prefix}../" aria-label="Kevinshim">
      {BRAND_SVG}
      <span>Kevinshim</span>
    </a>
    <nav class="nav" aria-label="시장 데이터 일지">
      <a href="{prefix}"{cur_index}>시장 데이터 일지</a>
      <a href="{prefix}../#top">Kevinshim 홈</a>
    </nav>
    <div class="header-tools">
      {THEME_BUTTON}
    </div>
  </div>
</header>"""


def lang_blocks_html() -> str:
    return """<div class="lang-grid">
        <div class="lang-block" lang="en">
          <span class="lang-tag">ENGLISH · UTC DAILY DATA LOG</span>
          <p>Daily UTC public data journal for BTC and ETH flow data: price, Kimchi premium, open interest (OI), funding rate, US 10-year Treasury yield, DXY, VIX, S&amp;P 500 and Nasdaq. Only public numbers (items 1–3) are published; interpretation and channel charts are channel-only. Not investment advice.</p>
          <span class="kw">BTC Flow Data · Macro Data · Crypto Daily · US Treasury Yield · VIX</span>
        </div>
        <div class="lang-block" lang="zh-Hant">
          <span class="lang-tag">繁體中文 · 香港 · 澳門 · 台灣</span>
          <p>每日 UTC 公開數據日誌：BTC・ETH 價格、韓國溢價（Kimchi Premium）、未平倉合約（OI）、資金費率、美國 10 年期公債殖利率、DXY、VIX、S&amp;P 500、納斯達克。僅刊載 1~3 號公開數值，解讀與付費頻道圖表不對外公開。非投資建議。</p>
          <span class="kw">BTC資金流 · 宏觀數據 · 加密貨幣日報 · 美債殖利率 · VIX</span>
        </div>
        <div class="lang-block" lang="zh-Hans">
          <span class="lang-tag">简体中文 · 新加坡 · 马来西亚 · 海外华人</span>
          <p>每日 UTC 公开数据日志：BTC・ETH 价格、韩国溢价（Kimchi Premium）、未平仓合约（OI）、资金费率、美国 10 年期公债收益率、DXY、VIX、S&amp;P 500、纳斯达克。仅刊载 1~3 号公开数值，解读与付费频道图表不对外公开。非投资建议。</p>
          <span class="kw">BTC资金流 · 宏观数据 · 加密货币日报 · 美债收益率 · VIX</span>
        </div>
      </div>"""


def cta_html() -> str:
    return f"""<div class="cta-grid">
        <div class="cta-card">
          <span class="cta-badge">FREE CHANNEL</span>
          <h3 class="cta-title">Kevinshim AI Factory · 무료 채널</h3>
          <p class="cta-desc">공개 데이터 요약과 업데이트 소식을 텔레그램 무료 채널에서 받습니다. 가입은 Telegram 계정만 있으면 됩니다.</p>
          <div class="cta-actions">
            <a class="btn btn-primary btn-sm" href="{FREE_LINK}" target="_blank" rel="noopener noreferrer">무료 채널 열기</a>
          </div>
        </div>
        <div class="cta-card cta-pro">
          <span class="cta-badge">PRO · 300 STARS</span>
          <h3 class="cta-title">Kevinshim Pro Signals · 단방향 데이터 채널</h3>
          <p class="cta-desc">Telegram Stars 300개 구독 · 단방향 공개 통계 안내 채널(대화 없음). 전체 자동 브리핑과 요약 이미지를 발송합니다. 공개 데이터 통계 안내이며 투자 자문·권유가 아닙니다.</p>
          <div class="cta-actions">
            <a class="btn btn-ghost btn-sm" href="{PRO_LINK}" target="_blank" rel="noopener noreferrer">단방향 채널 보기</a>
          </div>
        </div>
      </div>"""


def footer_html(prefix: str, note: str) -> str:
    return f"""<footer class="site-footer">
  <div class="footer-inner">
    <a class="footer-brand" href="{prefix}../">
      {BRAND_SVG.replace('g-brand', 'g-foot')}
      <span>Kevinshim</span>
    </a>
    <ul class="footer-nav">
      <li><a href="{prefix}../">Kevinshim 홈</a></li>
      <li><a href="{prefix}">시장 데이터 일지</a></li>
      <li><a href="{prefix}../privacy/index.html">개인정보처리방침</a></li>
      <li><a href="{prefix}../terms/index.html">이용약관</a></li>
      <li><a href="{SITE}/rss.xml">RSS</a></li>
    </ul>
    <p class="footer-note">{html.escape(note)}</p>
    <p class="footer-copy">© 2026–2027 Kevinshim. All rights reserved.</p>
  </div>
</footer>
{THEME_SCRIPT}
"""


def render_issue(d: dict) -> str:
    date = d["date"]
    canonical = f"{SITE}/briefings/{date}/"
    title = f"{date} BTC·ETH 자금흐름 데이터 일지 (UTC) | Kevinshim 시장 데이터 일지"
    desc = (
        f"{date} UTC 스냅샷 기준 BTC·ETH 자금흐름 데이터 — 가격, 김치프리미엄, 미결제약정(OI), 펀딩비, "
        f"미국 국채·VIX·DXY 지표 요약, S&P 500·나스닥 공개 수치 일일 기록."
    )
    bc = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Kevinshim", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "시장 데이터 일지", "item": f"{SITE}/briefings/"},
            {"@type": "ListItem", "position": 3, "name": f"{date} (UTC)", "item": canonical},
        ],
    }
    ts_iso = utc(d["ts"]).strftime("%Y-%m-%dT%H:%M:%SZ")
    art = {
        "@context": "https://schema.org", "@type": "Article",
        "headline": f"{date} BTC·ETH 자금흐름 데이터 일지 (UTC)",
        "description": desc,
        "inLanguage": "ko",
        "datePublished": ts_iso, "dateModified": ts_iso,
        "author": {"@type": "Organization", "name": "Kevinshim", "url": f"{SITE}/"},
        "publisher": {"@type": "Organization", "name": "Kevinshim", "url": f"{SITE}/"},
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
        "isPartOf": {"@type": "CollectionPage", "name": "Kevinshim 시장 데이터 일지", "url": f"{SITE}/briefings/"},
        "about": ["BTC", "ETH", "김치프리미엄", "미결제약정 OI", "펀딩비", "미국 국채 10년물", "VIX", "DXY", "S&P 500", "나스닥"],
    }
    head = page_head(
        title=title, desc=desc, canonical=canonical, css_href="../briefings.css",
        icon_href="../../favicon.svg", og_type="article", jsonld_list=[bc, art],
    )
    stamp = (
        f'<p class="stamp"><span>기준 스냅샷 <b>{d["snapshot_utc"]}</b></span>'
        f'<span>당일(UTC) 스냅샷 <b>{d["day_count"]}개</b> · {d["day_first_utc"]} ~ {utc(d["ts"]).strftime("%H:%M UTC")}</span>'
        f'<span>출처 <b>Binance · Coinbase · Upbit · OKX · Yahoo 공개 시세</b></span></p>'
    )
    stats = [
        ("BTC 가격", usd(d["btc_usd"]), f'24h <span class="num{cls(d["btc_24h_pct"])}">{pct(d["btc_24h_pct"])}</span>'),
        ("ETH 가격", usd(d["eth_usd"]), f'24h <span class="num{cls(d["eth_24h_pct"])}">{pct(d["eth_24h_pct"])}</span>'),
        ("김치프리미엄 (BTC)", pct(d["btc_kimp"]), f'ETH <span class="num{cls(d["eth_kimp"])}">{pct(d["eth_kimp"])}</span>'),
        ("BTC 미결제약정 OI", oi_b(d["btc_oi"]), f'24h <span class="num{cls(d["btc_oi_24h_pct"])}">{pct(d["btc_oi_24h_pct"])}</span>'),
        ("BTC 펀딩비", fr(d["btc_fr"]), f'ETH <span class="num">{fr(d["eth_fr"])}</span>'),
        ("미국 10년물 국채", f'{s(d["us10y"], "{:.3f}")}%', "US 10Y 수익률"),
        ("달러 인덱스 DXY", s(d["dxy"]), f'당일 {s(d["dxy_low"])} ~ {s(d["dxy_high"])}'),
        ("VIX", s(d["vix"]), "변동성 지수"),
        ("S&P 500", s(d["spx"]), "스냅샷 최근값"),
        ("나스닥", s(d["ndx"]), "스냅샷 최근값"),
    ]
    stat_html = "\n".join(
        f'<div class="stat"><p class="stat-label">{lab}</p><p class="stat-value num">{val}</p><p class="stat-sub">{sub}</p></div>'
        for lab, val, sub in stats
    )
    crypto_rows = [
        ("가격 (USD)", usd(d["btc_usd"]), usd(d["eth_usd"])),
        ("24시간 변동", f'<span class="num{cls(d["btc_24h_pct"])}">{pct(d["btc_24h_pct"])}</span>', f'<span class="num{cls(d["eth_24h_pct"])}">{pct(d["eth_24h_pct"])}</span>'),
        ("당일(UTC) 고가 / 저가", f'{usd(d["btc_high"])} / {usd(d["btc_low"])}', f'{usd(d["eth_high"])} / {usd(d["eth_low"])}'),
        (f'원화 환산 (× {s(d["fx"])}원)', krw_short(d["btc_usd"], d["fx"]), krw_short(d["eth_usd"], d["fx"])),
        ("김치프리미엄 (업비트 기준)", f'<span class="num{cls(d["btc_kimp"])}">{pct(d["btc_kimp"])}</span>', f'<span class="num{cls(d["eth_kimp"])}">{pct(d["eth_kimp"])}</span>'),
        ("코인베이스 프리미엄", f'<span class="num{cls(d["btc_cbp"])}">{pct(d["btc_cbp"], 3)}</span>', f'<span class="num{cls(d["eth_cbp"])}">{pct(d["eth_cbp"], 3)}</span>'),
        ("바이낸스 24h 거래대금", bn_vol(d["btc_bn_vol"]), bn_vol(d["eth_bn_vol"])),
        ("업비트 24h 거래대금", up_vol(d["btc_up_vol"]), up_vol(d["eth_up_vol"])),
    ]
    crypto_table = "\n".join(f"            <tr><th scope=\"row\">{a}</th><td>{b}</td><td>{c}</td></tr>" for a, b, c in crypto_rows)

    lev_rows = [
        ("OKX 무기한 펀딩비", fr(d["btc_fr"]), fr(d["eth_fr"])),
        ("OKX 미결제약정 (OI)", oi_b(d["btc_oi"]), oi_b(d["eth_oi"])),
        ("OI 24시간 변동", f'<span class="num{cls(d["btc_oi_24h_pct"])}">{pct(d["btc_oi_24h_pct"])}</span>', f'<span class="num{cls(d["eth_oi_24h_pct"])}">{pct(d["eth_oi_24h_pct"])}</span>'),
        ("OKX 1시간 롱/숏 계좌비율", s(d["btc_ls"]), s(d["eth_ls"])),
        ("당일(UTC) 펀딩비 범위", f'{fr(d["btc_fr_low"])} ~ {fr(d["btc_fr_high"])}', f'{fr(d["eth_fr_low"])} ~ {fr(d["eth_fr_high"])}'),
    ]
    lev_table = "\n".join(f"            <tr><th scope=\"row\">{a}</th><td>{b}</td><td>{c}</td></tr>" for a, b, c in lev_rows)

    macro_rows = [
        ("미국 10년물 국채 금리", f'{s(d["us10y"], "{:.3f}")}%', "US 10Y"),
        ("달러 인덱스 (DXY)", s(d["dxy"]), f'당일(UTC) {s(d["dxy_low"])} ~ {s(d["dxy_high"])}'),
        ("VIX", s(d["vix"]), "공포지수"),
        ("S&P 500", s(d["spx"]), "미국 대형주 지수"),
        ("나스닥", s(d["ndx"]), "미국 기술주 지수"),
        ("코스피", s(d["kospi"]), "국내 지수"),
        ("코스닥", s(d["kosdaq"]), "국내 지수"),
        ("원/달러 환율", f'{s(d["fx"])}원', f'당일(UTC) {s(d["fx_low"])} ~ {s(d["fx_high"])}원'),
    ]
    macro_table = "\n".join(f"            <tr><th scope=\"row\">{a}</th><td>{b}</td><td>{c}</td></tr>" for a, b, c in macro_rows)

    ref_note = (
        f'24시간 변동은 약 24시간 전 스냅샷({d["ref_utc"]}) 대비 실측값입니다.' if d.get("ref_utc")
        else "24시간 전 스냅샷이 아직 없어 24시간 변동은 미확인으로 표기합니다."
    )

    body = f"""<body>

<div class="bg" aria-hidden="true">
  <div class="orb orb-1"></div>
  <div class="orb orb-2"></div>
  <div class="orb orb-3"></div>
  <div class="grid-lines"></div>
</div>

{header_html("../", "issue")}

<main id="top">

  <section class="b-hero wrap">
    <nav aria-label="현재 위치"><ol class="crumb"><li><a href="../../">Kevinshim</a></li><li><a href="../">시장 데이터 일지</a></li><li aria-current="page">{date} (UTC)</li></ol></nav>
    <span class="hero-badge"><span class="live-dot" aria-hidden="true"></span><span>UTC DATA LOG · {date}</span></span>
    <h1 class="b-title">{date} 시장 데이터 일지 — BTC·ETH 자금흐름 (UTC)</h1>
    <p class="b-tagline">김치프리미엄·OI·펀딩비·미국 국채·VIX·DXY 공개 수치 일일 기록</p>
    <p class="b-desc">공개 거래소·공개 API 스냅샷에서 확인한 1~3번 단순 수치만 그대로 정리했습니다. 4~5번 지표 요약(통계)과 유료 채널 전용 차트 원문은 공개하지 않으며, 모든 시각은 UTC 기준입니다.</p>
    <ul class="hero-chips">
      <li>기준 스냅샷 {d["snapshot_utc"]}</li>
      <li>공개 수치 1~3번만 수록</li>
      <li>김치프리미엄 · OI · 펀딩비</li>
      <li>미국 10년물 · DXY · VIX</li>
    </ul>
    {stamp}
  </section>

  <section class="section wrap" aria-label="핵심 지표">
    <div class="stat-grid">
{stat_html}
    </div>
  </section>

  <section id="crypto" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">01 · CRYPTO FLOW DATA</p>
      <h2 class="section-title">BTC·ETH 자금흐름 데이터 (1번 · 가격·거래대금·김치프리미엄)</h2>
      <p class="section-sub">거래소 공개 시세 스냅샷의 단순 사실 수치입니다. 김치프리미엄은 업비트 원화 시세와 바이낸스 달러 시세×환율의 차이, 코인베이스 프리미엄은 코인베이스와 바이낸스의 차이입니다.</p>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <caption>BTC · ETH 공개 시세 스냅샷 ({d["snapshot_utc"]})</caption>
        <thead><tr><th scope="col">지표</th><th scope="col">BTC</th><th scope="col">ETH</th></tr></thead>
        <tbody>
{crypto_table}
        </tbody>
      </table>
    </div>
    <p class="table-note">{ref_note} 고가·저가는 당일(UTC) 00:00 이후 수집된 스냅샷 범위입니다.</p>
  </section>

  <section id="leverage" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">02 · LEVERAGE DATA</p>
      <h2 class="section-title">김치프리미엄·OI·펀딩비 일일 브리핑 (2번 · 레버리지 지표)</h2>
      <p class="section-sub">OKX 무기한선물 공개 API의 펀딩비·미결제약정(OI)·1시간 롱/숏 계좌비율 스냅샷 수치입니다.</p>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <caption>OKX 무기한선물 공개 지표 ({d["snapshot_utc"]})</caption>
        <thead><tr><th scope="col">지표</th><th scope="col">BTC</th><th scope="col">ETH</th></tr></thead>
        <tbody>
{lev_table}
        </tbody>
      </table>
    </div>
    <p class="table-note">펀딩비는 정산 주기 펀딩률(%), OI는 USD 환산 미결제약정, 롱/숏은 OKX 1시간 계좌비율입니다. {ref_note}</p>
  </section>

  <section id="macro" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">03 · MACRO DATA</p>
      <h2 class="section-title">미국 국채·VIX·DXY 지표 요약 (3번 · 매크로·지수)</h2>
      <p class="section-sub">공개 시세 스냅샷에 마지막으로 확인된 값입니다. 휴장일에는 직전 거래일 값이 유지되며, 모든 시각은 UTC 기준입니다.</p>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <caption>매크로·지수 스냅샷 ({d["snapshot_utc"]})</caption>
        <thead><tr><th scope="col">지표</th><th scope="col">값</th><th scope="col">비고</th></tr></thead>
        <tbody>
{macro_table}
        </tbody>
      </table>
    </div>
  </section>

  <section id="locked" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">LOCKED · CHANNEL ONLY</p>
      <h2 class="section-title">4·5번 항목 — 🔒 채널 전용</h2>
      <p class="section-sub">이 페이지는 1~3번 공개 수치만 수록합니다. 아래 두 항목은 공개 페이지에 게시하지 않습니다.</p>
    </div>
    <div class="cta-grid">
      <div class="lock-card">
        <span class="lock-badge">🔒 채널 전용</span>
        <h3 class="lock-title">4. 지표 요약 (통계)</h3>
        <p class="lock-desc">지표 요약 (통계), 큰손·업종 자금 흐름 등 4번 항목의 본문은 공개 페이지에 수록하지 않습니다.</p>
        <ul class="lock-lines" aria-hidden="true"><li></li><li></li><li></li><li></li></ul>
      </div>
      <div class="lock-card">
        <span class="lock-badge">🔒 채널 전용</span>
        <h3 class="lock-title">5. 유료 채널 전용 차트·요약 (PNG)</h3>
        <p class="lock-desc">유료 채널로 자동 발송되는 요약 이미지와 원문은 공개 페이지에 수록하지 않습니다.</p>
        <ul class="lock-lines" aria-hidden="true"><li></li><li></li><li></li><li></li></ul>
      </div>
    </div>
  </section>

  <section id="channels" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">CHANNELS</p>
      <h2 class="section-title">데이터 채널 안내</h2>
      <p class="section-sub">무료 채널에서는 공개 요약을, 단방향 데이터 채널에서는 전체 자동 브리핑을 받을 수 있습니다. 공개 통계·데이터 안내이며 투자 자문이 아닙니다.</p>
    </div>
    {cta_html()}
  </section>

  <section id="lang" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">LANGUAGES</p>
      <h2 class="section-title">多言語 요약 — EN · 繁體中文 · 简体中文</h2>
      <p class="section-sub">같은 공개 수치를 영어·번체 중국어(홍콩·마카오·대만)·간체 중국어(싱가포르·말레이시아·해외 화교)로 짧게 요약했습니다.</p>
    </div>
    {lang_blocks_html()}
  </section>

  <section id="notice" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">NOTICE</p>
      <h2 class="section-title">공개 범위·출처 안내</h2>
    </div>
    <div class="panel">
      <ul class="notice-list">
        <li><strong>공개 범위</strong> — 1·2·3번 단순 사실·공개 수치만 수록합니다. 4번 지표 요약(통계)과 5번 유료 채널 전용 차트·요약 원문은 <strong>🔒 채널 전용</strong>으로 공개하지 않습니다.</li>
        <li><strong>시간 기준</strong> — 모든 날짜·시각은 UTC입니다.</li>
        <li><strong>출처</strong> — Binance·Coinbase·Upbit·OKX 공개 API와 Yahoo 공개 시세(지수·환율·VIX·DXY)에서 5분 간격으로 수집한 스냅샷입니다.</li>
        <li><strong>비투자자문</strong> — 본 페이지는 공개 데이터를 그대로 정리한 기록이며 투자 자문·권유가 아닙니다.</li>
        <li><strong>자동 생성</strong> — 이 일지는 공개 스냅샷 기록에서 자동 생성되며, 값은 기준 스냅샷 시점의 수치입니다.</li>
      </ul>
    </div>
    <p class="disclaimer" style="margin-top:14px">※ 본 채널은 공개 시장 데이터를 자동 집계·시각화한 통계 정보 서비스이며, 개별 종목 추천·투자 자문·매매 권유가 아닙니다. 모든 투자 판단과 책임은 이용자 본인에게 있습니다. · All times are UTC. This page is a public data record, not investment advice.</p>
  </section>

  <section class="section wrap" aria-label="일지 목록">
    <nav class="pager">
      <a href="../">← 시장 데이터 일지 목록</a>
      <a href="{SITE}/">Kevinshim 홈 →</a>
    </nav>
  </section>

</main>

{footer_html("../", f'Kevinshim 시장 데이터 일지 · {date} (UTC) · 공개 데이터 기록')}
<script type="application/json" id="briefing-data">{json.dumps(d, ensure_ascii=False, separators=(",", ":"))}</script>
</body>
</html>
"""
    return head + "\n" + body


def render_index(issues: list[dict]) -> str:
    """issues: newest first (dicts as stored in briefing-data)."""
    canonical = f"{SITE}/briefings/"
    title = "Kevinshim 시장 데이터 일지 — BTC·ETH 자금흐름 데이터 · 김치프리미엄·OI·펀딩비 일일 브리핑 (UTC)"
    desc = "매일 UTC 스냅샷 기준으로 공개하는 BTC·ETH 자금흐름 데이터 일지. BTC·ETH 가격, 김치프리미엄, 미결제약정(OI), 펀딩비, 미국 국채·VIX·DXY 지표 요약을 공개 수치만 수록합니다."
    bc = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Kevinshim", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": "시장 데이터 일지", "item": canonical},
        ],
    }
    coll = {
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": "Kevinshim 시장 데이터 일지",
        "description": desc,
        "url": canonical,
        "inLanguage": "ko",
        "isPartOf": {"@type": "WebSite", "name": "Kevinshim", "url": f"{SITE}/"},
        "mainEntity": {
            "@type": "ItemList",
            "name": "BTC·ETH 자금흐름 데이터 일지 (UTC)",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": f'{it["date"]} BTC·ETH 자금흐름 데이터 일지 (UTC)',
                 "url": f'{SITE}/briefings/{it["date"]}/'}
                for i, it in enumerate(issues)
            ],
        },
    }
    head = page_head(
        title=title, desc=desc, canonical=canonical, css_href="./briefings.css",
        icon_href="../favicon.svg", og_type="website", jsonld_list=[bc, coll],
        alternates=[
            ("zh-Hant", f"{SITE}/zh-hant/"),
            ("zh-Hans", f"{SITE}/zh-hans/"),
            ("ko", f"{SITE}/briefings/"),
            ("x-default", f"{SITE}/briefings/"),
        ],
    )
    if issues:
        cards = []
        for it in issues:
            kimp_txt = "미확인" if it.get("btc_kimp") is None else f'김프 {pct(it["btc_kimp"])}'
            fr_txt = "미확인" if it.get("btc_fr") is None else f'펀딩비 {fr(it["btc_fr"])}'
            u10 = "미확인" if it.get("us10y") is None else f'US10Y {it["us10y"]:.3f}%'
            vix = "미확인" if it.get("vix") is None else f'VIX {it["vix"]:.2f}'
            cards.append(
                f'<li class="issue-card">\n'
                f'  <div class="issue-head"><p class="issue-date"><a href="./{it["date"]}/">{it["date"]} (UTC)</a></p>'
                f'<p class="issue-meta">기준 스냅샷 {it.get("snapshot_utc", "")}</p></div>\n'
                f'  <ul class="issue-figs">'
                f'<li>BTC {usd(it.get("btc_usd"))} <span class="num{cls(it.get("btc_24h_pct"))}">{pct(it.get("btc_24h_pct"))}</span></li>'
                f'<li>ETH {usd(it.get("eth_usd"))} <span class="num{cls(it.get("eth_24h_pct"))}">{pct(it.get("eth_24h_pct"))}</span></li>'
                f'<li>{kimp_txt}</li><li>{fr_txt}</li><li>{u10}</li><li>{vix}</li></ul>\n'
                f'  <div class="issue-actions"><a class="btn btn-primary btn-sm" href="./{it["date"]}/">일지 보기 →</a></div>\n'
                f'</li>'
            )
        issue_html = '<ul class="issue-list">\n' + "\n".join(cards) + "\n</ul>"
    else:
        issue_html = '<p class="empty-card">아직 발행된 일지가 없습니다.</p>'

    latest = issues[0] if issues else None
    foot_note = "Kevinshim 시장 데이터 일지 · UTC 공개 데이터 기록"
    if latest:
        foot_note += f' · 최신 {latest["date"]} (UTC)'

    body = f"""<body>

<div class="bg" aria-hidden="true">
  <div class="orb orb-1"></div>
  <div class="orb orb-2"></div>
  <div class="orb orb-3"></div>
  <div class="grid-lines"></div>
</div>

{header_html("./", "index")}

<main id="top">

  <section class="b-hero wrap">
    <nav aria-label="현재 위치"><ol class="crumb"><li><a href="../">Kevinshim</a></li><li aria-current="page">시장 데이터 일지</li></ol></nav>
    <span class="hero-badge"><span class="live-dot" aria-hidden="true"></span><span>UTC DAILY DATA LOG</span></span>
    <h1 class="b-title">Kevinshim 시장 데이터 일지</h1>
    <p class="b-tagline">BTC·ETH 자금흐름 데이터 · 김치프리미엄·OI·펀딩비 일일 브리핑 · 미국 국채·VIX·DXY 지표 요약 (UTC)</p>
    <p class="b-desc">매일 UTC 스냅샷 기준으로 공개하는 시장 데이터 일지입니다. 공개 거래소·공개 API에서 확인한 1~3번 단순 수치만 수록하고, 4~5번 지표 요약(통계)과 유료 채널 전용 차트 원문은 공개하지 않습니다.</p>
    <ul class="hero-chips">
      <li>UTC 기준</li>
      <li>공개 수치 1~3번만 수록</li>
      <li>김치프리미엄 · OI · 펀딩비</li>
      <li>비투자자문</li>
    </ul>
    <div class="hero-actions" style="margin-top:20px">
      {f'<a class="btn btn-primary" href="./{latest["date"]}/">최신 일지 {latest["date"]} (UTC) 보기 →</a>' if latest else ''}
      <a class="btn btn-ghost" href="{SITE}/rss.xml">RSS 구독</a>
    </div>
  </section>

  <section id="issues" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">ARCHIVE</p>
      <h2 class="section-title">일지 목록 — UTC 날짜별 1장</h2>
      <p class="section-sub">날짜를 누르면 그날의 공개 수치 일지로 이동합니다. 모든 날짜·시각은 UTC입니다.</p>
    </div>
    {issue_html}
  </section>

  <section id="channels" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">CHANNELS</p>
      <h2 class="section-title">데이터 채널 안내</h2>
      <p class="section-sub">무료 채널에서는 공개 요약을, 단방향 데이터 채널에서는 전체 자동 브리핑을 받을 수 있습니다. 공개 통계·데이터 안내이며 투자 자문이 아닙니다.</p>
    </div>
    {cta_html()}
  </section>

  <section id="lang" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">LANGUAGES</p>
      <h2 class="section-title">多言語 요약 — EN · 繁體中文 · 简体中文</h2>
      <p class="section-sub">같은 공개 수치를 영어·번체 중국어(홍콩·마카오·대만)·간체 중국어(싱가포르·말레이시아·해외 화교)로 짧게 요약했습니다.</p>
    </div>
    {lang_blocks_html()}
    <p class="table-note" style="margin-top:14px">전체 언어 허브 — <a href="../zh-hant/">繁體中文（香港・澳門・台灣）</a> · <a href="../zh-hans/">简体中文（新加坡・马来西亚・海外华人）</a></p>
  </section>

  <section id="notice" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">NOTICE</p>
      <h2 class="section-title">공개 범위·출처 안내</h2>
    </div>
    <div class="panel">
      <ul class="notice-list">
        <li><strong>공개 범위</strong> — 1·2·3번 단순 사실·공개 수치만 수록합니다. 4번 지표 요약(통계)과 5번 유료 채널 전용 차트·요약 원문은 <strong>🔒 채널 전용</strong>으로 공개하지 않습니다.</li>
        <li><strong>시간 기준</strong> — 모든 날짜·시각은 UTC입니다.</li>
        <li><strong>출처</strong> — Binance·Coinbase·Upbit·OKX 공개 API와 Yahoo 공개 시세(지수·환율·VIX·DXY)에서 5분 간격으로 수집한 스냅샷입니다.</li>
        <li><strong>비투자자문</strong> — 본 페이지는 공개 데이터를 그대로 정리한 기록이며 투자 자문·권유가 아닙니다.</li>
        <li><strong>자동 발행</strong> — 일지는 UTC 날짜마다 1장 자동 생성됩니다.</li>
      </ul>
    </div>
    <p class="disclaimer" style="margin-top:14px">※ 본 채널은 공개 시장 데이터를 자동 집계·시각화한 통계 정보 서비스이며, 개별 종목 추천·투자 자문·매매 권유가 아닙니다. 모든 투자 판단과 책임은 이용자 본인에게 있습니다. · All times are UTC. This page is a public data record, not investment advice.</p>
  </section>

</main>

{footer_html("./", foot_note)}
</body>
</html>
"""
    return head + "\n" + body


# --------------------------------------------------------------------------- IO helpers
def read_text(path: str) -> str | None:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except FileNotFoundError:
        return None


def write_text(path: str, content: str) -> bool:
    """Returns True when the file content changed."""
    old = read_text(path)
    if old == content:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    return True


ISSUE_DATA_RE = re.compile(
    r'<script type="application/json" id="briefing-data">(\{.*?\})</script>', re.S
)


def collect_issues(briefings_dir: str) -> list[dict]:
    issues = []
    if not os.path.isdir(briefings_dir):
        return issues
    for name in sorted(os.listdir(briefings_dir), reverse=True):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", name):
            continue
        txt = read_text(os.path.join(briefings_dir, name, "index.html"))
        if not txt:
            continue
        m = ISSUE_DATA_RE.search(txt)
        if not m:
            continue
        try:
            d = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict) and d.get("date"):
            issues.append(d)
    issues.sort(key=lambda x: x["date"], reverse=True)
    return issues


def update_sitemap(text: str, entries: list[tuple[str, str]]) -> str:
    """entries: [(url, lastmod)] — update lastmod if present else append before </urlset>."""
    if text is None:
        raise SystemExit("sitemap.xml 이 없습니다")
    out = text
    blocks = list(re.finditer(r"  <url>\n(.*?)\n  </url>", out, re.S))
    for url, lastmod in entries:
        found = False
        for m in blocks:
            if f"<loc>{url}</loc>" in m.group(1):
                found = True
                blk = m.group(0)
                new_blk = re.sub(r"<lastmod>.*?</lastmod>", f"<lastmod>{lastmod}</lastmod>", blk)
                out = out.replace(blk, new_blk)
                break
        if not found:
            add = f"  <url>\n    <loc>{url}</loc>\n    <lastmod>{lastmod}</lastmod>\n  </url>\n"
            out = out.replace("</urlset>", add + "</urlset>")
    return out


def rfc822(ts: float) -> str:
    return utc(ts).strftime("%a, %d %b %Y %H:%M:%S GMT")


def update_rss(text: str, issue_url: str, *, title: str, desc: str, ts: float) -> str:
    if text is None:
        raise SystemExit("rss.xml 이 없습니다")
    out = text
    # lastBuildDate
    new_lbd = f"    <lastBuildDate>{rfc822(ts)}</lastBuildDate>"
    if re.search(r"    <lastBuildDate>.*?</lastBuildDate>", out):
        out = re.sub(r"    <lastBuildDate>.*?</lastBuildDate>", new_lbd, out, count=1)
    # remove an existing item with the same link (재생성 시)
    out = re.sub(
        r"    <item>\n(?:(?!    </item>).)*?<link>" + re.escape(issue_url) + r"</link>.*?    </item>\n",
        "", out, flags=re.S,
    )
    item = (
        f"    <item>\n"
        f"      <title>{html.escape(title)}</title>\n"
        f"      <link>{issue_url}</link>\n"
        f"      <guid isPermaLink=\"true\">{issue_url}</guid>\n"
        f"      <pubDate>{rfc822(ts)}</pubDate>\n"
        f"      <description>{html.escape(desc)}</description>\n"
        f"    </item>\n"
    )
    # lastBuildDate 줄 바로 뒤(아이템 목록 맨 앞)에 삽입
    m = re.search(r"(    <lastBuildDate>.*?</lastBuildDate>\n)", out)
    if not m:
        raise SystemExit("rss.xml 에 lastBuildDate 가 없습니다")
    out = out[: m.end()] + item + out[m.end():]
    return out


def find_indexnow_key(repo: str) -> str:
    for name in sorted(os.listdir(repo)):
        if re.fullmatch(r"[0-9a-fA-F]{32}\.txt", name):
            stem = name[:-4]
            content = (read_text(os.path.join(repo, name)) or "").strip()
            if content == stem:
                return stem
    raise SystemExit("루트에 32자 IndexNow 키 파일(<key>.txt, 내용=키)이 없습니다")


def indexnow_ping(key: str, urls: list[str], *, dry_run: bool) -> int:
    urls = list(dict.fromkeys(urls))
    payload = {
        "host": "gmtdanuri24.github.io",
        "key": key,
        "keyLocation": f"{SITE}/{key}.txt",
        "urlList": urls,
    }
    if dry_run:
        print("[indexnow] DRY-RUN payload:", json.dumps(payload, ensure_ascii=False))
        return 0
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        INDEXNOW_ENDPOINT, data=body, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8",
                 "User-Agent": "kevinshim-site-indexnow/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            status = r.status
            text = r.read().decode("utf-8", "replace")[:300]
    except urllib.error.HTTPError as e:
        status = e.code
        text = e.read().decode("utf-8", "replace")[:300]
    except Exception as e:  # noqa: BLE001
        print(f"[indexnow] ERROR {type(e).__name__}: {e}")
        return 1
    print(f"[indexnow] POST {len(urls)} urls → HTTP {status} {text.strip()}")
    return 0 if status in (200, 202) else 1


def git_push(repo: str, paths: list[str], message: str) -> int:
    def run(args):
        p = subprocess.run(args, cwd=repo, capture_output=True, text=True)
        if p.returncode != 0:
            print(f"[git] FAILED: {' '.join(args)}\n{p.stdout}\n{p.stderr}")
        return p.returncode

    if run(["git", "add", "--"] + paths) != 0:
        return 1
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo).returncode == 0:
        print("[git] no staged changes — skip commit/push")
        return 0
    if run(["git", "commit", "-m", message]) != 0:
        return 1
    if run(["git", "push", "origin", "HEAD:main"]) != 0:
        return 1
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    print(f"[git] pushed {head[:7]} — {message}")
    return 0


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description="Kevinshim 시장 데이터 일지 일일 발행 + IndexNow 핑")
    ap.add_argument("--history", default=DEFAULT_HISTORY, help="history.jsonl 경로 (실측 스냅샷)")
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    help="kevinshim-site 저장소 루트 (기본: 스크립트 상위 폴더)")
    ap.add_argument("--write", action="store_true", help="파일 쓰기 실행 (없으면 dry-run)")
    ap.add_argument("--dry-run", action="store_true", help="파일 쓰기·핑 없이 계획만 출력 (기본값, --write 보다 우선)")
    ap.add_argument("--force", action="store_true", help="같은 날짜 일지가 이미 있어도 다시 생성")
    ap.add_argument("--indexnow", action="store_true", help="발행 후 IndexNow POST 핑")
    ap.add_argument("--ping-only", action="store_true", help="생성 없이 최신 호+목록 IndexNow 핑만")
    ap.add_argument("--git-push", action="store_true", help="발행 후 git add/commit/push (main)")
    ap.add_argument("--extra-url", action="append", default=[], help="IndexNow urlList 에 추가할 URL (반복 가능)")
    args = ap.parse_args()
    if args.dry_run:
        args.write = False

    repo = os.path.abspath(args.repo)
    if not os.path.exists(args.history):
        print(f"ERROR: history 파일이 없습니다: {args.history}")
        return 1
    rows = load_rows(args.history)
    if not rows:
        print("ERROR: history 스냅샷이 비어 있습니다")
        return 1
    d = compute_issue(rows)
    date = d["date"]
    briefings_dir = os.path.join(repo, "briefings")
    issue_path = os.path.join(briefings_dir, date, "index.html")
    index_path = os.path.join(briefings_dir, "index.html")
    sitemap_path = os.path.join(repo, "sitemap.xml")
    rss_path = os.path.join(repo, "rss.xml")
    key = find_indexnow_key(repo)
    issue_url = f"{SITE}/briefings/{date}/"
    index_url = f"{SITE}/briefings/"

    print(f"[data] snapshot={d['snapshot_utc']} · day={date} · rows_today={d['day_count']}")
    print(f"[data] BTC {usd(d['btc_usd'])} ({pct(d['btc_24h_pct'])}) · ETH {usd(d['eth_usd'])} ({pct(d['eth_24h_pct'])}) · "
          f"KIMP BTC {pct(d['btc_kimp'])} · FR BTC {fr(d['btc_fr'])} · US10Y {d['us10y']} · DXY {d['dxy']} · VIX {d['vix']} · "
          f"S&P500 {d['spx']} · NDX {d['ndx']}")

    if args.ping_only:
        existing = collect_issues(briefings_dir)
        latest_url = f"{SITE}/briefings/{existing[0]['date']}/" if existing else issue_url
        urls = list(dict.fromkeys([latest_url, index_url] + args.extra_url))
        return indexnow_ping(key, urls, dry_run=not args.write)

    exists = os.path.exists(issue_path)
    if exists and not args.force:
        print(f"[noop] {date} 일지가 이미 있습니다 → 변경 없음 (재생성하려면 --force)")
        return 0

    issue_html = render_issue(d)
    old_issue = read_text(issue_path)
    issues_after = collect_issues(briefings_dir)
    # 이번 호를 반영한 목록 (파일 쓰기 전에 미리 계산)
    merged = {x["date"]: x for x in issues_after}
    merged[date] = d
    issues_sorted = [merged[k] for k in sorted(merged, reverse=True)]
    index_html = render_index(issues_sorted)

    sitemap_old = read_text(sitemap_path)
    sitemap_new = update_sitemap(sitemap_old, [(index_url, date), (issue_url, date)])

    rss_old = read_text(rss_path)
    rss_title = f"{date} BTC·ETH 자금흐름 데이터 일지 (UTC) — BTC {usd(d['btc_usd'])} · ETH {usd(d['eth_usd'])} · 김프 {pct(d['btc_kimp'])} | Kevinshim"
    rss_desc = (
        f"{d['snapshot_utc']} 스냅샷 · BTC {usd(d['btc_usd'])} ({pct(d['btc_24h_pct'])}) · ETH {usd(d['eth_usd'])} ({pct(d['eth_24h_pct'])}) · "
        f"김치프리미엄 BTC {pct(d['btc_kimp'])} · BTC 펀딩비 {fr(d['btc_fr'])} · BTC OI {oi_b(d['btc_oi'])} · "
        f"US 10Y {d['us10y']}% · DXY {d['dxy']} · VIX {d['vix']} · S&P 500 {s(d['spx'])} · 나스닥 {s(d['ndx'])}. "
        f"공개 수치(1~3번)만 수록, 모든 시각 UTC, 투자 자문 아님."
    )
    rss_new = update_rss(rss_old, issue_url, title=rss_title, desc=rss_desc, ts=d["ts"])

    plan = {
        "issue": (issue_path, issue_html, old_issue),
        "index": (index_path, index_html, read_text(index_path)),
        "sitemap": (sitemap_path, sitemap_new, sitemap_old),
        "rss": (rss_path, rss_new, rss_old),
    }
    changed = [k for k, (_, new, old) in plan.items() if new != old]
    print(f"[plan] {date} issue → {issue_url}")
    for k, (p, _, _) in plan.items():
        print(f"[plan]   {k:8s} {'CHANGE' if k in changed else 'unchanged'}  {os.path.relpath(p, repo)}")

    if not args.write:
        print("[dry-run] 파일을 쓰지 않았습니다. 쓰려면 --write 를 붙이세요.")
        indexnow_ping(key, [issue_url, index_url] + args.extra_url, dry_run=True)
        return 0

    for k in changed:
        p, new, _ = plan[k]
        write_text(p, new)
    print(f"[write] wrote {len(changed)} file(s): {', '.join(changed) if changed else 'none'}")

    if args.git_push:
        msg = f"seo: daily market data journal {date} (UTC) — briefings/{date}/ + sitemap/rss"
        rc = git_push(repo, ["briefings", "sitemap.xml", "rss.xml"], msg)
        if rc != 0:
            return rc

    if args.indexnow:
        rc = indexnow_ping(key, [issue_url, index_url] + args.extra_url, dry_run=False)
        if rc != 0:
            return rc
    return 0


if __name__ == "__main__":
    sys.exit(main())
