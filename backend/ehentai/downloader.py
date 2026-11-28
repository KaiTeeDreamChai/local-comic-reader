import asyncio
import json
import os
import re
import shutil
import time
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from ..config import CONFIG_DIR, add_bookshelf, get_ehentai_config, get_ehentai_download_dir
from ..utils import IMAGE_EXTENSIONS, encode_path, is_path_allowed, natural_sort_key
from .client import EHClient, eh_client
from .parser import EHQuotaExceededError, EHSiteError, match_image_error

DOWNLOADS_STATE_FILE = CONFIG_DIR / "ehentai_downloads.json"

_INVALID_FILENAME_CHARS_RE = re.compile(r'[\\/:*?"<>|\r\n\t]+')
_CONTENT_TYPE_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "image/avif": ".avif",
}


def sanitize_title(title: str, gid: int) -> str:
    cleaned = _INVALID_FILENAME_CHARS_RE.sub(" ", title or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > 80:
        cleaned = cleaned[:80].rstrip(" .")
    return cleaned or f"gallery_{gid}"


def _infer_image_ext(content_type: str, image_url: str) -> str:
    if content_type in _CONTENT_TYPE_EXT:
        return _CONTENT_TYPE_EXT[content_type]
    suffix = Path(urlsplit(image_url).path).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return suffix
    return ".jpg"


class _SpeedTracker:
    def __init__(self, window_sec: float = 3.0):
        self.window_sec = window_sec
        self.samples: Deque[Tuple[float, int]] = deque()

    def add(self, nbytes: int) -> None:
        now = time.monotonic()
        self.samples.append((now, nbytes))
        self._trim(now)

    def _trim(self, now: float) -> None:
        cutoff = now - self.window_sec
        while self.samples and self.samples[0][0] < cutoff:
            self.samples.popleft()

    def speed_bps(self) -> int:
        now = time.monotonic()
        self._trim(now)
        if not self.samples:
            return 0
        total = sum(b for _, b in self.samples)
        span = max(0.5, now - self.samples[0][0])
        return int(total / span)


class EHDownloadManager:
    """Manages async E-Hentai gallery downloads, state persistence, and auto-bookshelf registration."""

    def __init__(self, state_file: Optional[Path] = None):
        self.state_file = state_file or DOWNLOADS_STATE_FILE
        self._tasks: Dict[int, Dict[str, Any]] = {}
        self._running_jobs: Dict[int, asyncio.Task] = {}
        self._cancel_events: Dict[int, asyncio.Event] = {}
        self._speed_trackers: Dict[int, _SpeedTracker] = {}
        self._load_state()

    def _load_state(self) -> None:
        if not self.state_file.exists():
            self._tasks = {}
            return
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                loaded: Dict[int, Dict[str, Any]] = {}
                for item in raw:
                    if not isinstance(item, dict) or "gid" not in item:
                        continue
                    gid = int(item["gid"])
                    # Any previously active task becomes paused after process restart
                    if item.get("status") in ("queued", "downloading"):
                        item["status"] = "paused"
                    item["speed_bps"] = 0
                    loaded[gid] = item
                self._tasks = loaded
        except Exception as e:
            print(f"Error loading E-Hentai downloads state: {e}")
            self._tasks = {}

    def _save_state(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        ordered = sorted(self._tasks.values(), key=lambda x: x.get("created_at", 0), reverse=True)
        tmp_path = self.state_file.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, self.state_file)

    def ensure_bookshelf_registered(self, download_dir: Optional[Path] = None) -> Dict[str, Any]:
        target_dir = (download_dir or get_ehentai_download_dir()).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        cfg = get_ehentai_config()
        return add_bookshelf(str(target_dir), name=cfg.get("bookshelf_name", "E-Hentai"))

    def list_tasks(self) -> List[Dict[str, Any]]:
        result = []
        for item in sorted(self._tasks.values(), key=lambda x: x.get("created_at", 0), reverse=True):
            copy_item = dict(item)
            gid = int(copy_item["gid"])
            if copy_item.get("status") == "downloading" and gid in self._speed_trackers:
                copy_item["speed_bps"] = self._speed_trackers[gid].speed_bps()
            else:
                copy_item["speed_bps"] = 0
            result.append(copy_item)
        return result

    def get_downloaded_map(self) -> Dict[int, Dict[str, Any]]:
        mapping: Dict[int, Dict[str, Any]] = {}
        for gid, item in self._tasks.items():
            status = item.get("status")
            local_path = item.get("local_path") or ""
            if status == "completed" and local_path and not Path(local_path).exists():
                continue
            mapping[gid] = {
                "status": status,
                "downloaded_pages": item.get("downloaded_pages", 0),
                "total_pages": item.get("total_pages", 0),
                "local_comic_id": item.get("local_comic_id", ""),
                "download_format": item.get("download_format", "folder"),
            }
        return mapping

    async def enqueue(
        self,
        gid: int,
        token: str,
        title: str,
        cover_url: str = "",
        category: str = "",
        download_format: Optional[str] = None,
        client_override: Optional[EHClient] = None,
        download_dir_override: Optional[Path] = None,
    ) -> Dict[str, Any]:
        gid = int(gid)
        cfg = get_ehentai_config()
        fmt = (download_format or cfg.get("download_format") or "folder").strip().lower()
        if fmt not in ("folder", "zip"):
            fmt = "folder"

        existing = self._tasks.get(gid)
        if existing:
            if existing.get("status") in ("queued", "downloading"):
                return dict(existing)
            if existing.get("status") == "completed":
                lp = existing.get("local_path", "")
                if lp and Path(lp).exists():
                    return dict(existing)

        download_dir = (download_dir_override or get_ehentai_download_dir()).resolve()
        self.ensure_bookshelf_registered(download_dir)

        safe_name = f"[{gid}] {sanitize_title(title, gid)}"
        staging_dir = (download_dir / safe_name).resolve()
        if not is_path_allowed(staging_dir, [download_dir]):
            raise PermissionError("下载目标目录越界")

        now = int(time.time())
        task_record: Dict[str, Any] = {
            "gid": gid,
            "token": token,
            "title": title or f"Gallery {gid}",
            "cover_url": cover_url or "",
            "category": category or "",
            "download_format": fmt,
            "status": "queued",
            "total_pages": 0,
            "downloaded_pages": 0,
            "speed_bps": 0,
            "error": "",
            "staging_dir": str(staging_dir),
            "local_path": "",
            "local_comic_id": "",
            "created_at": existing.get("created_at", now) if existing else now,
            "updated_at": now,
        }
        self._tasks[gid] = task_record
        self._save_state()

        self._start_background_job(gid, client_override=client_override, download_dir=download_dir)
        return dict(task_record)

    def _start_background_job(
        self,
        gid: int,
        client_override: Optional[EHClient] = None,
        download_dir: Optional[Path] = None,
    ) -> None:
        old_job = self._running_jobs.get(gid)
        if old_job and not old_job.done():
            return
        cancel_event = asyncio.Event()
        self._cancel_events[gid] = cancel_event
        self._speed_trackers[gid] = _SpeedTracker()
        job = asyncio.create_task(
            self._run_download(gid, cancel_event, client=client_override or eh_client, download_dir=download_dir)
        )
        self._running_jobs[gid] = job

    async def pause(self, gid: int) -> Dict[str, Any]:
        gid = int(gid)
        task = self._tasks.get(gid)
        if not task:
            raise KeyError("下载任务不存在")
        ev = self._cancel_events.get(gid)
        if ev:
            ev.set()
        job = self._running_jobs.get(gid)
        if job and not job.done():
            job.cancel()
            try:
                await job
            except BaseException:
                pass
        if task.get("status") in ("queued", "downloading"):
            task["status"] = "paused"
            task["speed_bps"] = 0
            task["updated_at"] = int(time.time())
            self._save_state()
        return dict(task)

    async def resume(self, gid: int, client_override: Optional[EHClient] = None) -> Dict[str, Any]:
        gid = int(gid)
        task = self._tasks.get(gid)
        if not task:
            raise KeyError("下载任务不存在")
        if task.get("status") == "completed" and task.get("local_path") and Path(task["local_path"]).exists():
            return dict(task)
        task["status"] = "queued"
        task["error"] = ""
        task["updated_at"] = int(time.time())
        self._save_state()
        self._start_background_job(gid, client_override=client_override)
        return dict(task)

    async def retry(self, gid: int, client_override: Optional[EHClient] = None) -> Dict[str, Any]:
        return await self.resume(gid, client_override=client_override)

    async def cancel(self, gid: int, delete_files: bool = False) -> bool:
        gid = int(gid)
        task = self._tasks.get(gid)
        if not task:
            return False
        ev = self._cancel_events.get(gid)
        if ev:
            ev.set()
        job = self._running_jobs.get(gid)
        if job and not job.done():
            job.cancel()
            try:
                await job
            except BaseException:
                pass

        if delete_files:
            download_dir = get_ehentai_download_dir()
            for p_str in (task.get("staging_dir"), task.get("local_path")):
                if not p_str:
                    continue
                p = Path(p_str).resolve()
                if is_path_allowed(p, [download_dir]) and p != download_dir:
                    if p.is_dir():
                        shutil.rmtree(p, ignore_errors=True)
                    elif p.is_file():
                        p.unlink(missing_ok=True)

        self._tasks.pop(gid, None)
        self._running_jobs.pop(gid, None)
        self._cancel_events.pop(gid, None)
        self._speed_trackers.pop(gid, None)
        self._save_state()
        return True

    def _pause_all_active(self, reason: str, exclude_gid: Optional[int] = None) -> None:
        for other_gid, other_task in self._tasks.items():
            if other_gid == exclude_gid:
                continue
            if other_task.get("status") in ("queued", "downloading"):
                other_task["status"] = "paused"
                other_task["error"] = reason
                other_task["speed_bps"] = 0
                other_task["updated_at"] = int(time.time())
                ev = self._cancel_events.get(other_gid)
                if ev:
                    ev.set()
                job = self._running_jobs.get(other_gid)
                if job and not job.done():
                    job.cancel()
        self._save_state()

    @staticmethod
    def _find_existing_page_file(staging_dir: Path, serial_no: int) -> Optional[Path]:
        prefix = f"{serial_no + 1:04d}."
        if not staging_dir.exists():
            return None
        for entry in staging_dir.iterdir():
            if (
                entry.is_file()
                and entry.name.startswith(prefix)
                and not entry.name.endswith(".part")
                and entry.suffix.lower() in IMAGE_EXTENSIONS
            ):
                return entry
        return None

    async def _run_download(
        self,
        gid: int,
        cancel_event: asyncio.Event,
        client: EHClient,
        download_dir: Optional[Path] = None,
    ) -> None:
        task = self._tasks.get(gid)
        if not task:
            return

        active_download_dir = (download_dir or get_ehentai_download_dir()).resolve()
        staging_dir = Path(task["staging_dir"]).resolve()
        if not is_path_allowed(staging_dir, [active_download_dir]):
            task["status"] = "error"
            task["error"] = "下载路径越界"
            self._save_state()
            return

        staging_dir.mkdir(parents=True, exist_ok=True)
        token = task["token"]
        task["status"] = "downloading"
        task["error"] = ""
        task["updated_at"] = int(time.time())
        self._save_state()

        try:
            # Stage 1: Fetch detail pages and collect all image page hrefs
            first_detail = await client.fetch_detail_page(gid, token, page=0)
            total_pages = int(first_detail.get("image_count") or first_detail.get("page_count") or len(first_detail.get("thumbnails") or []))
            if total_pages <= 0:
                raise EHSiteError("该画廊没有可下载的图片页")

            task["total_pages"] = total_pages
            if first_detail.get("title"):
                task["title"] = first_detail["title"]
            if first_detail.get("cover_url") and not task.get("cover_url"):
                task["cover_url"] = first_detail["cover_url"]
            self._save_state()

            href_map: Dict[int, str] = {}
            start_idx = int(first_detail.get("image_no_from", 0))
            for i, thumb in enumerate(first_detail.get("thumbnails") or []):
                href_map[start_idx + i] = thumb["href"]

            thumb_pages = max(1, int(first_detail.get("thumbnails_page_count", 1)))
            for p_idx in range(1, thumb_pages):
                if cancel_event.is_set():
                    raise asyncio.CancelledError()
                if len(href_map) >= total_pages:
                    break
                page_detail = await client.fetch_detail_page(gid, token, page=p_idx)
                p_start = int(page_detail.get("image_no_from", len(href_map)))
                for i, thumb in enumerate(page_detail.get("thumbnails") or []):
                    href_map[p_start + i] = thumb["href"]

            # Stage 2 & 3: Concurrent image page parse + stream download
            cfg = get_ehentai_config()
            concurrency = max(1, min(5, int(cfg.get("concurrency", 2))))
            sem = asyncio.Semaphore(concurrency)
            tracker = self._speed_trackers.setdefault(gid, _SpeedTracker())

            # Count already downloaded pages (resume)
            done_count = sum(1 for idx in range(total_pages) if self._find_existing_page_file(staging_dir, idx) is not None)
            task["downloaded_pages"] = done_count
            self._save_state()

            async def process_single_page(serial_no: int) -> None:
                if cancel_event.is_set():
                    raise asyncio.CancelledError()
                if self._find_existing_page_file(staging_dir, serial_no) is not None:
                    return

                href = href_map.get(serial_no)
                if not href:
                    raise EHSiteError(f"第 {serial_no + 1} 页图片链接缺失")

                async with sem:
                    reload_key: Optional[str] = None
                    last_err: Optional[Exception] = None
                    for attempt in range(3):
                        if cancel_event.is_set():
                            raise asyncio.CancelledError()
                        try:
                            img_info = await client.fetch_image_page(href, reload_key=reload_key)
                            image_url = img_info["image_url"]
                            reload_key = img_info.get("reload_key") or reload_key

                            part_path = staging_dir / f"{serial_no + 1:04d}.part"
                            if part_path.exists():
                                part_path.unlink(missing_ok=True)

                            content_type, html_err = await client.stream_download_image(
                                image_url,
                                part_path,
                                cancel_event=cancel_event,
                                progress_cb=tracker.add,
                            )

                            if html_err is not None:
                                part_path.unlink(missing_ok=True)
                                matched = match_image_error(html_err)
                                action, msg = matched if matched else ("pause", "图片下载返回异常 HTML")
                                if action == "reparse":
                                    last_err = EHSiteError(msg)
                                    continue
                                raise EHSiteError(msg, pause_all=(action == "pause_all"))

                            ext = _infer_image_ext(content_type, image_url)
                            final_img_path = staging_dir / f"{serial_no + 1:04d}{ext}"
                            os.replace(part_path, final_img_path)

                            task["downloaded_pages"] = sum(
                                1 for idx in range(total_pages) if self._find_existing_page_file(staging_dir, idx) is not None
                            )
                            task["updated_at"] = int(time.time())
                            self._save_state()
                            return
                        except (EHQuotaExceededError, EHSiteError) as e:
                            if e.pause_all:
                                raise
                            last_err = e
                            if attempt == 2:
                                raise
                        except asyncio.CancelledError:
                            raise
                        except Exception as e:
                            last_err = e
                            if attempt == 2:
                                raise
                            await asyncio.sleep(0.5 * (attempt + 1))

                    if last_err:
                        raise last_err

            await asyncio.gather(*(process_single_page(i) for i in range(total_pages)))

            # Write hidden metadata file (ignored by LibraryScanner)
            meta_path = staging_dir / ".eh_meta.json"
            meta_payload = {
                "gid": gid,
                "token": token,
                "title": task["title"],
                "category": task.get("category", ""),
                "tags": first_detail.get("tags", {}),
                "uploader": first_detail.get("uploader"),
                "rating": first_detail.get("rating"),
                "page_count": total_pages,
                "downloaded_at": int(time.time()),
            }
            meta_path.write_text(json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8")

            final_path = staging_dir
            if task.get("download_format") == "zip":
                zip_path = (active_download_dir / f"{staging_dir.name}.zip").resolve()
                if not is_path_allowed(zip_path, [active_download_dir]):
                    raise PermissionError("ZIP 输出路径越界")
                zip_tmp = active_download_dir / f"{staging_dir.name}.zip.tmp"

                def _pack_zip() -> None:
                    imgs = [
                        e for e in staging_dir.iterdir()
                        if e.is_file() and e.suffix.lower() in IMAGE_EXTENSIONS and not e.name.startswith(".")
                    ]
                    imgs.sort(key=lambda x: natural_sort_key(x.name))
                    with zipfile.ZipFile(zip_tmp, "w", compression=zipfile.ZIP_STORED) as zf:
                        for img_file in imgs:
                            zf.write(str(img_file), arcname=img_file.name)
                    os.replace(zip_tmp, zip_path)
                    shutil.rmtree(staging_dir, ignore_errors=True)

                await asyncio.to_thread(_pack_zip)
                final_path = zip_path

            self.ensure_bookshelf_registered(active_download_dir)
            task["status"] = "completed"
            task["speed_bps"] = 0
            task["error"] = ""
            task["downloaded_pages"] = total_pages
            task["local_path"] = str(final_path.resolve())
            task["local_comic_id"] = encode_path(str(final_path.resolve()))
            task["updated_at"] = int(time.time())
            self._save_state()

        except asyncio.CancelledError:
            if task.get("status") == "downloading":
                task["status"] = "paused"
            task["speed_bps"] = 0
            task["updated_at"] = int(time.time())
            self._save_state()
        except EHSiteError as e:
            task["speed_bps"] = 0
            task["error"] = e.message
            task["updated_at"] = int(time.time())
            if e.pause_all:
                task["status"] = "paused"
                self._pause_all_active(e.message, exclude_gid=gid)
            else:
                task["status"] = "error"
                self._save_state()
        except Exception as e:
            task["status"] = "error"
            task["speed_bps"] = 0
            task["error"] = str(e)
            task["updated_at"] = int(time.time())
            self._save_state()
        finally:
            self._running_jobs.pop(gid, None)
            self._cancel_events.pop(gid, None)


eh_download_manager = EHDownloadManager()
