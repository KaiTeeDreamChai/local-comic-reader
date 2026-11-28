import asyncio
import hashlib
import ipaddress
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import urlencode, urlsplit, urlunsplit

import httpx

from ..config import CONFIG_DIR, get_ehentai_config
from .parser import (
    EH_API_URL,
    EH_BASE_URL,
    EHSiteError,
    build_search_params,
    format_tag_token,
    normalize_namespace,
    parse_detail_page,
    parse_gallery_list,
    parse_image_page,
    parse_tag_suggestions,
)

ALLOWED_IMAGE_HOST_SUFFIXES = ("ehgt.org", "e-hentai.org", "hath.network")
EH_COVER_CACHE_DIR = CONFIG_DIR / "cache" / "eh_covers"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def normalize_proxy_url(proxy_url: str) -> Optional[str]:
    clean = (proxy_url or "").strip()
    if not clean:
        return None
    if "://" not in clean:
        clean = f"http://{clean}"
    return clean


def is_allowed_eh_image_url(url: str) -> bool:
    """Strictly validate that an image URL belongs to whitelisted E-Hentai / Hath hosts (anti-SSRF)."""
    if not url or not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url.strip())
    except Exception:
        return False

    if parsed.scheme not in ("http", "https"):
        return False

    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        return False

    # Reject raw IP literals (v4 or v6)
    try:
        ipaddress.ip_address(hostname)
        return False
    except ValueError:
        pass

    return any(hostname == suffix or hostname.endswith(f".{suffix}") for suffix in ALLOWED_IMAGE_HOST_SUFFIXES)


def _sniff_image_content_type(data: bytes, fallback: str = "image/jpeg") -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return fallback


def _get_cover_cache_file(url: str) -> Path:
    EH_COVER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5(url.encode("utf-8")).hexdigest()
    return EH_COVER_CACHE_DIR / f"{digest}.bin"


class EHClient:
    """Async HTTP client for E-Hentai with proxy support and request rate limiting."""

    def __init__(self):
        self._rate_lock = asyncio.Lock()
        self._last_request_ts = 0.0
        self._suggest_cache: Dict[str, Tuple[float, Any]] = {}

    def _build_async_client(self, timeout_override: Optional[float] = None) -> httpx.AsyncClient:
        cfg = get_ehentai_config()
        proxy = normalize_proxy_url(cfg.get("proxy_url", ""))
        timeout_sec = float(timeout_override or cfg.get("timeout_seconds", 30))
        return httpx.AsyncClient(
            proxy=proxy,
            trust_env=not bool(proxy),
            timeout=httpx.Timeout(timeout_sec, connect=min(timeout_sec, 15.0)),
            follow_redirects=True,
            headers=DEFAULT_HEADERS,
            cookies={"nw": "1"},
        )

    async def _throttle(self) -> None:
        cfg = get_ehentai_config()
        interval = max(0.05, float(cfg.get("request_interval_ms", 400)) / 1000.0)
        async with self._rate_lock:
            now = time.monotonic()
            wait = interval - (now - self._last_request_ts)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request_ts = time.monotonic()

    async def _get_text(self, url: str, params: Optional[Dict[str, Any]] = None) -> str:
        await self._throttle()
        async with self._build_async_client() as client:
            resp = await client.get(url, params=params)
            if resp.status_code == 404:
                raise EHSiteError("请求的 E-Hentai 页面不存在 (404)")
            resp.raise_for_status()
            return resp.text

    async def test_connection(self) -> Dict[str, Any]:
        started = time.monotonic()
        async with self._build_async_client(timeout_override=15.0) as client:
            resp = await client.get(f"{EH_BASE_URL}/")
            latency_ms = int((time.monotonic() - started) * 1000)
            resp.raise_for_status()
            if "Your IP address has been temporarily banned" in resp.text:
                return {
                    "ok": False,
                    "latency_ms": latency_ms,
                    "status_code": resp.status_code,
                    "message": "连接成功，但当前代理 IP 已被 E-Hentai 临时封禁",
                }
            return {
                "ok": True,
                "latency_ms": latency_ms,
                "status_code": resp.status_code,
                "message": f"E-Hentai 连接成功（耗时 {latency_ms} ms）",
            }

    async def search_galleries(
        self,
        keyword: str = "",
        excluded_categories: Optional[List[str]] = None,
        next_gid: Optional[str] = None,
        prev_gid: Optional[str] = None,
        min_rating: int = 0,
        tags: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        params = build_search_params(
            keyword=keyword,
            excluded_categories=excluded_categories,
            next_gid=next_gid,
            prev_gid=prev_gid,
            min_rating=min_rating,
            tags=tags,
        )
        html = await self._get_text(f"{EH_BASE_URL}/", params=params)
        return parse_gallery_list(html)

    async def suggest_tags(self, text: str, namespace: str = "") -> list:
        clean_text = (text or "").strip()
        if not clean_text:
            return []

        norm_ns = normalize_namespace(namespace)
        if norm_ns == "uploader":
            return [{
                "namespace": "uploader",
                "key": clean_text,
                "token": format_tag_token("uploader", clean_text),
            }]

        query_text = f"{norm_ns}:{clean_text}" if (norm_ns and ":" not in clean_text) else clean_text
        cache_key = f"{norm_ns}|{query_text.lower()}"
        now = time.monotonic()
        cached = self._suggest_cache.get(cache_key)
        if cached and (now - cached[0]) < 300.0:
            return list(cached[1])

        await self._throttle()
        async with self._build_async_client(timeout_override=12.0) as client:
            resp = await client.post(
                EH_API_URL,
                json={"method": "tagsuggest", "text": query_text},
            )
            resp.raise_for_status()
            suggestions = parse_tag_suggestions(resp.json())

        if norm_ns and norm_ns != "temp":
            suggestions = [s for s in suggestions if s.get("namespace") == norm_ns]

        if len(self._suggest_cache) >= 200:
            oldest_key = next(iter(self._suggest_cache))
            self._suggest_cache.pop(oldest_key, None)
        self._suggest_cache[cache_key] = (now, suggestions)
        return list(suggestions)

    async def fetch_detail_page(self, gid: int, token: str, page: int = 0) -> Dict[str, Any]:
        gallery_url = f"{EH_BASE_URL}/g/{gid}/{token}/"
        html = await self._get_text(gallery_url, params={"p": page})
        return parse_detail_page(html, gallery_url=gallery_url)

    async def fetch_image_page(self, href: str, reload_key: Optional[str] = None) -> Dict[str, Any]:
        url = href
        if reload_key:
            parts = urlsplit(href)
            existing_qs = f"{parts.query}&" if parts.query else ""
            new_query = f"{existing_qs}{urlencode({'nl': reload_key})}"
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))
        html = await self._get_text(url)
        return parse_image_page(html)

    async def stream_download_image(
        self,
        url: str,
        dest_part_path: Path,
        cancel_event: Optional[asyncio.Event] = None,
        progress_cb: Optional[Callable[[int], None]] = None,
    ) -> Tuple[str, Optional[str]]:
        """Stream an image file to dest_part_path. Returns (content_type, html_error_text)."""
        async with self._build_async_client(timeout_override=90.0) as client:
            async with client.stream("GET", url) as resp:
                resp.raise_for_status()
                content_type = (resp.headers.get("content-type") or "application/octet-stream").split(";")[0].strip().lower()
                if content_type.startswith("text/html") or content_type.startswith("text/plain"):
                    body = await resp.aread()
                    return content_type, body.decode("utf-8", errors="replace")

                dest_part_path.parent.mkdir(parents=True, exist_ok=True)
                with open(dest_part_path, "wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=64 * 1024):
                        if cancel_event and cancel_event.is_set():
                            raise asyncio.CancelledError()
                        if chunk:
                            f.write(chunk)
                            if progress_cb:
                                progress_cb(len(chunk))

                return content_type, None

    async def fetch_image_bytes(self, url: str) -> Tuple[bytes, str]:
        async with self._build_async_client(timeout_override=20.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            raw_ct = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
            content_type = raw_ct if raw_ct.startswith("image/") else _sniff_image_content_type(resp.content)
            return resp.content, content_type


eh_client = EHClient()


async def fetch_proxy_image(url: str, client_override: Optional[EHClient] = None) -> Tuple[bytes, str]:
    """Fetch and disk-cache an E-Hentai cover or thumbnail safely."""
    if not is_allowed_eh_image_url(url):
        raise PermissionError("不允许代理非 E-Hentai 白名单域名的图片地址")

    cache_file = _get_cover_cache_file(url)
    if cache_file.exists():
        try:
            data = cache_file.read_bytes()
            if data:
                return data, _sniff_image_content_type(data)
        except Exception:
            pass

    active_client = client_override or eh_client
    data, content_type = await active_client.fetch_image_bytes(url)
    if data:
        try:
            cache_file.write_bytes(data)
        except Exception:
            pass
    return data, content_type
