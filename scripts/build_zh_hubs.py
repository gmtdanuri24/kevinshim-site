#!/usr/bin/env python3
"""Kevinshim 公開市場數據摘要 — 繁體中文(zh-Hant) / 简体中文(zh-Hans) 허브 2장 생성기.

- 입력: 최신 `briefings/<YYYY-MM-DD>/index.html` 안의 `<script id="briefing-data">` 실측 스냅샷 JSON.
- 출력: `zh-hant/index.html` (lang=zh-Hant), `zh-hans/index.html` (lang=zh-Hans).
- 공개 범위: 1·2·3번 공개 수치만. 4·5번 해석·판단·채널 전용 차트는 담지 않는다.
- 안전선: 추천·제휴 링크·성과 약속·가격 방향 예측·주문 권유·유도 문구 0건, 시간은 UTC만, 실명·연락처 0건.
- hreflang: zh-Hant ↔ zh-Hans ↔ ko(/briefings/) ↔ x-default(/briefings/) 양방향.

사용 예
  python3 scripts/build_zh_hubs.py                 # 최신 호 기준으로 두 장을 다시 쓴다
  python3 scripts/build_zh_hubs.py --date 2026-12-31
  python3 scripts/build_zh_hubs.py --dry-run       # 파일 쓰지 않고 계획만
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys

SITE = "https://gmtdanuri24.github.io/kevinshim-site"
FREE_LINK = "https://t.me/+9uzPZyR6TO9iY2E1"
PRO_LINK = "https://t.me/+bBbGcNDG9OYyNmJl"
CSP = (
    "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; manifest-src 'self'; media-src 'none'; "
    "frame-src 'none'; base-uri 'self'; form-action 'none'; object-src 'none'; upgrade-insecure-requests"
)
SPECULATION = '{"prefetch":[{"where":{"href_matches":"/kevinshim-site/*"},"eagerness":"moderate"}]}'
ALTERNATES = (
    ("zh-Hant", f"{SITE}/zh-hant/"),
    ("zh-Hans", f"{SITE}/zh-hans/"),
    ("ko", f"{SITE}/briefings/"),
    ("x-default", f"{SITE}/briefings/"),
)

BRAND_SVG = (
    '<svg viewBox="0 0 32 32" aria-hidden="true">'
    '<defs><linearGradient id="g-brand" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#34d399"/>'
    '</linearGradient></defs>'
    '<rect width="32" height="32" rx="9" fill="url(#g-brand)"/>'
    '<path d="M10.5 8v16M10.5 16.5l7.5-8.5M13.8 15.2L19 24" fill="none" stroke="#04121a" '
    'stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
THEME_BUTTON = (
    '<button type="button" class="theme-btn" id="theme-toggle" aria-label="主題切換">'
    '<svg class="icon-sun" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4 1.4"/></svg>'
    '<svg class="icon-moon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M21 12.8A8.5 8.5 0 1 1 11.2 3a6.6 6.6 0 0 0 9.8 9.8z"/></svg>'
    '</button>'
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
    if (btn) btn.setAttribute('aria-label', theme === 'dark' ? '切換為淺色' : '切換為深色');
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

ISSUE_DATA_RE = re.compile(r'<script type="application/json" id="briefing-data">(\{.*?\})</script>', re.S)


# --------------------------------------------------------------------------- data
def latest_date(repo: str) -> str:
    bdir = os.path.join(repo, "briefings")
    dates = [n for n in os.listdir(bdir) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", n)]
    if not dates:
        raise SystemExit("briefings/ 아래에 일지가 없습니다")
    return sorted(dates)[-1]


def load_issue(repo: str, date: str) -> dict:
    p = os.path.join(repo, "briefings", date, "index.html")
    m = ISSUE_DATA_RE.search(open(p, encoding="utf-8").read())
    if not m:
        raise SystemExit(f"briefing-data 를 찾지 못했습니다: {p}")
    return json.loads(m.group(1))


# --------------------------------------------------------------------------- format
def usd(v):
    return "—" if v is None else f"${v:,.2f}"


def pct(v, dec=2):
    return "—" if v is None else f"{v:+.{dec}f}%"


def fr(v):
    return "—" if v is None else f"{v:+.4f}%"


def cls(v):
    if v is None or v == 0:
        return ""
    return " up" if v > 0 else " down"


def num(v, dec=2):
    return "—" if v is None else f"{v:,.{dec}f}"


def krw_money(usd_v, fx, lang):
    """KRW 환산 — 한국어 일지와 같은 반올림(억 원 단위 / 만 원 단위) 규칙."""
    if usd_v is None or not fx:
        return "—"
    krw = usd_v * fx
    if krw >= 1e8:
        s = f"{krw / 1e8:.2f}"
        return f"{s} 億韓元" if lang == "zh-hant" else f"{s} 亿韩元"
    s = f"{krw / 1e4:,.0f}"
    return f"{s} 萬韓元" if lang == "zh-hant" else f"{s} 万韩元"


def bn_vol(v):
    return "—" if v is None else f"${v / 1e9:.2f}B"


def up_vol(v, lang):
    if v is None:
        return "—"
    s = f"{v / 1e8:,.1f}"
    return f"{s} 億韓元" if lang == "zh-hant" else f"{s} 亿韩元"


# --------------------------------------------------------------------------- text
TEXT = {
    "zh-hant": {
        "lang": "zh-Hant",
        "dir": "zh-hant",
        "name": "公開市場數據摘要（繁體中文）",
        "h1": "Kevinshim 公開市場數據摘要",
        "title": "Kevinshim 公開市場數據摘要（繁體中文）— BTC・ETH 資金流、韓國溢價、OI、資金費率（UTC）",
        "desc": (
            "{snap} 公開快照：BTC・ETH 價格、韓國溢價（Kimchi Premium）、未平倉合約（OI）、資金費率、"
            "美國 10 年期公債殖利率、DXY、VIX、S&P 500、納斯達克等公開數值摘要。公開數據整理，非投資建議。"
        ),
        "keywords": (
            "BTC資金流, 加密貨幣市場數據, 全球宏觀經濟, 美債殖利率, 韓國溢價, 未平倉合約 OI, 資金費率, VIX, DXY, "
            "比特幣, 以太幣, 公開數據摘要, UTC"
        ),
        "og_locale": "zh_TW",
        "og_alt": ["zh_CN", "ko_KR"],
        "og_site": "Kevinshim 公開市場數據摘要",
        "nav_aria": "公開市場數據摘要",
        "nav_self": "繁體中文",
        "nav_other": "简体中文",
        "nav_log": "市場數據日誌",
        "nav_home": "Kevinshim 首頁",
        "crumb_cur": "公開市場數據摘要 · 繁體中文",
        "badge": "UTC PUBLIC DATA HUB · {date}",
        "tagline": "BTC・ETH 資金流數據 · 韓國溢價・未平倉合約・資金費率 · 美國公債殖利率・VIX・DXY（UTC）",
        "hero_desc": "每日 UTC 公開快照的市場數據摘要，以繁體中文整理。只收錄公開 API 可確認的 1–3 號單純事實數值，4–5 號解讀與頻道專用圖表不對外公開。",
        "chips": ["UTC 基準", "公開數值 1–3 號", "韓國溢價・OI・資金費率", "非投資建議"],
        "stamp_snap": "基準快照",
        "stamp_day": "當日（UTC）快照 **{n} 個** · {first} ~ {last}",
        "stamp_src": "來源 **Binance · Coinbase · Upbit · OKX 公開 API · Yahoo 公開行情**",
        "stat_btc": "BTC 價格",
        "stat_eth": "ETH 價格",
        "stat_kimp": "韓國溢價（BTC）",
        "stat_oi": "BTC 未平倉合約 OI",
        "stat_fr": "BTC 資金費率",
        "stat_us10y": "美國 10 年期公債",
        "stat_us10y_sub": "US 10Y 殖利率",
        "stat_dxy": "美元指數 DXY",
        "stat_dxy_sub": "當日 {lo} ~ {hi}",
        "stat_vix": "VIX",
        "stat_vix_sub": "波動率指數",
        "stat_spx": "S&P 500",
        "stat_snap_sub": "快照最新值",
        "stat_ndx": "納斯達克",
        "h24": "24h",
        "eth_label": "ETH",
        # 01
        "s1_eyebrow": "01 · CRYPTO FLOW DATA",
        "s1_title": "BTC・ETH 資金流數據（1 號 · 價格・成交額・韓國溢價）",
        "s1_sub": "公開行情快照的單純事實數值。韓國溢價為 Upbit 韓元價格與 Binance 美元價格×匯率之差，Coinbase 溢價為 Coinbase 與 Binance 之差。",
        "s1_cap": "BTC · ETH 公開行情快照（{snap}）",
        "th_metric": "指標",
        "row_price": "價格（USD）",
        "row_24h": "24 小時變動",
        "row_hl": "當日（UTC）最高 / 最低",
        "row_krw": "韓元換算（× {fx} 韓元）",
        "row_kimp": "韓國溢價（Upbit 基準）",
        "row_cbp": "Coinbase 溢價",
        "row_bnv": "Binance 24 小時成交額",
        "row_upv": "Upbit 24 小時成交額",
        "s1_note": "24 小時變動為與約 24 小時前快照（{ref}）相比的實測值。最高・最低為當日（UTC）00:00 之後所收集快照的範圍。",
        # 02
        "s2_eyebrow": "02 · LEVERAGE DATA",
        "s2_title": "韓國溢價・OI・資金費率摘要（2 號 · 槓桿指標）",
        "s2_sub": "OKX 永續合約公開 API 的資金費率、未平倉合約（OI）、1 小時多空帳戶比快照數值。",
        "s2_cap": "OKX 永續合約公開指標（{snap}）",
        "row_fr": "OKX 永續資金費率",
        "row_oi": "OKX 未平倉合約（OI）",
        "row_oi24": "OI 24 小時變動",
        "row_ls": "OKX 1 小時多空帳戶比",
        "row_frr": "當日（UTC）資金費率範圍",
        "s2_note": "資金費率為結算週期的費率（%），OI 為 USD 換算的未平倉合約，多空比為 OKX 1 小時帳戶比。24 小時變動為與約 24 小時前快照（{ref}）相比的實測值。",
        # 03
        "s3_eyebrow": "03 · MACRO DATA",
        "s3_title": "美國公債・VIX・DXY 指標摘要（3 號 · 宏觀・指數）",
        "s3_sub": "公開行情快照中最後確認到的數值。休市日維持上一交易日數值，所有日期與時間均為 UTC。",
        "s3_cap": "宏觀・指數快照（{snap}）",
        "th_value": "數值",
        "th_note": "備註",
        "row_us10y": "美國 10 年期公債殖利率",
        "row_us10y_n": "US 10Y",
        "row_dxy": "美元指數（DXY）",
        "row_dxy_n": "當日（UTC）{lo} ~ {hi}",
        "row_vix_n": "波動率指數",
        "row_spx": "S&P 500",
        "row_spx_n": "美國大型股指數",
        "row_ndx": "納斯達克",
        "row_ndx_n": "美國科技股指數",
        "row_kospi": "KOSPI",
        "row_kospi_n": "韓國指數",
        "row_kosdaq": "KOSDAQ",
        "row_kosdaq_n": "韓國指數",
        "row_fx": "韓元／美元匯率",
        "row_fx_n": "當日（UTC）{lo} ~ {hi} 韓元",
        # daily log
        "log_eyebrow": "DAILY LOG",
        "log_title": "每日 UTC 日誌（韓文原文）",
        "log_sub": "同一快照的完整表格與每日歷史收錄於每日 UTC 日誌。日誌每日 UTC 1 篇自動發佈。",
        "log_btn1": "查看 {date} 日誌 →",
        "log_btn2": "每日日誌列表",
        # channels
        "ch_eyebrow": "CHANNELS",
        "ch_title": "數據頻道說明",
        "ch_sub": "免費頻道提供公開摘要，單向數據頻道提供完整自動簡報。以上皆為公開統計・數據資訊，非投資建議。",
        "free_badge": "FREE CHANNEL",
        "free_title": "Kevinshim AI Factory · 免費頻道",
        "free_desc": "透過 Telegram 免費頻道接收每日 UTC 公開數據摘要與更新消息。只需 Telegram 帳號即可加入。",
        "free_btn": "開啟免費頻道",
        "pro_badge": "PRO · 300 STARS",
        "pro_title": "Kevinshim Pro Signals · 單向數據頻道",
        "pro_desc": "Telegram Stars 300 訂閱 · 單向公開統計資訊頻道（無對話）。發送完整自動簡報與摘要圖片。公開數據統計資訊，非投資建議或招攬。",
        "pro_btn": "查看單向頻道",
        # lang
        "lang_eyebrow": "LANGUAGES",
        "lang_title": "語言版本",
        "lang_sub": "同一份公開數值的三種語言入口以 hreflang 相互連結。",
        "lang1_tag": "繁體中文 · 香港 · 澳門 · 台灣",
        "lang1_desc": "本頁。BTC 資金流・宏觀數據・加密貨幣日報・美債殖利率 的繁體中文摘要。",
        "lang1_btn": "目前頁面",
        "lang2_tag": "简体中文 · 新加坡 · 马来西亚 · 海外华人",
        "lang2_desc": "BTC 资金流・宏观数据・加密货币日报・美债收益率 的简体中文摘要。",
        "lang2_btn": "前往简体中文页面 →",
        "lang3_tag": "한국어 · 한국어 원문 일지",
        "lang3_desc": "Kevinshim 시장 데이터 일지 — 같은 스냅샷의 한국어 원문 표와 일별 목록.",
        "lang3_btn": "한국어 일지 보기 →",
        # notice
        "nt_eyebrow": "NOTICE",
        "nt_title": "公開範圍・來源說明",
        "nt_scope": "**公開範圍** — 只收錄 1・2・3 號單純事實與公開數值。4 號解讀・判斷與 5 號頻道專用圖表原文以 **🔒 頻道專用** 為由不公開。",
        "nt_time": "**時間基準** — 所有日期與時間均為 UTC。",
        "nt_src": "**資料來源** — Binance・Coinbase・Upbit・OKX 公開 API 與 Yahoo 公開行情（指數・匯率・VIX・DXY）每 5 分鐘取樣的快照。",
        "nt_na": "**非投資建議** — 本頁僅為公開數據的整理記錄，非投資建議或招攬。",
        "nt_auto": "**自動發佈** — 每日 UTC 日誌由公開快照自動產生。",
        "disclaimer": "本頁為公開數據摘要，非投資建議。 · 公開數據摘要 · 非投資建議 · UTC 基準",
        "f_home": "Kevinshim 首頁",
        "f_log": "市場數據日誌",
        "f_other": "简体中文",
        "f_privacy": "個人資料處理方針",
        "f_terms": "使用條款",
        "f_note": "Kevinshim 公開市場數據摘要（繁體中文） · UTC 公開數據記錄 · 最新 {date} (UTC)",
        "ld_name": "Kevinshim 公開市場數據摘要（繁體中文）",
        "ld_about": ["BTC", "ETH", "韓國溢價", "未平倉合約 OI", "資金費率", "美國 10 年期公債殖利率", "VIX", "DXY", "S&P 500", "納斯達克"],
    },
    "zh-hans": {
        "lang": "zh-Hans",
        "dir": "zh-hans",
        "name": "公开市场数据摘要（简体中文）",
        "h1": "Kevinshim 公开市场数据摘要",
        "title": "Kevinshim 公开市场数据摘要（简体中文）— BTC・ETH 资金流、韩国溢价、OI、资金费率（UTC）",
        "desc": (
            "{snap} 公开快照：BTC・ETH 价格、韩国溢价（Kimchi Premium）、未平仓合约（OI）、资金费率、"
            "美国 10 年期公债收益率、DXY、VIX、S&P 500、纳斯达克等公开数值摘要。公开数据整理，非投资建议。"
        ),
        "keywords": (
            "BTC资金流, 加密货币市场数据, 全球宏观经济, 美债收益率, 韩国溢价, 未平仓合约 OI, 资金费率, VIX, DXY, "
            "比特币, 以太币, 公开数据摘要, UTC"
        ),
        "og_locale": "zh_CN",
        "og_alt": ["zh_TW", "ko_KR"],
        "og_site": "Kevinshim 公开市场数据摘要",
        "nav_aria": "公开市场数据摘要",
        "nav_self": "简体中文",
        "nav_other": "繁體中文",
        "nav_log": "市场数据日志",
        "nav_home": "Kevinshim 首页",
        "crumb_cur": "公开市场数据摘要 · 简体中文",
        "badge": "UTC PUBLIC DATA HUB · {date}",
        "tagline": "BTC・ETH 资金流数据 · 韩国溢价・未平仓合约・资金费率 · 美国公债收益率・VIX・DXY（UTC）",
        "hero_desc": "每日 UTC 公开快照的市场数据摘要，以简体中文整理。只收录公开 API 可确认的 1–3 号单纯事实数值，4–5 号解读与频道专用图表不对外公开。",
        "chips": ["UTC 基准", "公开数值 1–3 号", "韩国溢价・OI・资金费率", "非投资建议"],
        "stamp_snap": "基准快照",
        "stamp_day": "当日（UTC）快照 **{n} 个** · {first} ~ {last}",
        "stamp_src": "来源 **Binance · Coinbase · Upbit · OKX 公开 API · Yahoo 公开行情**",
        "stat_btc": "BTC 价格",
        "stat_eth": "ETH 价格",
        "stat_kimp": "韩国溢价（BTC）",
        "stat_oi": "BTC 未平仓合约 OI",
        "stat_fr": "BTC 资金费率",
        "stat_us10y": "美国 10 年期公债",
        "stat_us10y_sub": "US 10Y 收益率",
        "stat_dxy": "美元指数 DXY",
        "stat_dxy_sub": "当日 {lo} ~ {hi}",
        "stat_vix": "VIX",
        "stat_vix_sub": "波动率指数",
        "stat_spx": "S&P 500",
        "stat_snap_sub": "快照最新值",
        "stat_ndx": "纳斯达克",
        "h24": "24h",
        "eth_label": "ETH",
        "s1_eyebrow": "01 · CRYPTO FLOW DATA",
        "s1_title": "BTC・ETH 资金流数据（1 号 · 价格・成交额・韩国溢价）",
        "s1_sub": "公开行情快照的单纯事实数值。韩国溢价为 Upbit 韩元价格与 Binance 美元价格×汇率之差，Coinbase 溢价为 Coinbase 与 Binance 之差。",
        "s1_cap": "BTC · ETH 公开行情快照（{snap}）",
        "th_metric": "指标",
        "row_price": "价格（USD）",
        "row_24h": "24 小时变动",
        "row_hl": "当日（UTC）最高 / 最低",
        "row_krw": "韩元换算（× {fx} 韩元）",
        "row_kimp": "韩国溢价（Upbit 基准）",
        "row_cbp": "Coinbase 溢价",
        "row_bnv": "Binance 24 小时成交额",
        "row_upv": "Upbit 24 小时成交额",
        "s1_note": "24 小时变动为与约 24 小时前快照（{ref}）相比的实测值。最高・最低为当日（UTC）00:00 之后所收集快照的范围。",
        "s2_eyebrow": "02 · LEVERAGE DATA",
        "s2_title": "韩国溢价・OI・资金费率摘要（2 号 · 杠杆指标）",
        "s2_sub": "OKX 永续合约公开 API 的资金费率、未平仓合约（OI）、1 小时多空账户比快照数值。",
        "s2_cap": "OKX 永续合约公开指标（{snap}）",
        "row_fr": "OKX 永续资金费率",
        "row_oi": "OKX 未平仓合约（OI）",
        "row_oi24": "OI 24 小时变动",
        "row_ls": "OKX 1 小时多空账户比",
        "row_frr": "当日（UTC）资金费率范围",
        "s2_note": "资金费率为结算周期的费率（%），OI 为 USD 换算的未平仓合约，多空比为 OKX 1 小时账户比。24 小时变动为与约 24 小时前快照（{ref}）相比的实测值。",
        "s3_eyebrow": "03 · MACRO DATA",
        "s3_title": "美国公债・VIX・DXY 指标摘要（3 号 · 宏观・指数）",
        "s3_sub": "公开行情快照中最后确认到的数值。休市日维持上一交易日数值，所有日期与时间均为 UTC。",
        "s3_cap": "宏观・指数快照（{snap}）",
        "th_value": "数值",
        "th_note": "备注",
        "row_us10y": "美国 10 年期公债收益率",
        "row_us10y_n": "US 10Y",
        "row_dxy": "美元指数（DXY）",
        "row_dxy_n": "当日（UTC）{lo} ~ {hi}",
        "row_vix_n": "波动率指数",
        "row_spx": "S&P 500",
        "row_spx_n": "美国大型股指数",
        "row_ndx": "纳斯达克",
        "row_ndx_n": "美国科技股指数",
        "row_kospi": "KOSPI",
        "row_kospi_n": "韩国指数",
        "row_kosdaq": "KOSDAQ",
        "row_kosdaq_n": "韩国指数",
        "row_fx": "韩元／美元汇率",
        "row_fx_n": "当日（UTC）{lo} ~ {hi} 韩元",
        "log_eyebrow": "DAILY LOG",
        "log_title": "每日 UTC 日志（韩文原文）",
        "log_sub": "同一快照的完整表格与每日历史收录于每日 UTC 日志。日志每日 UTC 1 篇自动发布。",
        "log_btn1": "查看 {date} 日志 →",
        "log_btn2": "每日日志列表",
        "ch_eyebrow": "CHANNELS",
        "ch_title": "数据频道说明",
        "ch_sub": "免费频道提供公开摘要，单向数据频道提供完整自动简报。以上均为公开统计・数据信息，非投资建议。",
        "free_badge": "FREE CHANNEL",
        "free_title": "Kevinshim AI Factory · 免费频道",
        "free_desc": "通过 Telegram 免费频道接收每日 UTC 公开数据摘要与更新消息。只需 Telegram 账号即可加入。",
        "free_btn": "打开免费频道",
        "pro_badge": "PRO · 300 STARS",
        "pro_title": "Kevinshim Pro Signals · 单向数据频道",
        "pro_desc": "Telegram Stars 300 订阅 · 单向公开统计信息频道（无对话）。发送完整自动简报与摘要图片。公开数据统计信息，非投资建议或招揽。",
        "pro_btn": "查看单向频道",
        "lang_eyebrow": "LANGUAGES",
        "lang_title": "语言版本",
        "lang_sub": "同一份公开数值的三种语言入口以 hreflang 相互链接。",
        "lang1_tag": "繁體中文 · 香港 · 澳門 · 台灣",
        "lang1_desc": "BTC 資金流・宏觀數據・加密貨幣日報・美債殖利率 的繁體中文摘要。",
        "lang1_btn": "前往繁體中文页面 →",
        "lang2_tag": "简体中文 · 新加坡 · 马来西亚 · 海外华人",
        "lang2_desc": "本页。BTC 资金流・宏观数据・加密货币日报・美债收益率 的简体中文摘要。",
        "lang2_btn": "目前页面",
        "lang3_tag": "한국어 · 한국어 원문 일지",
        "lang3_desc": "Kevinshim 시장 데이터 일지 — 같은 스냅샷의 한국어 원문 표와 일별 목록.",
        "lang3_btn": "한국어 일지 보기 →",
        "nt_eyebrow": "NOTICE",
        "nt_title": "公开范围・来源说明",
        "nt_scope": "**公开范围** — 只收录 1・2・3 号单纯事实与公开数值。4 号解读・判断与 5 号频道专用图表原文以 **🔒 频道专用** 为由不公开。",
        "nt_time": "**时间基准** — 所有日期与时间均为 UTC。",
        "nt_src": "**数据来源** — Binance・Coinbase・Upbit・OKX 公开 API 与 Yahoo 公开行情（指数・汇率・VIX・DXY）每 5 分钟取样的快照。",
        "nt_na": "**非投资建议** — 本页仅为公开数据的整理记录，非投资建议或招揽。",
        "nt_auto": "**自动发布** — 每日 UTC 日志由公开快照自动产生。",
        "disclaimer": "本页为公开数据摘要，非投资建议。 · 公开数据摘要 · 非投资建议 · UTC 基准",
        "f_home": "Kevinshim 首页",
        "f_log": "市场数据日志",
        "f_other": "繁體中文",
        "f_privacy": "隐私政策",
        "f_terms": "使用条款",
        "f_note": "Kevinshim 公开市场数据摘要（简体中文） · UTC 公开数据记录 · 最新 {date} (UTC)",
        "ld_name": "Kevinshim 公开市场数据摘要（简体中文）",
        "ld_about": ["BTC", "ETH", "韩国溢价", "未平仓合约 OI", "资金费率", "美国 10 年期公债收益率", "VIX", "DXY", "S&P 500", "纳斯达克"],
    },
}


def md_bold(s: str) -> str:
    """`**x**` → <strong>x</strong> (TEXT 안의 강조 표기용)."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(s))


def render(lang: str, d: dict) -> str:
    t = TEXT[lang]
    date = d["date"]
    snap = d["snapshot_utc"]
    ref = d.get("ref_utc") or "—"
    zh_dir = t["dir"]
    other_dir = "zh-hans" if zh_dir == "zh-hant" else "zh-hant"
    canonical = f"{SITE}/{zh_dir}/"
    desc = t["desc"].format(snap=snap)
    title = t["title"]

    alt_links = "\n".join(
        f'<link rel="alternate" hreflang="{hl}" href="{href}">' for hl, href in ALTERNATES
    )
    ld_bc = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Kevinshim", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": t["name"], "item": canonical},
        ],
    }
    ld_page = {
        "@context": "https://schema.org", "@type": "WebPage",
        "name": t["ld_name"], "description": desc, "url": canonical,
        "inLanguage": t["lang"],
        "dateModified": "2026-12-31T08:28:15Z" if date == "2026-12-31" else f"{date}T00:00:00Z",
        "isPartOf": {"@type": "WebSite", "name": "Kevinshim", "url": f"{SITE}/"},
        "about": t["ld_about"],
    }
    ld_blocks = "\n".join(
        f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False, separators=(",", ":"))}</script>'
        for x in (ld_bc, ld_page)
    )

    btc_usd, eth_usd = d.get("btc_usd"), d.get("eth_usd")
    fx = d.get("fx")
    dxy_lo, dxy_hi = d.get("dxy_low"), d.get("dxy_high")
    fx_lo, fx_hi = d.get("fx_low"), d.get("fx_high")

    stats = f"""    <div class="stat-grid">
<div class="stat"><p class="stat-label">{t["stat_btc"]}</p><p class="stat-value num">{usd(btc_usd)}</p><p class="stat-sub">{t["h24"]} <span class="num{cls(d.get('btc_24h_pct'))}">{pct(d.get('btc_24h_pct'))}</span></p></div>
<div class="stat"><p class="stat-label">{t["stat_eth"]}</p><p class="stat-value num">{usd(eth_usd)}</p><p class="stat-sub">{t["h24"]} <span class="num{cls(d.get('eth_24h_pct'))}">{pct(d.get('eth_24h_pct'))}</span></p></div>
<div class="stat"><p class="stat-label">{t["stat_kimp"]}</p><p class="stat-value num">{pct(d.get('btc_kimp'))}</p><p class="stat-sub">{t["eth_label"]} <span class="num{cls(d.get('eth_kimp'))}">{pct(d.get('eth_kimp'))}</span></p></div>
<div class="stat"><p class="stat-label">{t["stat_oi"]}</p><p class="stat-value num">{bn_vol(d.get('btc_oi'))}</p><p class="stat-sub">{t["h24"]} <span class="num{cls(d.get('btc_oi_24h_pct'))}">{pct(d.get('btc_oi_24h_pct'))}</span></p></div>
<div class="stat"><p class="stat-label">{t["stat_fr"]}</p><p class="stat-value num">{fr(d.get('btc_fr'))}</p><p class="stat-sub">{t["eth_label"]} <span class="num{cls(d.get('eth_fr'))}">{fr(d.get('eth_fr'))}</span></p></div>
<div class="stat"><p class="stat-label">{t["stat_us10y"]}</p><p class="stat-value num">{num(d.get('us10y'), 3)}%</p><p class="stat-sub">{t["stat_us10y_sub"]}</p></div>
<div class="stat"><p class="stat-label">{t["stat_dxy"]}</p><p class="stat-value num">{num(d.get('dxy'))}</p><p class="stat-sub">{t["stat_dxy_sub"].format(lo=num(dxy_lo), hi=num(dxy_hi))}</p></div>
<div class="stat"><p class="stat-label">{t["stat_vix"]}</p><p class="stat-value num">{num(d.get('vix'))}</p><p class="stat-sub">{t["stat_vix_sub"]}</p></div>
<div class="stat"><p class="stat-label">{t["stat_spx"]}</p><p class="stat-value num">{num(d.get('spx'))}</p><p class="stat-sub">{t["stat_snap_sub"]}</p></div>
<div class="stat"><p class="stat-label">{t["stat_ndx"]}</p><p class="stat-value num">{num(d.get('ndx'))}</p><p class="stat-sub">{t["stat_snap_sub"]}</p></div>
    </div>"""

    page = f"""<!DOCTYPE html>
<html lang="{t["lang"]}" data-theme="dark">
<head>
<meta charset="utf-8">
<!-- 규칙 20번 #4/#5: GitHub Pages 는 HTTP 헤더를 못 붙이므로 CSP·Referrer 를 meta 로 강제. 외부 스크립트·이미지·연결 0 (self + inline 만 허용) -->
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="no-referrer">
<meta name="author" content="Kevinshim">
<meta name="kevinshim-build" content="kevinshim-site zh-hub v1.0 · 2026-12-31">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{html.escape(desc, quote=True)}">
<meta name="keywords" content="{html.escape(t["keywords"], quote=True)}">
<meta name="theme-color" content="#06060d">
<meta property="og:title" content="{html.escape(title, quote=True)}">
<meta property="og:description" content="{html.escape(desc, quote=True)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{canonical}">
<meta property="og:site_name" content="{t["og_site"]}">
<meta property="og:locale" content="{t["og_locale"]}">
<meta property="og:locale:alternate" content="{t["og_alt"][0]}">
<meta property="og:locale:alternate" content="{t["og_alt"][1]}">
<meta name="twitter:card" content="summary">
<title>{html.escape(title)}</title>
<link rel="canonical" href="{canonical}">
{alt_links}
<link rel="icon" type="image/svg+xml" href="../favicon.svg">
<link rel="alternate" type="application/rss+xml" title="Kevinshim RSS" href="{SITE}/rss.xml">
<link rel="stylesheet" href="../briefings/briefings.css">
<script type="speculationrules">{SPECULATION}</script>
{ld_blocks}
</head>
<body>

<div class="bg" aria-hidden="true">
  <div class="orb orb-1"></div>
  <div class="orb orb-2"></div>
  <div class="orb orb-3"></div>
  <div class="grid-lines"></div>
</div>

<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="../" aria-label="Kevinshim">
      {BRAND_SVG}
      <span>Kevinshim</span>
    </a>
    <nav class="nav" aria-label="{t["nav_aria"]}">
      <a href="./" aria-current="page">{t["nav_self"]}</a>
      <a href="../{other_dir}/">{t["nav_other"]}</a>
      <a href="../briefings/">{t["nav_log"]}</a>
      <a href="../#top">{t["nav_home"]}</a>
    </nav>
    <div class="header-tools">
      {THEME_BUTTON}
    </div>
  </div>
</header>

<main id="top">

  <section class="b-hero wrap">
    <nav aria-label="breadcrumb"><ol class="crumb"><li><a href="../">Kevinshim</a></li><li aria-current="page">{t["crumb_cur"]}</li></ol></nav>
    <span class="hero-badge"><span class="live-dot" aria-hidden="true"></span><span>{t["badge"].format(date=date)}</span></span>
    <h1 class="b-title">{t["h1"]}</h1>
    <p class="b-tagline">{t["tagline"]}</p>
    <p class="b-desc">{t["hero_desc"]}</p>
    <ul class="hero-chips">
      <li>{t["chips"][0]}</li>
      <li>{t["chips"][1]}</li>
      <li>{t["chips"][2]}</li>
      <li>{t["chips"][3]}</li>
    </ul>
    <p class="stamp"><span>{t["stamp_snap"]} <b>{snap}</b></span><span>{md_bold(t["stamp_day"].format(n=d.get("day_count", "—"), first=d.get("day_first_utc", "—"), last=snap.split(" ")[-2] + " UTC"))}</span><span>{md_bold(t["stamp_src"])}</span></p>
  </section>

  <section class="section wrap" aria-label="{t["stat_snap_sub"]}">
{stats}
  </section>

  <section id="crypto" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">{t["s1_eyebrow"]}</p>
      <h2 class="section-title">{t["s1_title"]}</h2>
      <p class="section-sub">{t["s1_sub"]}</p>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <caption>{t["s1_cap"].format(snap=snap)}</caption>
        <thead><tr><th scope="col">{t["th_metric"]}</th><th scope="col">BTC</th><th scope="col">ETH</th></tr></thead>
        <tbody>
            <tr><th scope="row">{t["row_price"]}</th><td>{usd(btc_usd)}</td><td>{usd(eth_usd)}</td></tr>
            <tr><th scope="row">{t["row_24h"]}</th><td><span class="num{cls(d.get('btc_24h_pct'))}">{pct(d.get('btc_24h_pct'))}</span></td><td><span class="num{cls(d.get('eth_24h_pct'))}">{pct(d.get('eth_24h_pct'))}</span></td></tr>
            <tr><th scope="row">{t["row_hl"]}</th><td>{usd(d.get('btc_high'))} / {usd(d.get('btc_low'))}</td><td>{usd(d.get('eth_high'))} / {usd(d.get('eth_low'))}</td></tr>
            <tr><th scope="row">{t["row_krw"].format(fx=num(fx))}</th><td>{krw_money(btc_usd, fx, lang)}</td><td>{krw_money(eth_usd, fx, lang)}</td></tr>
            <tr><th scope="row">{t["row_kimp"]}</th><td><span class="num{cls(d.get('btc_kimp'))}">{pct(d.get('btc_kimp'))}</span></td><td><span class="num{cls(d.get('eth_kimp'))}">{pct(d.get('eth_kimp'))}</span></td></tr>
            <tr><th scope="row">{t["row_cbp"]}</th><td><span class="num{cls(d.get('btc_cbp'))}">{pct(d.get('btc_cbp'), 3)}</span></td><td><span class="num{cls(d.get('eth_cbp'))}">{pct(d.get('eth_cbp'), 3)}</span></td></tr>
            <tr><th scope="row">{t["row_bnv"]}</th><td>{bn_vol(d.get('btc_bn_vol'))}</td><td>{bn_vol(d.get('eth_bn_vol'))}</td></tr>
            <tr><th scope="row">{t["row_upv"]}</th><td>{up_vol(d.get('btc_up_vol'), lang)}</td><td>{up_vol(d.get('eth_up_vol'), lang)}</td></tr>
        </tbody>
      </table>
    </div>
    <p class="table-note">{t["s1_note"].format(ref=ref)}</p>
  </section>

  <section id="leverage" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">{t["s2_eyebrow"]}</p>
      <h2 class="section-title">{t["s2_title"]}</h2>
      <p class="section-sub">{t["s2_sub"]}</p>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <caption>{t["s2_cap"].format(snap=snap)}</caption>
        <thead><tr><th scope="col">{t["th_metric"]}</th><th scope="col">BTC</th><th scope="col">ETH</th></tr></thead>
        <tbody>
            <tr><th scope="row">{t["row_fr"]}</th><td>{fr(d.get('btc_fr'))}</td><td>{fr(d.get('eth_fr'))}</td></tr>
            <tr><th scope="row">{t["row_oi"]}</th><td>{bn_vol(d.get('btc_oi'))}</td><td>{bn_vol(d.get('eth_oi'))}</td></tr>
            <tr><th scope="row">{t["row_oi24"]}</th><td><span class="num{cls(d.get('btc_oi_24h_pct'))}">{pct(d.get('btc_oi_24h_pct'))}</span></td><td><span class="num{cls(d.get('eth_oi_24h_pct'))}">{pct(d.get('eth_oi_24h_pct'))}</span></td></tr>
            <tr><th scope="row">{t["row_ls"]}</th><td>{num(d.get('btc_ls'))}</td><td>{num(d.get('eth_ls'))}</td></tr>
            <tr><th scope="row">{t["row_frr"]}</th><td>{fr(d.get('btc_fr_low'))} ~ {fr(d.get('btc_fr_high'))}</td><td>{fr(d.get('eth_fr_low'))} ~ {fr(d.get('eth_fr_high'))}</td></tr>
        </tbody>
      </table>
    </div>
    <p class="table-note">{t["s2_note"].format(ref=ref)}</p>
  </section>

  <section id="macro" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">{t["s3_eyebrow"]}</p>
      <h2 class="section-title">{t["s3_title"]}</h2>
      <p class="section-sub">{t["s3_sub"]}</p>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <caption>{t["s3_cap"].format(snap=snap)}</caption>
        <thead><tr><th scope="col">{t["th_metric"]}</th><th scope="col">{t["th_value"]}</th><th scope="col">{t["th_note"]}</th></tr></thead>
        <tbody>
            <tr><th scope="row">{t["row_us10y"]}</th><td>{num(d.get('us10y'), 3)}%</td><td>{t["row_us10y_n"]}</td></tr>
            <tr><th scope="row">{t["row_dxy"]}</th><td>{num(d.get('dxy'))}</td><td>{t["row_dxy_n"].format(lo=num(dxy_lo), hi=num(dxy_hi))}</td></tr>
            <tr><th scope="row">VIX</th><td>{num(d.get('vix'))}</td><td>{t["row_vix_n"]}</td></tr>
            <tr><th scope="row">{t["row_spx"]}</th><td>{num(d.get('spx'))}</td><td>{t["row_spx_n"]}</td></tr>
            <tr><th scope="row">{t["row_ndx"]}</th><td>{num(d.get('ndx'))}</td><td>{t["row_ndx_n"]}</td></tr>
            <tr><th scope="row">{t["row_kospi"]}</th><td>{num(d.get('kospi'))}</td><td>{t["row_kospi_n"]}</td></tr>
            <tr><th scope="row">{t["row_kosdaq"]}</th><td>{num(d.get('kosdaq'))}</td><td>{t["row_kosdaq_n"]}</td></tr>
            <tr><th scope="row">{t["row_fx"]}</th><td>{num(fx)}</td><td>{t["row_fx_n"].format(lo=num(fx_lo), hi=num(fx_hi))}</td></tr>
        </tbody>
      </table>
    </div>
  </section>

  <section id="daily" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">{t["log_eyebrow"]}</p>
      <h2 class="section-title">{t["log_title"]}</h2>
      <p class="section-sub">{t["log_sub"]}</p>
    </div>
    <div class="hero-actions">
      <a class="btn btn-primary" href="../briefings/{date}/">{t["log_btn1"].format(date=date)}</a>
      <a class="btn btn-ghost" href="../briefings/">{t["log_btn2"]}</a>
    </div>
  </section>

  <section id="channels" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">{t["ch_eyebrow"]}</p>
      <h2 class="section-title">{t["ch_title"]}</h2>
      <p class="section-sub">{t["ch_sub"]}</p>
    </div>
    <div class="cta-grid">
        <div class="cta-card">
          <span class="cta-badge">{t["free_badge"]}</span>
          <h3 class="cta-title">{t["free_title"]}</h3>
          <p class="cta-desc">{t["free_desc"]}</p>
          <div class="cta-actions">
            <a class="btn btn-primary btn-sm" href="{FREE_LINK}" target="_blank" rel="noopener noreferrer">{t["free_btn"]}</a>
          </div>
        </div>
        <div class="cta-card cta-pro">
          <span class="cta-badge">{t["pro_badge"]}</span>
          <h3 class="cta-title">{t["pro_title"]}</h3>
          <p class="cta-desc">{t["pro_desc"]}</p>
          <div class="cta-actions">
            <a class="btn btn-ghost btn-sm" href="{PRO_LINK}" target="_blank" rel="noopener noreferrer">{t["pro_btn"]}</a>
          </div>
        </div>
    </div>
  </section>

  <section id="lang" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">{t["lang_eyebrow"]}</p>
      <h2 class="section-title">{t["lang_title"]}</h2>
      <p class="section-sub">{t["lang_sub"]}</p>
    </div>
    <div class="lang-grid">
      <div class="lang-block" lang="zh-Hant">
        <span class="lang-tag">{t["lang1_tag"]}</span>
        <p>{t["lang1_desc"]}</p>
        <p><a href="{"../zh-hant/" if zh_dir == "zh-hant" else "../zh-hant/"}">{t["lang1_btn"]}</a></p>
      </div>
      <div class="lang-block" lang="zh-Hans">
        <span class="lang-tag">{t["lang2_tag"]}</span>
        <p>{t["lang2_desc"]}</p>
        <p><a href="../zh-hans/">{t["lang2_btn"]}</a></p>
      </div>
      <div class="lang-block" lang="ko">
        <span class="lang-tag">{t["lang3_tag"]}</span>
        <p>{t["lang3_desc"]}</p>
        <p><a href="../briefings/">{t["lang3_btn"]}</a></p>
      </div>
    </div>
  </section>

  <section id="notice" class="section wrap">
    <div class="section-head">
      <p class="eyebrow">{t["nt_eyebrow"]}</p>
      <h2 class="section-title">{t["nt_title"]}</h2>
    </div>
    <div class="panel">
      <ul class="notice-list">
        <li>{md_bold(t["nt_scope"])}</li>
        <li>{md_bold(t["nt_time"])}</li>
        <li>{md_bold(t["nt_src"])}</li>
        <li>{md_bold(t["nt_na"])}</li>
        <li>{md_bold(t["nt_auto"])}</li>
      </ul>
    </div>
    <p class="disclaimer" style="margin-top:14px">{t["disclaimer"]}</p>
  </section>

</main>

<footer class="site-footer">
  <div class="footer-inner">
    <a class="footer-brand" href="../">
      {BRAND_SVG.replace('g-brand', 'g-foot')}
      <span>Kevinshim</span>
    </a>
    <ul class="footer-nav">
      <li><a href="../">{t["f_home"]}</a></li>
      <li><a href="../briefings/">{t["f_log"]}</a></li>
      <li><a href="../{other_dir}/">{t["f_other"]}</a></li>
      <li><a href="../privacy/index.html">{t["f_privacy"]}</a></li>
      <li><a href="../terms/index.html">{t["f_terms"]}</a></li>
      <li><a href="{SITE}/rss.xml">RSS</a></li>
    </ul>
    <p class="footer-note">{t["f_note"].format(date=date)}</p>
    <p class="footer-copy">© 2026–2027 Kevinshim. All rights reserved.</p>
  </div>
</footer>
{THEME_SCRIPT}

</body>
</html>
"""
    return page


def main() -> int:
    ap = argparse.ArgumentParser(description="Kevinshim zh-Hant / zh-Hans 공개 시장 데이터 허브 생성기")
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--date", default=None, help="브리핑 날짜 (기본: 최신 호)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    repo = os.path.abspath(args.repo)
    date = args.date or latest_date(repo)
    d = load_issue(repo, date)
    print(f"[data] issue={date} snapshot={d.get('snapshot_utc')} day_count={d.get('day_count')}")

    changed = 0
    for lang in ("zh-hant", "zh-hans"):
        out_path = os.path.join(repo, lang, "index.html")
        new = render(lang, d)
        old = None
        if os.path.exists(out_path):
            old = open(out_path, encoding="utf-8").read()
        state = "unchanged" if old == new else ("CHANGE" if old is not None else "NEW")
        print(f"[plan] {lang}/index.html  {state}  ({len(new)} chars)")
        if old != new and not args.dry_run:
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(new)
            changed += 1
    if args.dry_run:
        print("[dry-run] 파일을 쓰지 않았습니다.")
    else:
        print(f"[write] wrote {changed} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
