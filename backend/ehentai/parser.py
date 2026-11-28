import re
from typing import Any, Dict, List, Optional, Tuple
from bs4 import BeautifulSoup, Tag


EH_BASE_URL = "https://e-hentai.org"
EH_API_URL = "https://api.e-hentai.org/api.php"

EH_NAMESPACE_ALIASES: Dict[str, str] = {
    "artist": "artist",
    "a": "artist",
    "作者": "artist",
    "画师": "artist",
    "group": "group",
    "g": "group",
    "团队": "group",
    "社团": "group",
    "parody": "parody",
    "p": "parody",
    "原作": "parody",
    "character": "character",
    "c": "character",
    "角色": "character",
    "female": "female",
    "f": "female",
    "女性": "female",
    "male": "male",
    "m": "male",
    "男性": "male",
    "language": "language",
    "l": "language",
    "语言": "language",
    "mixed": "mixed",
    "x": "mixed",
    "混合": "mixed",
    "cosplayer": "cosplayer",
    "cos": "cosplayer",
    "other": "other",
    "o": "other",
    "其他": "other",
    "reclass": "reclass",
    "r": "reclass",
    "location": "location",
    "loc": "location",
    "temp": "temp",
    "uploader": "uploader",
    "u": "uploader",
    "上传者": "uploader",
}

EH_CATEGORIES: Dict[str, int] = {
    "misc": 1,
    "doujinshi": 2,
    "manga": 4,
    "artistcg": 8,
    "gamecg": 16,
    "imageset": 32,
    "cosplay": 64,
    "asianporn": 128,
    "non-h": 256,
    "western": 512,
}

_GALLERY_URL_RE = re.compile(r"/g/(\d+)/([0-9a-fA-F]+)")
_BG_POS_RE = re.compile(r"(-?\d+)px\s+(-?\d+)px")
_URL_IN_STYLE_RE = re.compile(r"url\(([^)]+)\)")
_PAGE_COUNT_RE = re.compile(r"(\d+)\s+pages?", re.IGNORECASE)
_RANGE_RE = re.compile(r"Showing\s+(\d+)\s*-\s*(\d+)\s+of\s+(\d+)\s+images", re.IGNORECASE)
_RELOAD_KEY_RE = re.compile(r"nl\(['\"]([^'\"]+)['\"]\)")

_IMAGE_EXCEPTION_PATTERNS: List[Tuple[str, str, str]] = [
    (
        "Downloading original files of this gallery during peak hours requires GP, and you do not have enough.",
        "pause",
        "高峰期下载原图需要消耗 GP，当前 GP 不足",
    ),
    (
        "Downloading original files of this gallery requires GP, and you do not have enough.",
        "pause",
        "旧画廊下载原图需要消耗 GP，当前 GP 不足",
    ),
    (
        "You have reached the image limit, and do not have sufficient GP to buy a download quota.",
        "pause_all",
        "已达到 E-Hentai 图片下载配额上限 (509)",
    ),
    ("Invalid token", "reparse", "图片链接 Token 已失效，需重新解析"),
    ("Invalid request", "reparse", "无效的图片请求，需重新解析"),
    ("An error has occurred", "reparse", "E-Hentai 节点返回错误，需重新解析"),
]


class EHSiteError(Exception):
    """Raised when E-Hentai returns a site-level error (ban, deleted gallery, etc.)."""

    def __init__(self, message: str, pause_all: bool = False):
        super().__init__(message)
        self.message = message
        self.pause_all = pause_all


class EHQuotaExceededError(EHSiteError):
    """Raised when E-Hentai returns the 509 image quota limit image."""

    def __init__(self, message: str = "已达到 E-Hentai 图片下载配额上限 (509)"):
        super().__init__(message, pause_all=True)


class EHParseError(Exception):
    """Raised when expected HTML structures cannot be parsed."""


def parse_gallery_url(url: str) -> Optional[Tuple[int, str]]:
    if not url:
        return None
    m = _GALLERY_URL_RE.search(url)
    if not m:
        return None
    return int(m.group(1)), m.group(2)


def normalize_namespace(ns: str) -> str:
    clean = (ns or "").strip().lower()
    if not clean:
        return ""
    return EH_NAMESPACE_ALIASES.get(clean, clean)


def format_tag_token(namespace: str, key: str, excluded: bool = False) -> str:
    ns = normalize_namespace(namespace)
    clean_key = (key or "").replace('"', "").strip()
    if not clean_key:
        return ""
    prefix = "-" if excluded else ""
    if ns == "uploader":
        return f'{prefix}uploader:"{clean_key}"'
    if ns in ("", "temp"):
        if " " in clean_key:
            return f'{prefix}"{clean_key}$"'
        return f"{prefix}{clean_key}$"
    return f'{prefix}{ns}:"{clean_key}$"'


def build_search_params(
    keyword: str = "",
    excluded_categories: Optional[List[str]] = None,
    next_gid: Optional[str] = None,
    prev_gid: Optional[str] = None,
    min_rating: int = 0,
    tags: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    params: Dict[str, Any] = {}
    search_parts: List[str] = []
    for t in tags or []:
        if not isinstance(t, dict):
            continue
        token = format_tag_token(
            str(t.get("namespace") or ""),
            str(t.get("key") or ""),
            bool(t.get("excluded", False)),
        )
        if token:
            search_parts.append(token)

    kw = (keyword or "").strip()
    if kw:
        search_parts.append(kw)

    if search_parts:
        params["f_search"] = " ".join(search_parts)

    f_cats = 0
    for cat in excluded_categories or []:
        f_cats += EH_CATEGORIES.get(cat.strip().lower(), 0)
    if f_cats > 0:
        params["f_cats"] = f_cats

    if min_rating and 2 <= int(min_rating) <= 5:
        params["f_srdd"] = int(min_rating)

    if next_gid:
        params["next"] = str(next_gid)
    if prev_gid:
        params["prev"] = str(prev_gid)

    return params


def parse_tag_suggestions(data: Any) -> List[Dict[str, str]]:
    """Parse E-Hentai tagsuggest API JSON response."""
    if not isinstance(data, dict):
        return []
    raw_tags = data.get("tags")
    if not isinstance(raw_tags, dict):
        return []

    seen = set()
    results: List[Dict[str, str]] = []
    for item in raw_tags.values():
        if not isinstance(item, dict):
            continue
        ns = normalize_namespace(str(item.get("ns") or ""))
        key = str(item.get("tn") or "").strip()
        if not key:
            continue
        pair = (ns, key)
        if pair in seen:
            continue
        seen.add(pair)
        results.append({
            "namespace": ns,
            "key": key,
            "token": format_tag_token(ns, key),
        })
    return results


def match_image_error(text: str) -> Optional[Tuple[str, str]]:
    """Match HTML error page contents returned instead of image bytes."""
    if not text or not text.strip():
        return ("reparse", "下载到空图片数据，需重新解析")
    for pattern, action, msg in _IMAGE_EXCEPTION_PATTERNS:
        if pattern in text:
            return (action, msg)
    return ("pause", f"图片节点返回异常页面: {text[:120].strip()}")


def _clean_style_url(style: str) -> str:
    m = _URL_IN_STYLE_RE.search(style or "")
    if not m:
        return ""
    raw = m.group(1).strip().strip("'\"")
    if raw.startswith("/"):
        return f"{EH_BASE_URL}{raw}"
    return raw


def _parse_rating_from_element(container: Optional[Tag]) -> float:
    if not container:
        return 0.0
    ir = container if ("ir" in (container.get("class") or [])) else container.select_one(".ir")
    if not ir:
        return 0.0
    style = ir.get("style", "")
    m = _BG_POS_RE.search(style)
    if not m:
        return 0.0
    x_offset = int(m.group(1))
    y_offset = int(m.group(2))
    val = 5.0 - (-x_offset / 16.0) - (0.5 if y_offset == -21 else 0.0)
    return max(0.0, min(5.0, round(val, 1)))


def _parse_page_count(container: Tag) -> Optional[int]:
    for text in container.stripped_strings:
        m = _PAGE_COUNT_RE.search(text)
        if m:
            return int(m.group(1))
    return None


def _parse_tags_from_container(container: Tag) -> Tuple[List[str], Optional[str]]:
    tags: List[str] = []
    language: Optional[str] = None
    for el in container.select(".gt, .gtl, .gtw, [title]"):
        title = el.get("title", "").strip()
        if ":" not in title:
            continue
        ns, key = title.split(":", 1)
        ns = ns.strip() or "temp"
        key = key.strip()
        if not key:
            continue
        pair = f"{ns}:{key}"
        if pair not in tags:
            tags.append(pair)
        if ns == "language" and key != "translated" and language is None:
            language = key
    return tags, language


def _check_site_ban(html: str) -> None:
    if "Your IP address has been temporarily banned" in html:
        raise EHSiteError("当前代理 IP 已被 E-Hentai 临时封禁，请更换节点或稍后再试", pause_all=True)
    if "IP address has been" in html and "banned" in html.lower():
        raise EHSiteError("当前代理 IP 已被 E-Hentai 封禁", pause_all=True)


def _parse_compact_row(tr: Tag) -> Optional[Dict[str, Any]]:
    link_el = tr.select_one(".gl3c.glname > a") or tr.select_one(".gl3c a")
    if not link_el:
        return None
    href = link_el.get("href", "")
    parsed = parse_gallery_url(href)
    if not parsed:
        return None
    gid, token = parsed

    title_el = tr.select_one(".glink")
    title = title_el.get_text(strip=True) if title_el else link_el.get_text(strip=True)

    cat_el = tr.select_one(".cn")
    category = cat_el.get_text(strip=True) if cat_el else ""

    img = tr.select_one(".gl2c .glthumb img") or tr.select_one(".gl2c img")
    cover_url = (img.get("data-src") or img.get("src") or "") if img else ""

    tags, language = _parse_tags_from_container(tr)
    uploader_el = tr.select_one(".gl4c.glhide a") or tr.select_one(".gl4c a")
    uploader = uploader_el.get_text(strip=True) if uploader_el else None

    pub_el = tr.select_one(f"#posted_{gid}") or tr.select_one(".gl2c > div:nth-child(2) > [id]")
    publish_time = pub_el.get_text(strip=True) if pub_el else ""

    return {
        "gid": gid,
        "token": token,
        "url": href.split("?")[0],
        "title": title,
        "category": category,
        "cover_url": cover_url,
        "page_count": _parse_page_count(tr),
        "rating": _parse_rating_from_element(tr),
        "uploader": uploader,
        "publish_time": publish_time,
        "tags": tags,
        "language": language or "",
    }


def _parse_extended_row(tr: Tag) -> Optional[Dict[str, Any]]:
    link_el = tr.select_one(".gl1e a") or tr.select_one(".gl2e a")
    if not link_el:
        return None
    href = link_el.get("href", "")
    parsed = parse_gallery_url(href)
    if not parsed:
        return None
    gid, token = parsed

    title_el = tr.select_one(".glink")
    title = title_el.get_text(strip=True) if title_el else ""

    cat_el = tr.select_one(".cn")
    category = cat_el.get_text(strip=True) if cat_el else ""

    img = tr.select_one(".gl1e img")
    cover_url = (img.get("data-src") or img.get("src") or "") if img else ""

    tags, language = _parse_tags_from_container(tr)
    uploader_el = tr.select_one(".gl3e a")
    uploader = uploader_el.get_text(strip=True) if uploader_el else None

    pub_el = tr.select_one(f"#posted_{gid}") or tr.select_one(".gl3e > div[id]")
    publish_time = pub_el.get_text(strip=True) if pub_el else ""

    return {
        "gid": gid,
        "token": token,
        "url": href.split("?")[0],
        "title": title,
        "category": category,
        "cover_url": cover_url,
        "page_count": _parse_page_count(tr),
        "rating": _parse_rating_from_element(tr),
        "uploader": uploader,
        "publish_time": publish_time,
        "tags": tags,
        "language": language or "",
    }


def _parse_minimal_row(tr: Tag) -> Optional[Dict[str, Any]]:
    link_el = tr.select_one(".gl3m.glname > a") or tr.select_one(".gl3m a")
    if not link_el:
        return None
    href = link_el.get("href", "")
    parsed = parse_gallery_url(href)
    if not parsed:
        return None
    gid, token = parsed

    title_el = tr.select_one(".glink")
    title = title_el.get_text(strip=True) if title_el else link_el.get_text(strip=True)

    cat_el = tr.select_one(".gl1m.glcat > div") or tr.select_one(".gl1m > div")
    category = cat_el.get_text(strip=True) if cat_el else ""

    img = tr.select_one(".gl2m .glthumb img") or tr.select_one(".gl2m img")
    cover_url = (img.get("data-src") or img.get("src") or "") if img else ""

    uploader_el = tr.select_one(".gl5m.glhide a")
    uploader = uploader_el.get_text(strip=True) if uploader_el else None

    pub_el = tr.select_one(f"#posted_{gid}")
    publish_time = pub_el.get_text(strip=True) if pub_el else ""

    return {
        "gid": gid,
        "token": token,
        "url": href.split("?")[0],
        "title": title,
        "category": category,
        "cover_url": cover_url,
        "page_count": _parse_page_count(tr),
        "rating": _parse_rating_from_element(tr),
        "uploader": uploader,
        "publish_time": publish_time,
        "tags": [],
        "language": "",
    }


def _parse_thumbnail_card(div: Tag) -> Optional[Dict[str, Any]]:
    link_el = div.select_one("a")
    if not link_el:
        return None
    href = link_el.get("href", "")
    parsed = parse_gallery_url(href)
    if not parsed:
        return None
    gid, token = parsed

    title_el = div.select_one(".glink")
    title = title_el.get_text(strip=True) if title_el else ""

    cat_el = div.select_one(".cs")
    category = cat_el.get_text(strip=True) if cat_el else ""

    img = div.select_one(".gl3t img") or div.select_one("img")
    cover_url = (img.get("data-src") or img.get("src") or "") if img else ""

    pub_el = div.select_one(f"#posted_{gid}")
    publish_time = pub_el.get_text(strip=True) if pub_el else ""

    return {
        "gid": gid,
        "token": token,
        "url": href.split("?")[0],
        "title": title,
        "category": category,
        "cover_url": cover_url,
        "page_count": _parse_page_count(div),
        "rating": _parse_rating_from_element(div),
        "uploader": None,
        "publish_time": publish_time,
        "tags": [],
        "language": "",
    }


def parse_gallery_list(html: str) -> Dict[str, Any]:
    """Parse E-Hentai search/index HTML across Compact, Extended, Minimal, and Thumbnail modes."""
    _check_site_ban(html)
    soup = BeautifulSoup(html, "html.parser")

    galleries: List[Dict[str, Any]] = []

    if soup.select_one(".itg.gltc"):
        for tr in soup.select(".itg.gltc tr"):
            if tr.find("th") or len(tr.find_all("td", recursive=False)) <= 1:
                continue
            item = _parse_compact_row(tr)
            if item:
                galleries.append(item)
    elif soup.select_one(".itg.glte"):
        for tr in soup.select(".itg.glte tr"):
            if len(tr.find_all("td", recursive=False)) <= 1:
                continue
            item = _parse_extended_row(tr)
            if item:
                galleries.append(item)
    elif soup.select_one(".itg.gltm"):
        for tr in soup.select(".itg.gltm tr"):
            if tr.find("th") or len(tr.find_all("td", recursive=False)) <= 1:
                continue
            item = _parse_minimal_row(tr)
            if item:
                galleries.append(item)
    elif soup.select_one(".itg.gld"):
        for div in soup.select(".itg.gld > div"):
            item = _parse_thumbnail_card(div)
            if item:
                galleries.append(item)

    prev_el = soup.select_one("#uprev")
    prev_href = prev_el.get("href", "") if prev_el else ""
    prev_match = re.search(r"prev=([\d-]+)", prev_href)
    prev_gid = prev_match.group(1) if prev_match else None

    next_el = soup.select_one("#unext")
    next_href = next_el.get("href", "") if next_el else ""
    next_match = re.search(r"next=([\d-]+)", next_href)
    next_gid = next_match.group(1) if next_match else None

    search_text_el = soup.select_one(".searchtext")
    total_text = search_text_el.get_text(" ", strip=True) if search_text_el else ""

    return {
        "galleries": galleries,
        "prev_gid": prev_gid,
        "next_gid": next_gid,
        "total_text": total_text,
    }


def _parse_thumbnails_from_detail(soup: BeautifulSoup) -> List[Dict[str, str]]:
    gdt = soup.select_one("#gdt")
    if not gdt:
        return []

    thumbnails: List[Dict[str, str]] = []

    # 1. Legacy small thumbnails (.gdtm)
    gdtm_items = gdt.select(".gdtm")
    if gdtm_items:
        for el in gdtm_items:
            a = el.select_one("a")
            div = el.select_one("div[style]")
            if a and a.get("href"):
                thumbnails.append({
                    "href": a["href"],
                    "thumb_url": _clean_style_url(div.get("style", "") if div else ""),
                })
        return thumbnails

    # 2. Legacy large thumbnails (.gdtl)
    gdtl_items = gdt.select(".gdtl")
    if gdtl_items:
        for el in gdtl_items:
            a = el.select_one("a")
            img = el.select_one("img")
            if a and a.get("href"):
                thumbnails.append({
                    "href": a["href"],
                    "thumb_url": (img.get("src") or "") if img else "",
                })
        return thumbnails

    # 3. 2024-10-15+ layout (#gdt with direct <a> items)
    for a in gdt.select("a"):
        href = a.get("href", "")
        if "/s/" not in href:
            continue
        div = a.select_one("div[style]")
        img = a.select_one("img")
        thumb_url = _clean_style_url(div.get("style", "") if div else "")
        if not thumb_url and img:
            thumb_url = img.get("src") or img.get("data-src") or ""
        thumbnails.append({
            "href": href,
            "thumb_url": thumb_url,
        })

    return thumbnails


def parse_detail_page(html: str, gallery_url: str = "") -> Dict[str, Any]:
    """Parse E-Hentai gallery detail page (metadata, tags, thumbnail page count & image hrefs)."""
    _check_site_ban(html)
    soup = BeautifulSoup(html, "html.parser")

    removed_el = soup.select_one(".d > p")
    if removed_el and ("removed" in removed_el.get_text() or "unavailable" in removed_el.get_text()):
        raise EHSiteError(f"画廊不可用: {removed_el.get_text(strip=True)}")

    title_el = soup.select_one("#gn")
    if not title_el:
        if "Gallery not found" in html:
            raise EHSiteError("画廊不存在或已被删除")
        raise EHParseError("无法解析画廊详情页 (#gn 缺失)")

    title = title_el.get_text(strip=True)
    gj_el = soup.select_one("#gj")
    japanese_title = gj_el.get_text(strip=True) if gj_el else ""

    cover_div = soup.select_one("#gd1 > div")
    cover_url = _clean_style_url(cover_div.get("style", "") if cover_div else "")

    cat_el = soup.select_one("#gdc")
    category = cat_el.get_text(strip=True) if cat_el else ""

    uploader_el = soup.select_one("#gdn a")
    uploader = uploader_el.get_text(strip=True) if uploader_el else None

    rating_label = soup.select_one("#rating_label")
    rating_text = rating_label.get_text(strip=True) if rating_label else ""
    rating_match = re.search(r"Average:\s*([\d.]+)", rating_text)
    rating = float(rating_match.group(1)) if rating_match else 0.0

    publish_time = ""
    language = ""
    size = ""
    page_count = 0

    for tr in soup.select("#gdd table tr"):
        key_el = tr.select_one(".gdt1")
        val_el = tr.select_one(".gdt2")
        if not key_el or not val_el:
            continue
        k = key_el.get_text(strip=True).lower()
        v = val_el.get_text(" ", strip=True)
        if k.startswith("posted"):
            publish_time = v
        elif k.startswith("language"):
            language = v.split()[0] if v else ""
        elif k.startswith("file size"):
            size = v
        elif k.startswith("length"):
            m = re.search(r"(\d+)", v.replace(",", ""))
            if m:
                page_count = int(m.group(1))

    tags: Dict[str, List[str]] = {}
    for tr in soup.select("#taglist table tr"):
        tds = tr.select("td")
        if not tds:
            continue
        for div in tr.select("div[id]"):
            div_id = div.get("id", "")
            # e.g., td_female:twintails or td_temp_tag
            raw_pair = div_id[3:] if div_id.startswith("td_") else div_id
            if ":" in raw_pair:
                ns, key = raw_pair.split(":", 1)
            else:
                ns, key = "temp", raw_pair
            ns = ns.strip() or "temp"
            key = key.replace("_", " ").strip()
            if key:
                tags.setdefault(ns, [])
                if key not in tags[ns]:
                    tags[ns].append(key)

    thumbnails = _parse_thumbnails_from_detail(soup)

    gpc_el = soup.select_one(".gtb > .gpc")
    gpc_text = gpc_el.get_text(strip=True).replace(",", "") if gpc_el else ""
    range_match = _RANGE_RE.search(gpc_text)
    if range_match:
        image_no_from = int(range_match.group(1)) - 1
        image_no_to = int(range_match.group(2)) - 1
        image_count = int(range_match.group(3))
    else:
        image_no_from = 0
        image_no_to = max(0, len(thumbnails) - 1)
        image_count = page_count or len(thumbnails)

    if page_count == 0:
        page_count = image_count

    thumbnails_page_count = 1
    ptt_tds = soup.select(".ptt tr td")
    if len(ptt_tds) >= 2:
        a = ptt_tds[-2].select_one("a")
        if a and a.get_text(strip=True).isdigit():
            thumbnails_page_count = int(a.get_text(strip=True))

    parsed_url = parse_gallery_url(gallery_url)
    gid, token = parsed_url if parsed_url else (0, "")

    return {
        "gid": gid,
        "token": token,
        "url": gallery_url,
        "title": title,
        "japanese_title": japanese_title,
        "cover_url": cover_url,
        "category": category,
        "uploader": uploader,
        "rating": rating,
        "publish_time": publish_time,
        "language": language,
        "size": size,
        "page_count": page_count,
        "tags": tags,
        "thumbnails": thumbnails,
        "thumbnails_page_count": thumbnails_page_count,
        "image_no_from": image_no_from,
        "image_no_to": image_no_to,
        "image_count": image_count,
    }


def parse_image_page(html: str) -> Dict[str, Any]:
    """Parse E-Hentai single image page (/s/...) for actual image URL and reload key."""
    _check_site_ban(html)
    soup = BeautifulSoup(html, "html.parser")

    img = soup.select_one("#img")
    if not img or not img.get("src"):
        if soup.select_one("#pane_images"):
            raise EHParseError("不支持的 Multi-Page Viewer 页面样式")
        raise EHParseError("无法在图片页找到图片地址 (#img)")

    image_url = img["src"]
    if "509.gif" in image_url or "509s.gif" in image_url:
        raise EHQuotaExceededError()

    reload_key: Optional[str] = None
    loadfail = soup.select_one("#loadfail")
    if loadfail:
        onclick = loadfail.get("onclick", "")
        m = _RELOAD_KEY_RE.search(onclick)
        if m:
            reload_key = m.group(1)

    filename_hint = ""
    i2_div = soup.select_one("#i2 > div")
    if i2_div:
        txt = i2_div.get_text(" ", strip=True)
        if "::" in txt:
            filename_hint = txt.split("::", 1)[0].strip()

    return {
        "image_url": image_url,
        "reload_key": reload_key,
        "filename_hint": filename_hint,
    }
