"""
Scrape official PRC government sites for strategic plan / strategy documents.

Seeds cover:
- National: State Council, NDRC, SCIO (white papers), MND, PLA Daily
- Ministries: MIIT, MOST, MOE, MOFCOM, MNR, MEE, MOFA, NHC, MOA, MOT
- All 31 provinces / autonomous regions / direct-administered municipalities
- Major sub-provincial / plan-listed cities
- State media channels that host full plan texts (Xinhua, People's Daily)

For each seed the scraper:
1. Checks robots.txt (skips paths that disallow us).
2. Fetches the landing page and, optionally, a small set of index pages one link-hop deep.
3. Collects anchor links whose visible text contains a Chinese strategic-plan keyword
   (规划 / 纲要 / 战略 / 白皮书 / 十四五 / 远景目标 / ...).
4. Writes one row per hit to chinese_strategic_plans.csv.

Designed to degrade gracefully: if a host geo-blocks, times out, or returns garbage,
the error is logged and the crawl continues. Re-run from a better network vantage
point to fill in the gaps.

Dependencies: requests, beautifulsoup4. Install with:
    pip install requests beautifulsoup4
"""

import csv
import logging
import random
import re
import time
from dataclasses import dataclass, asdict, field
from typing import Iterable, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup


OUTPUT_CSV = "chinese_strategic_plans.csv"
LOG_FILE = "scrape_chinese_strategic_plans.log"

REQUEST_TIMEOUT = 20  # seconds
PER_HOST_DELAY = (1.0, 2.0)  # randomised polite delay between requests to a given host
MAX_INDEX_PAGES_PER_SEED = 6  # soft cap on how many sub-index pages we follow per seed
MAX_HITS_PER_SEED = 400  # safety valve

USER_AGENT = (
    "Mozilla/5.0 (compatible; StrategicPlansIndexer/0.1; research; "
    "contact: set-me-in-script)"
)

# Positive keywords — Chinese strings that, when appearing in anchor text,
# suggest the link points at a strategic plan / strategy / white paper / outline.
PLAN_KEYWORDS = [
    "规划",        # plan
    "纲要",        # outline
    "战略",        # strategy
    "白皮书",      # white paper
    "五年",        # five-year (catches 十四五, 十五五 as substrings too)
    "十四五",      # 14th Five-Year
    "十五五",      # 15th Five-Year (forthcoming)
    "远景目标",    # long-range objectives
    "蓝图",        # blueprint
    "行动计划",    # action plan
    "行动方案",    # action programme
    "发展计划",    # development plan
    "总体方案",    # master plan
    "顶层设计",    # top-level design
    "意见",        # "Opinions" — the classic policy-document genre
    "决定",        # "Decision" — Party/State Council decisions
]

# Negative keywords that usually indicate non-plan pages (jobs, tenders, video,
# personal-name / bio pages, etc.). A link is skipped if its text contains any.
NEGATIVE_HINTS = [
    "视频", "图片", "直播", "招标", "采购", "招聘",
    "简历", "人事任免", "讣告", "英文版",
]

# (label, url) pairs. The label is stored on every hit as the `source_site`.
SEEDS: list[tuple[str, str]] = [
    # ---- National executive / Party-state central ----
    ("State Council - policy", "http://www.gov.cn/zhengce/"),
    ("State Council - zhengceku", "http://www.gov.cn/zhengce/zhengceku/"),
    ("SCIO white papers", "http://www.scio.gov.cn/zfbps/"),
    ("NDRC - notices", "https://www.ndrc.gov.cn/xxgk/zcfb/"),
    ("NDRC - development planning dept", "https://www.ndrc.gov.cn/fzggw/jgsj/fzghs/"),
    ("NPC - law & policy", "http://www.npc.gov.cn/npc/"),

    # ---- Military ----
    ("Ministry of National Defense", "http://www.mod.gov.cn/"),
    ("MND - policy", "http://www.mod.gov.cn/gfbw/zcfg/"),
    ("PLA Daily (81.cn)", "http://www.81.cn/"),
    ("China Military Online - policy", "http://www.81.cn/yw/"),

    # ---- Economic / industrial ministries ----
    ("MIIT - policy", "https://www.miit.gov.cn/zwgk/zcwj/"),
    ("MOST - policy", "https://www.most.gov.cn/xxgk/xinxifenlei/fdzdgknr/fgzc/"),
    ("MOE - policy", "http://www.moe.gov.cn/s78/A02/"),
    ("MOFCOM - policy", "http://www.mofcom.gov.cn/article/zwgk/"),
    ("MNR - policy", "https://www.mnr.gov.cn/gk/"),
    ("MEE - policy", "https://www.mee.gov.cn/zcwj/"),
    ("MOFA", "https://www.fmprc.gov.cn/"),
    ("NHC", "http://www.nhc.gov.cn/"),
    ("MOA", "http://www.moa.gov.cn/"),
    ("MOT - transport", "https://www.mot.gov.cn/"),
    ("MOHURD - housing/urban", "https://www.mohurd.gov.cn/"),
    ("PBoC", "http://www.pbc.gov.cn/"),
    ("CAAC - civil aviation", "http://www.caac.gov.cn/"),
    ("NEA - energy", "http://www.nea.gov.cn/"),
    ("CAC - cyberspace", "http://www.cac.gov.cn/"),
    ("SASTIND - state admin for sci-tech for national defense",
     "http://www.sastind.gov.cn/"),

    # ---- Provinces, autonomous regions, direct-administered municipalities ----
    ("Beijing", "https://www.beijing.gov.cn/"),
    ("Tianjin", "https://www.tj.gov.cn/"),
    ("Hebei", "http://www.hebei.gov.cn/"),
    ("Shanxi", "http://www.shanxi.gov.cn/"),
    ("Inner Mongolia", "https://www.nmg.gov.cn/"),
    ("Liaoning", "https://www.ln.gov.cn/"),
    ("Jilin", "http://www.jl.gov.cn/"),
    ("Heilongjiang", "https://www.hlj.gov.cn/"),
    ("Shanghai", "https://www.shanghai.gov.cn/"),
    ("Jiangsu", "https://www.jiangsu.gov.cn/"),
    ("Zhejiang", "https://www.zj.gov.cn/"),
    ("Anhui", "https://www.ah.gov.cn/"),
    ("Fujian", "https://www.fujian.gov.cn/"),
    ("Jiangxi", "https://www.jiangxi.gov.cn/"),
    ("Shandong", "http://www.shandong.gov.cn/"),
    ("Henan", "https://www.henan.gov.cn/"),
    ("Hubei", "https://www.hubei.gov.cn/"),
    ("Hunan", "https://www.hunan.gov.cn/"),
    ("Guangdong", "http://www.gd.gov.cn/"),
    ("Guangxi", "http://www.gxzf.gov.cn/"),
    ("Hainan", "https://www.hainan.gov.cn/"),
    ("Chongqing", "https://www.cq.gov.cn/"),
    ("Sichuan", "https://www.sc.gov.cn/"),
    ("Guizhou", "https://www.guizhou.gov.cn/"),
    ("Yunnan", "https://www.yn.gov.cn/"),
    ("Tibet", "http://www.xizang.gov.cn/"),
    ("Shaanxi", "http://www.shaanxi.gov.cn/"),
    ("Gansu", "https://www.gansu.gov.cn/"),
    ("Qinghai", "http://www.qinghai.gov.cn/"),
    ("Ningxia", "https://www.nx.gov.cn/"),
    ("Xinjiang", "https://www.xinjiang.gov.cn/"),

    # ---- Major sub-provincial & capital cities (with their own strategic plans) ----
    ("Guangzhou", "http://www.gz.gov.cn/"),
    ("Shenzhen", "http://www.sz.gov.cn/"),
    ("Chengdu", "http://www.chengdu.gov.cn/"),
    ("Hangzhou", "http://www.hangzhou.gov.cn/"),
    ("Wuhan", "http://www.wuhan.gov.cn/"),
    ("Nanjing", "http://www.nanjing.gov.cn/"),
    ("Xi'an", "http://www.xa.gov.cn/"),
    ("Qingdao", "http://www.qingdao.gov.cn/"),
    ("Dalian", "https://www.dl.gov.cn/"),
    ("Ningbo", "http://www.ningbo.gov.cn/"),
    ("Xiamen", "http://www.xm.gov.cn/"),
    ("Suzhou", "http://www.suzhou.gov.cn/"),
    ("Tianjin Binhai NA", "http://www.bh.gov.cn/"),
    ("Hefei", "http://www.hefei.gov.cn/"),
    ("Zhengzhou", "http://www.zhengzhou.gov.cn/"),
    ("Changsha", "http://www.changsha.gov.cn/"),
    ("Shenyang", "http://www.shenyang.gov.cn/"),
    ("Harbin", "http://www.harbin.gov.cn/"),
    ("Jinan", "http://www.jinan.gov.cn/"),
    ("Fuzhou", "http://www.fuzhou.gov.cn/"),
    ("Nanchang", "http://www.nc.gov.cn/"),
    ("Kunming", "http://www.km.gov.cn/"),
    ("Guiyang", "http://www.guiyang.gov.cn/"),
    ("Lanzhou", "http://www.lanzhou.gov.cn/"),
    ("Urumqi", "http://www.urumqi.gov.cn/"),
    ("Lhasa", "http://www.lasa.gov.cn/"),
    ("Xining", "http://www.xining.gov.cn/"),
    ("Haikou", "http://www.haikou.gov.cn/"),
    ("Nanning", "http://www.nanning.gov.cn/"),
    ("Hohhot", "http://www.huhhot.gov.cn/"),

    # ---- State media (often mirror full plan texts verbatim) ----
    ("Xinhua - politics", "http://www.xinhuanet.com/politics/"),
    ("People's Daily - politics", "http://politics.people.com.cn/"),
    ("CCTV news", "http://news.cctv.com/"),
]

DATE_RE = re.compile(r"(20\d{2})[-.\u5e74/](\d{1,2})[-.\u6708/](\d{1,2})")
YEAR_RE = re.compile(r"(19|20)\d{2}")


@dataclass
class Hit:
    source_site: str
    seed_url: str
    url: str
    title_zh: str
    date: str
    keyword_hit: str
    depth: int
    issuer_guess: str = ""


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": USER_AGENT,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
    })
    return s


_robots_cache: dict[str, Optional[RobotFileParser]] = {}


def robots_allows(session: requests.Session, url: str) -> bool:
    """Return True if robots.txt either allows us or cannot be fetched."""
    host = urlparse(url).netloc
    if host in _robots_cache:
        rp = _robots_cache[host]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    robots_url = f"{urlparse(url).scheme}://{host}/robots.txt"
    rp = RobotFileParser()
    try:
        resp = session.get(robots_url, timeout=REQUEST_TIMEOUT)
        if resp.status_code >= 400:
            _robots_cache[host] = None
            return True
        rp.parse(resp.text.splitlines())
        _robots_cache[host] = rp
        return rp.can_fetch(USER_AGENT, url)
    except requests.RequestException:
        _robots_cache[host] = None
        return True


def polite_sleep() -> None:
    time.sleep(random.uniform(*PER_HOST_DELAY))


def fetch(session: requests.Session, url: str) -> Optional[BeautifulSoup]:
    try:
        resp = session.get(url, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as e:
        logging.warning("fetch failed %s: %s", url, e)
        return None
    if resp.status_code >= 400:
        logging.info("HTTP %s for %s", resp.status_code, url)
        return None
    # gov.cn sites are inconsistent about declaring charsets; let requests guess,
    # then fall back to gb18030 if the body clearly looks mis-decoded.
    text = resp.text
    if "\ufffd" in text[:2000]:
        try:
            text = resp.content.decode("gb18030", errors="replace")
        except Exception:
            pass
    return BeautifulSoup(text, "html.parser")


def matched_keyword(text: str) -> Optional[str]:
    for kw in PLAN_KEYWORDS:
        if kw in text:
            return kw
    return None


def looks_negative(text: str) -> bool:
    return any(n in text for n in NEGATIVE_HINTS)


def extract_date(text: str) -> str:
    m = DATE_RE.search(text)
    if m:
        y, mo, d = m.groups()
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
    m2 = YEAR_RE.search(text)
    return m2.group(0) if m2 else ""


def harvest_links(
    soup: BeautifulSoup,
    base_url: str,
    source_site: str,
    seed_url: str,
    depth: int,
) -> list[Hit]:
    hits: list[Hit] = []
    for a in soup.find_all("a"):
        href = a.get("href")
        if not href or href.startswith("javascript:") or href.startswith("#"):
            continue
        text = " ".join(a.get_text(" ", strip=True).split())
        if not text:
            text = a.get("title", "").strip()
        if len(text) < 4 or len(text) > 200:
            continue
        if looks_negative(text):
            continue
        kw = matched_keyword(text)
        if not kw:
            continue
        abs_url = urljoin(base_url, href)
        if not abs_url.startswith("http"):
            continue
        # Extract date from surrounding text as well as link text
        parent_text = ""
        if a.parent is not None:
            parent_text = a.parent.get_text(" ", strip=True)[:200]
        date = extract_date(text) or extract_date(parent_text)
        hits.append(Hit(
            source_site=source_site,
            seed_url=seed_url,
            url=abs_url,
            title_zh=text,
            date=date,
            keyword_hit=kw,
            depth=depth,
            issuer_guess=source_site,
        ))
    return hits


def looks_like_index(href: str, text: str) -> bool:
    """Heuristic: a link that probably leads to another list of policy docs."""
    index_hints_text = ["政策", "规划", "文件", "公告", "通知", "法规", "更多", "列表"]
    index_hints_href = ["zhengce", "zcfb", "zcwj", "zwgk", "policy", "plan", "gk/"]
    if any(h in text for h in index_hints_text):
        return True
    low = href.lower()
    return any(h in low for h in index_hints_href)


def crawl_seed(
    session: requests.Session,
    label: str,
    seed_url: str,
) -> list[Hit]:
    logging.info("seed: %s <%s>", label, seed_url)
    if not robots_allows(session, seed_url):
        logging.info("robots.txt disallows %s", seed_url)
        return []

    soup = fetch(session, seed_url)
    polite_sleep()
    if soup is None:
        return []

    hits = harvest_links(soup, seed_url, label, seed_url, depth=0)

    # Follow up to N likely index pages one hop deep
    index_candidates: list[str] = []
    for a in soup.find_all("a"):
        href = a.get("href")
        if not href:
            continue
        text = " ".join(a.get_text(" ", strip=True).split())
        if looks_like_index(href, text):
            abs_url = urljoin(seed_url, href)
            if abs_url.startswith("http") and urlparse(abs_url).netloc == urlparse(seed_url).netloc:
                index_candidates.append(abs_url)

    seen: set[str] = set()
    for idx_url in index_candidates:
        if idx_url in seen or idx_url == seed_url:
            continue
        seen.add(idx_url)
        if len(seen) > MAX_INDEX_PAGES_PER_SEED:
            break
        if not robots_allows(session, idx_url):
            continue
        idx_soup = fetch(session, idx_url)
        polite_sleep()
        if idx_soup is None:
            continue
        hits.extend(harvest_links(idx_soup, idx_url, label, seed_url, depth=1))
        if len(hits) > MAX_HITS_PER_SEED:
            break

    # Dedupe within this seed: same URL + same title
    dedup: dict[tuple[str, str], Hit] = {}
    for h in hits:
        dedup.setdefault((h.url, h.title_zh), h)
    out = list(dedup.values())
    logging.info("  %d unique hits from %s", len(out), label)
    return out


def main() -> None:
    setup_logging()
    session = make_session()

    all_hits: list[Hit] = []
    for label, url in SEEDS:
        try:
            all_hits.extend(crawl_seed(session, label, url))
        except Exception as e:  # never let one bad seed kill the whole run
            logging.exception("seed %s crashed: %s", label, e)

    # Final dedupe across sources on URL alone
    by_url: dict[str, Hit] = {}
    for h in all_hits:
        by_url.setdefault(h.url, h)

    rows = list(by_url.values())
    rows.sort(key=lambda h: (h.source_site, h.date, h.title_zh))

    fieldnames = list(asdict(rows[0]).keys()) if rows else [
        "source_site", "seed_url", "url", "title_zh", "date",
        "keyword_hit", "depth", "issuer_guess",
    ]
    with open(OUTPUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for h in rows:
            w.writerow(asdict(h))

    logging.info("wrote %d rows to %s", len(rows), OUTPUT_CSV)


if __name__ == "__main__":
    main()
