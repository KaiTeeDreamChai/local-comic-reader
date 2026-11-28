import json
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel

from ..config import get_ehentai_config, get_ehentai_download_dir, save_ehentai_config
from ..ehentai.client import eh_client, fetch_proxy_image
from ..ehentai.downloader import eh_download_manager
from ..ehentai.parser import EHSiteError

router = APIRouter(prefix="/api/ehentai", tags=["E-Hentai"])


class EHConfigUpdate(BaseModel):
    proxy_url: Optional[str] = None
    download_dir: Optional[str] = None
    bookshelf_name: Optional[str] = None
    download_format: Optional[str] = None
    concurrency: Optional[int] = None
    request_interval_ms: Optional[int] = None
    timeout_seconds: Optional[int] = None


class EHDownloadCreate(BaseModel):
    gid: int
    token: str
    title: str
    cover_url: Optional[str] = ""
    category: Optional[str] = ""
    download_format: Optional[str] = None


def _proxy_cover(url: str) -> str:
    if not url:
        return ""
    return f"/api/ehentai/proxy-image?url={quote(url, safe='')}"


@router.get("/config")
def get_config_endpoint():
    cfg = get_ehentai_config()
    cfg["effective_download_dir"] = str(get_ehentai_download_dir())
    return cfg


@router.post("/config")
def update_config_endpoint(payload: EHConfigUpdate):
    try:
        updated = save_ehentai_config(payload.model_dump(exclude_none=True))
        updated["effective_download_dir"] = str(get_ehentai_download_dir())
        return {"status": "success", "config": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存 E-Hentai 配置失败: {str(e)}")


@router.post("/test-proxy")
async def test_proxy_endpoint():
    try:
        return await eh_client.test_connection()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"连接 E-Hentai 失败: {str(e)}")


@router.get("/tags/suggest")
async def suggest_tags_endpoint(q: str = Query(""), ns: str = Query("")):
    if not q.strip():
        return {"suggestions": []}
    try:
        suggestions = await eh_client.suggest_tags(q, namespace=ns)
        return {"suggestions": suggestions}
    except Exception as e:
        return {"suggestions": [], "error": str(e)}


@router.get("/search")
async def search_ehentai(
    q: str = Query(""),
    excluded_cats: str = Query(""),
    next_gid: Optional[str] = Query(None),
    prev_gid: Optional[str] = Query(None),
    min_rating: int = Query(0),
    tags_json: str = Query(""),
):
    excluded = [c.strip() for c in excluded_cats.split(",") if c.strip()] if excluded_cats else []
    parsed_tags: Optional[List[Dict[str, Any]]] = None
    if tags_json.strip():
        try:
            raw_tags = json.loads(tags_json)
            if not isinstance(raw_tags, list):
                raise ValueError("tags_json 必须是数组")
            parsed_tags = [t for t in raw_tags if isinstance(t, dict) and t.get("key")]
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"无效的标签参数: {str(e)}")

    try:
        res = await eh_client.search_galleries(
            keyword=q,
            excluded_categories=excluded,
            next_gid=next_gid,
            prev_gid=prev_gid,
            min_rating=min_rating,
            tags=parsed_tags,
        )
    except EHSiteError as e:
        raise HTTPException(status_code=502, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"搜索 E-Hentai 失败: {str(e)}")

    dl_map = eh_download_manager.get_downloaded_map()
    for item in res["galleries"]:
        item["proxied_cover_url"] = _proxy_cover(item.get("cover_url", ""))
        dl_info = dl_map.get(item["gid"])
        if dl_info:
            item["download_status"] = dl_info["status"]
            item["downloaded_pages"] = dl_info["downloaded_pages"]
            item["local_comic_id"] = dl_info["local_comic_id"]
        else:
            item["download_status"] = None
            item["downloaded_pages"] = 0
            item["local_comic_id"] = ""

    return res


@router.get("/gallery/{gid}/{token}")
async def get_gallery_detail(gid: int, token: str, p: int = Query(0)):
    try:
        detail = await eh_client.fetch_detail_page(gid, token, page=p)
    except EHSiteError as e:
        raise HTTPException(status_code=502, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"获取画廊详情失败: {str(e)}")

    detail["proxied_cover_url"] = _proxy_cover(detail.get("cover_url", ""))
    for thumb in detail.get("thumbnails") or []:
        thumb["proxied_thumb_url"] = _proxy_cover(thumb.get("thumb_url", ""))

    dl_info = eh_download_manager.get_downloaded_map().get(gid)
    if dl_info:
        detail["download_status"] = dl_info["status"]
        detail["downloaded_pages"] = dl_info["downloaded_pages"]
        detail["local_comic_id"] = dl_info["local_comic_id"]
    else:
        detail["download_status"] = None
        detail["downloaded_pages"] = 0
        detail["local_comic_id"] = ""

    return detail


@router.get("/proxy-image")
async def proxy_eh_image(url: str = Query(...)):
    try:
        img_bytes, media_type = await fetch_proxy_image(url)
        return Response(
            content=img_bytes,
            media_type=media_type,
            headers={
                "Cache-Control": "public, max-age=604800",
                "X-Content-Type-Options": "nosniff",
            },
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"代理图片失败: {str(e)}")


@router.post("/downloads")
async def create_download(payload: EHDownloadCreate):
    try:
        task = await eh_download_manager.enqueue(
            gid=payload.gid,
            token=payload.token,
            title=payload.title,
            cover_url=payload.cover_url or "",
            category=payload.category or "",
            download_format=payload.download_format,
        )
        return {"status": "success", "task": task}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建下载任务失败: {str(e)}")


@router.get("/downloads")
def list_downloads():
    tasks = eh_download_manager.list_tasks()
    for t in tasks:
        t["proxied_cover_url"] = _proxy_cover(t.get("cover_url", ""))
    return {"tasks": tasks}


@router.post("/downloads/{gid}/pause")
async def pause_download(gid: int):
    try:
        return {"status": "success", "task": await eh_download_manager.pause(gid)}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/downloads/{gid}/resume")
async def resume_download(gid: int):
    try:
        return {"status": "success", "task": await eh_download_manager.resume(gid)}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/downloads/{gid}/retry")
async def retry_download(gid: int):
    try:
        return {"status": "success", "task": await eh_download_manager.retry(gid)}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/downloads/{gid}")
async def delete_download(gid: int, delete_files: bool = Query(False)):
    removed = await eh_download_manager.cancel(gid, delete_files=delete_files)
    if not removed:
        raise HTTPException(status_code=404, detail="下载任务不存在")
    return {"status": "success"}
