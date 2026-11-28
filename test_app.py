import io
import os
import sys
import shutil
import zipfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import fitz

# Setup test sample bookshelf
SAMPLE_DIR = Path(__file__).resolve().parent / "test_data"
if SAMPLE_DIR.exists():
    shutil.rmtree(SAMPLE_DIR)
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

# 1. Create a comic folder with natural order images
manga_folder = SAMPLE_DIR / "Sample Manga Issue 1"
manga_folder.mkdir(parents=True, exist_ok=True)
for page_num in [1, 2, 3, 10]:
    img = Image.new('RGB', (600, 800), color=(30, 40, 60))
    d = ImageDraw.Draw(img)
    d.text((200, 380), f"Page {page_num}", fill=(255, 255, 255))
    img.save(manga_folder / f"page_{page_num}.png")

# 2. Create a .cbz archive comic
cbz_file = SAMPLE_DIR / "Sample Archive Comic.cbz"
with zipfile.ZipFile(str(cbz_file), 'w') as zf:
    for page_num in [1, 2, 5]:
        img = Image.new('RGB', (600, 800), color=(60, 30, 40))
        d = ImageDraw.Draw(img)
        d.text((200, 380), f"CBZ Page {page_num}", fill=(255, 255, 255))
        img_path = SAMPLE_DIR / f"temp_{page_num}.jpg"
        img.save(img_path)
        zf.write(str(img_path), arcname=f"page_{page_num}.jpg")
        img_path.unlink()

# 3. Create a .pdf comic
pdf_file = SAMPLE_DIR / "Sample PDF Comic.pdf"
doc = fitz.open()
for page_num in [1, 2, 3]:
    page = doc.new_page(width=595, height=842)
    page.draw_rect(fitz.Rect(0, 0, 595, 842), color=(0.1, 0.2, 0.3), fill=(0.1, 0.2, 0.3))
    page.insert_text((200, 400), f"PDF Page {page_num}", fontsize=32, color=(1, 1, 1))
doc.save(str(pdf_file))
doc.close()

# 4. Create a dummy video file
video_file = SAMPLE_DIR / "Sample Clip.mp4"
video_file.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00isommp42\x00\x00\x00\x08free")

# 5. Create a sample TXT novel with chapters
txt_novel = SAMPLE_DIR / "Sample Novel.txt"
txt_content = """
第1章 异界的初遇
这是一个宁静的午后，微风吹拂着山谷，少年踏上了未知的旅程。
在这个神奇的大陆上，到处都是充满未知的冒险。

第2章 命运的齿轮
第二天清晨，太阳从东方升起，一切都变得不同了。
伙伴们聚集在一起，准备迎接全新的挑战。

第3章 终极之战
终于来到了最终的目的地，决战即将开启。
"""
txt_novel.write_text(txt_content.strip(), encoding="utf-8")

# 6. Create a sample EPUB novel
epub_file = SAMPLE_DIR / "Sample Ebook.epub"
with zipfile.ZipFile(str(epub_file), 'w') as zf:
    zf.writestr("mimetype", "application/epub+zip")
    zf.writestr("META-INF/container.xml", """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>""")
    zf.writestr("OEBPS/content.opf", """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="BookId">
  <manifest>
    <item id="chapter1" href="ch1.xhtml" media-type="application/xhtml+xml"/>
    <item id="chapter2" href="ch2.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine>
    <itemref idref="chapter1"/>
    <itemref idref="chapter2"/>
  </spine>
</package>""")
    zf.writestr("OEBPS/ch1.xhtml", """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Chapter 1: The Beginning</title></head>
<body>
  <h1>Chapter 1: The Beginning</h1>
  <p>It was the best of times, it was the worst of times.</p>
</body>
</html>""")
    zf.writestr("OEBPS/ch2.xhtml", """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Chapter 2: The Journey</title></head>
<body>
  <h2>Chapter 2: The Journey</h2>
  <p>The journey continues across the vast continent.</p>
</body>
</html>""")

print("Sample test data successfully generated in:", SAMPLE_DIR)

# Run FastAPI tests using TestClient
from fastapi.testclient import TestClient
from backend.app import app
from backend.utils import encode_path

client = TestClient(app)

# Test /api/info
res_info = client.get("/api/info")
assert res_info.status_code == 200, f"Failed info: {res_info.text}"
print("✓ /api/info passed:", res_info.json()["lan_urls"])

# Test adding bookshelf
res_shelf = client.post("/api/config/bookshelves", json={"path": str(SAMPLE_DIR), "name": "测试书架"})
assert res_shelf.status_code == 200, f"Failed add bookshelf: {res_shelf.text}"
shelf_id = res_shelf.json()["bookshelf"]["id"]
print("✓ /api/config/bookshelves add passed")

# Test browse root
res_browse_root = client.get("/api/library/browse")
assert res_browse_root.status_code == 200
assert len(res_browse_root.json()["bookshelves"]) > 0
print("✓ /api/library/browse (root) passed")

# Test browse specific shelf
shelf_encoded = res_browse_root.json()["bookshelves"][-1]["encoded_path"]
res_browse_sub = client.get(f"/api/library/browse?encoded_path={shelf_encoded}")
assert res_browse_sub.status_code == 200
data_sub = res_browse_sub.json()
print("✓ /api/library/browse (sub) found items (comics/videos):", len(data_sub["comics"]), "folders:", len(data_sub["folders"]))
assert len(data_sub["comics"]) >= 3  # Folder comic + CBZ + PDF + Video

# Test bookshelf boundary security (attempting to browse parent directory of bookshelf root)
parent_encoded = encode_path(str(SAMPLE_DIR.parent))
res_outside = client.get(f"/api/library/browse?encoded_path={parent_encoded}")
assert res_outside.status_code == 403, f"Expected 403 for unauthorized path but got: {res_outside.status_code}"
print("✓ Bookshelf boundary security verified (forbidden from browsing outside configured bookshelf)")

# Test comic & video details
for comic in data_sub["comics"]:
    c_id = comic["id"]
    res_details = client.get(f"/api/comic/details?comic_id={c_id}")
    assert res_details.status_code == 200
    info = res_details.json()
    print(f"✓ Details for '{info['title']}' ({info['type']}): {info['total_pages']} pages/files")
    
    # Test natural sorting for folder comic (page_1, page_2, page_3, page_10)
    if info['type'] == 'folder':
        page_names = [p['page_name'] for p in info['pages']]
        assert page_names == ['page_1.png', 'page_2.png', 'page_3.png', 'page_10.png'], f"Sorting failed: {page_names}"
        print("✓ Natural sorting verified correctly:", page_names)

    if info['type'] == 'video':
        # Test video streaming endpoint
        res_vid = client.get(f"/api/video/stream?comic_id={c_id}", headers={"Range": "bytes=0-10"})
        assert res_vid.status_code in [200, 206]
        print("✓ Video stream range request verified for video")
        continue

    if info['type'] == 'book':
        assert "chapters" in info and len(info["chapters"]) > 0
        assert info["total_chapters"] == len(info["chapters"])
        assert len(info["chapters"][0]["paragraphs"]) > 0
        print(f"✓ Novel content verified for '{info['title']}': {info['total_chapters']} chapters, {info['total_words']} words")
        
        # Test get book cover thumbnail
        res_thumb = client.get(f"/api/comic/thumbnail?comic_id={c_id}&page_index=0")
        assert res_thumb.status_code == 200
        assert len(res_thumb.content) > 100
        print(f"✓ Novel book cover generated for '{info['title']}' ({len(res_thumb.content)} bytes)")
        continue

    # Test get page image (normal and optimized)
    res_page = client.get(f"/api/comic/page?comic_id={c_id}&page_index=0")
    assert res_page.status_code == 200
    assert len(res_page.content) > 100

    res_opt_page = client.get(f"/api/comic/page?comic_id={c_id}&page_index=0&optimize=true")
    assert res_opt_page.status_code == 200
    assert res_opt_page.headers["content-type"] == "image/webp"
    assert len(res_opt_page.content) > 100
    print(f"✓ Optimized WebP page verified for '{info['title']}' ({len(res_opt_page.content)} bytes)")
    
    # Test get thumbnail image
    res_thumb = client.get(f"/api/comic/thumbnail?comic_id={c_id}&page_index=0")
    assert res_thumb.status_code == 200
    assert len(res_thumb.content) > 100

    # Test download comic as zip
    res_dl = client.get(f"/api/comic/download?comic_id={c_id}")
    assert res_dl.status_code == 200, f"Download failed for {info['title']}: {res_dl.text}"
    assert "attachment" in res_dl.headers.get("content-disposition", "")
    assert zipfile.is_zipfile(io.BytesIO(res_dl.content)), f"Downloaded payload is not a valid zip for {info['title']}"
    print(f"✓ ZIP download verified for '{info['title']}' ({len(res_dl.content)} bytes)")

# 7. Test dynamic latest cover selection for directory and bookshelf
import time
latest_test_dir = SAMPLE_DIR / "Dynamic Cover Series"
latest_test_dir.mkdir(parents=True, exist_ok=True)

# Create chapter 1 (old)
ch1_file = latest_test_dir / "Chapter 01.cbz"
with zipfile.ZipFile(str(ch1_file), 'w') as zf:
    img = Image.new('RGB', (100, 100), color=(10, 10, 10))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    zf.writestr("page_1.jpg", buf.getvalue())
old_time = time.time() - 1000
os.utime(str(ch1_file), (old_time, old_time))

# Create chapter 2 (newer)
ch2_file = latest_test_dir / "Chapter 02.cbz"
with zipfile.ZipFile(str(ch2_file), 'w') as zf:
    img = Image.new('RGB', (100, 100), color=(20, 20, 20))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    zf.writestr("page_1.jpg", buf.getvalue())
new_time = time.time() - 500
os.utime(str(ch2_file), (new_time, new_time))

# Browse directory containing Dynamic Cover Series
res_browse = client.get(f"/api/library/browse?encoded_path={shelf_encoded}")
assert res_browse.status_code == 200
folders = res_browse.json()["folders"]
dynamic_folder = next((f for f in folders if f["name"] == "Dynamic Cover Series"), None)
assert dynamic_folder is not None
# Should point to Chapter 02 (the latest one)
assert encode_path(str(ch2_file.resolve())) in dynamic_folder["cover_url"]
print("✓ Folder cover correctly selects latest comic (Chapter 02)")

# Now simulate user downloading a new Chapter 03 with the newest timestamp
ch3_file = latest_test_dir / "Chapter 03.cbz"
with zipfile.ZipFile(str(ch3_file), 'w') as zf:
    img = Image.new('RGB', (100, 100), color=(30, 30, 30))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    zf.writestr("page_1.jpg", buf.getvalue())
latest_time = time.time() + 10
os.utime(str(ch3_file), (latest_time, latest_time))

# Browse directory again - cover must update dynamically to Chapter 03!
res_browse_updated = client.get(f"/api/library/browse?encoded_path={shelf_encoded}")
assert res_browse_updated.status_code == 200
folders_updated = res_browse_updated.json()["folders"]
dynamic_folder_updated = next((f for f in folders_updated if f["name"] == "Dynamic Cover Series"), None)
assert dynamic_folder_updated is not None
assert encode_path(str(ch3_file.resolve())) in dynamic_folder_updated["cover_url"]
print("✓ Folder cover dynamically updated to newly downloaded comic (Chapter 03)")

# 8. Regression tests for security fixes & LRU cache
import tempfile
from backend.config import CONFIG_FILE, load_config, save_config
from backend.auth import set_new_password
from backend.app import fallback
import backend.reader as reader_module

# 8.1 Bookshelf path whitelist enforcement on comic & video endpoints (Fix 2)
with tempfile.TemporaryDirectory() as outside_dir_str:
    outside_dir = Path(outside_dir_str)
    outside_txt = outside_dir / "secret.txt"
    outside_txt.write_text("TOP SECRET", encoding="utf-8")
    outside_mp4 = outside_dir / "secret.mp4"
    outside_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    outside_encoded_txt = encode_path(str(outside_txt))
    outside_encoded_mp4 = encode_path(str(outside_mp4))
    outside_encoded_dir = encode_path(str(outside_dir))

    for endpoint in [
        f"/api/comic/details?comic_id={outside_encoded_txt}",
        f"/api/comic/page?comic_id={outside_encoded_txt}&page_index=0",
        f"/api/comic/thumbnail?comic_id={outside_encoded_txt}&page_index=0",
        f"/api/comic/download?comic_id={outside_encoded_txt}",
        f"/api/comic/download?comic_id={outside_encoded_dir}",
        f"/api/video/stream?comic_id={outside_encoded_mp4}",
    ]:
        res_block = client.get(endpoint)
        assert res_block.status_code == 403, f"Expected 403 for {endpoint}, got {res_block.status_code}: {res_block.text}"
print("✓ Bookshelf path whitelist enforced on all comic/video endpoints (403 outside shelf)")

# 8.2 Static SPA fallback path traversal boundary (Fix 3)
res_fallback_direct = fallback("../requirements.txt")
assert Path(res_fallback_direct.path).name == "index.html", f"Traversal leaked file: {res_fallback_direct.path}"
res_traversal_http = client.get("/%2e%2e/requirements.txt")
assert res_traversal_http.status_code == 200
assert "fastapi>=" not in res_traversal_http.text
print("✓ Static SPA fallback blocks path traversal outside frontend/")

# 8.3 Proxy header spoofing & /api/auth/config protection (Fix 1)
orig_config_snapshot = CONFIG_FILE.read_text(encoding="utf-8") if CONFIG_FILE.exists() else None
try:
    set_new_password("TestSecret123!")
    cfg_tmp = load_config()
    cfg_tmp["settings"]["remote_auth_enabled"] = True
    cfg_tmp["settings"]["lan_bypass_auth"] = True
    cfg_tmp["settings"]["trust_proxy_headers"] = False
    save_config(cfg_tmp)

    remote_client = TestClient(app, client=("2408:8207::1234", 50000))
    spoof_headers = {"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1"}

    res_spoof = remote_client.get("/api/library/browse", headers=spoof_headers)
    assert res_spoof.status_code == 401, f"Expected 401 on spoofed XFF, got {res_spoof.status_code}"

    res_auth_cfg = remote_client.post(
        "/api/auth/config",
        json={"remote_auth_enabled": False},
        headers=spoof_headers,
    )
    assert res_auth_cfg.status_code == 401, f"Expected 401 on unauthenticated /api/auth/config, got {res_auth_cfg.status_code}"

    # When trust_proxy_headers=True, only local/LAN proxy peers may forward client IP
    cfg_tmp = load_config()
    cfg_tmp["settings"]["trust_proxy_headers"] = True
    save_config(cfg_tmp)

    local_proxy_client = TestClient(app, client=("127.0.0.1", 50000))
    res_forwarded_remote = local_proxy_client.get("/api/library/browse", headers={"X-Forwarded-For": "2408:8207::5678"})
    assert res_forwarded_remote.status_code == 401, f"Expected 401 when trusted proxy forwards remote IP, got {res_forwarded_remote.status_code}"

    res_untrusted_spoof = remote_client.get("/api/library/browse", headers=spoof_headers)
    assert res_untrusted_spoof.status_code == 401, f"Expected 401 when untrusted remote peer spoofs XFF, got {res_untrusted_spoof.status_code}"
    print("✓ Remote auth blocks X-Forwarded-For spoofing and protects /api/auth/config")
finally:
    if orig_config_snapshot is not None:
        CONFIG_FILE.write_text(orig_config_snapshot, encoding="utf-8")

# 8.4 Thread-safe OrderedDict LRU cache eviction (Fix 6)
orig_max_items = reader_module._MAX_MEM_CACHE_ITEMS
try:
    with reader_module._MEM_THUMB_CACHE_LOCK:
        reader_module._MEM_THUMB_CACHE.clear()
    reader_module._MAX_MEM_CACHE_ITEMS = 3

    reader_module._mem_thumb_cache_put("k1", (b"v1", "image/webp"))
    reader_module._mem_thumb_cache_put("k2", (b"v2", "image/webp"))
    reader_module._mem_thumb_cache_put("k3", (b"v3", "image/webp"))
    assert reader_module._mem_thumb_cache_get("k1") == (b"v1", "image/webp")
    reader_module._mem_thumb_cache_put("k4", (b"v4", "image/webp"))

    assert reader_module._mem_thumb_cache_get("k2") is None, "Least recently used key k2 should be evicted"
    assert reader_module._mem_thumb_cache_get("k1") is not None
    assert reader_module._mem_thumb_cache_get("k3") is not None
    assert reader_module._mem_thumb_cache_get("k4") is not None
    print("✓ OrderedDict LRU thumbnail cache eviction verified")
finally:
    reader_module._MAX_MEM_CACHE_ITEMS = orig_max_items
    with reader_module._MEM_THUMB_CACHE_LOCK:
        reader_module._MEM_THUMB_CACHE.clear()

# 9. E-Hentai parser, SSRF proxy protection, config & mocked download -> bookshelf integration
import asyncio
from backend.ehentai.parser import (
    EHQuotaExceededError,
    match_image_error,
    parse_detail_page,
    parse_gallery_list,
    parse_image_page,
)
from backend.ehentai.downloader import EHDownloadManager

compact_html = """
<div class="searchtext"><p>Found 1,234 results.</p></div>
<a id="uprev" href="https://e-hentai.org/?prev=100">Prev</a>
<a id="unext" href="https://e-hentai.org/?next=200">Next</a>
<table class="itg gltc">
  <tr><th>Category</th><th>Name</th></tr>
  <tr>
    <td class="gl1c glcat"><div class="cn">Manga</div></td>
    <td class="gl2c">
      <div class="glthumb"><div><img data-src="https://ehgt.org/t/ab/cd/test_l.jpg" style="height:296px;width:250px"></div></div>
      <div><div id="posted_123456">2026-10-01 12:00</div><div class="ir" style="background-position:-16px -21px"></div></div>
    </td>
    <td class="gl3c glname">
      <a href="https://e-hentai.org/g/123456/abcdef1234/">
        <div class="glink">[Test Artist] Sample EH Manga</div>
        <div class="gltc"><div class="gt" title="language:chinese">chinese</div><div class="gt" title="female:twintails">twintails</div></div>
      </a>
    </td>
    <td class="gl4c glhide"><div><a href="#">uploader1</a></div><div>2 pages</div></td>
  </tr>
</table>
"""
parsed_list = parse_gallery_list(compact_html)
assert len(parsed_list["galleries"]) == 1
g0 = parsed_list["galleries"][0]
assert g0["gid"] == 123456 and g0["token"] == "abcdef1234"
assert g0["category"] == "Manga" and g0["page_count"] == 2
assert g0["rating"] == 3.5, f"Expected 3.5 rating, got {g0['rating']}"
assert g0["language"] == "chinese"
assert parsed_list["prev_gid"] == "100" and parsed_list["next_gid"] == "200"

detail_html = """
<h1 id="gn">[Test Artist] Sample EH Manga</h1>
<h1 id="gj">[テスト] サンプル</h1>
<div id="gd1"><div style="width:250px;height:350px;background:url(https://ehgt.org/t/ab/cd/cover.jpg)"></div></div>
<div id="gdc"><div class="cs">Manga</div></div>
<div id="gdn"><a href="#">uploader1</a></div>
<div id="rating_label">Average: 4.56</div>
<div id="gdd"><table>
  <tr><td class="gdt1">Posted:</td><td class="gdt2">2026-10-01 12:00</td></tr>
  <tr><td class="gdt1">Language:</td><td class="gdt2">Chinese &nbsp;</td></tr>
  <tr><td class="gdt1">File Size:</td><td class="gdt2">12.3 MB</td></tr>
  <tr><td class="gdt1">Length:</td><td class="gdt2">2 pages</td></tr>
</table></div>
<div id="taglist"><table><tr><td><div id="td_female:twintails"></div></td></tr></table></div>
<div class="gtb"><p class="gpc">Showing 1 - 2 of 2 images</p></div>
<table class="ptt"><tr><td>&lt;</td><td><a href="#">1</a></td><td>&gt;</td></tr></table>
<div id="gdt" class="gdt2024">
  <a href="https://e-hentai.org/s/111111/123456-1"><div style="background:url('https://ehgt.org/m/1.jpg') 0px 0px"></div></a>
  <a href="https://e-hentai.org/s/222222/123456-2"><div style="background:url('https://ehgt.org/m/2.jpg') -100px 0px"></div></a>
</div>
"""
parsed_detail = parse_detail_page(detail_html, gallery_url="https://e-hentai.org/g/123456/abcdef1234/")
assert parsed_detail["page_count"] == 2 and parsed_detail["thumbnails_page_count"] == 1
assert len(parsed_detail["thumbnails"]) == 2
assert parsed_detail["tags"]["female"] == ["twintails"]

img_html = '<img id="img" src="https://test.hath.network/h/1/001.jpg"><a id="loadfail" onclick="return nl(\'ABC-123\')"></a>'
parsed_img = parse_image_page(img_html)
assert parsed_img["image_url"] == "https://test.hath.network/h/1/001.jpg"
assert parsed_img["reload_key"] == "ABC-123"

try:
    parse_image_page('<img id="img" src="https://ehgt.org/g/509.gif">')
    raise AssertionError("Expected EHQuotaExceededError for 509.gif")
except EHQuotaExceededError:
    pass

assert match_image_error("Invalid token")[0] == "reparse"
assert match_image_error("You have reached the image limit, and do not have sufficient GP to buy a download quota.")[0] == "pause_all"
print("✓ E-Hentai parser & exception matcher verified")

# 9.2 SSRF protection on proxy-image
for bad_url in ["http://127.0.0.1:7891/api/config", "https://example.com/evil.jpg", "http://169.254.169.254/latest"]:
    res_ssrf = client.get("/api/ehentai/proxy-image", params={"url": bad_url})
    assert res_ssrf.status_code == 403, f"Expected 403 for SSRF URL {bad_url}, got {res_ssrf.status_code}"
print("✓ E-Hentai proxy-image SSRF whitelist verified")

# 9.3 E-Hentai config & mocked end-to-end download (folder & zip) -> bookshelf
orig_cfg_eh = CONFIG_FILE.read_text(encoding="utf-8") if CONFIG_FILE.exists() else None
try:
    res_eh_cfg = client.post(
        "/api/ehentai/config",
        json={"proxy_url": "http://127.0.0.1:7890", "download_format": "zip", "concurrency": 2},
    )
    assert res_eh_cfg.status_code == 200
    assert res_eh_cfg.json()["config"]["download_format"] == "zip"
    assert client.post("/api/ehentai/config", json={"download_format": "invalid"}).status_code == 400

    class MockEHClient:
        async def fetch_detail_page(self, gid, token, page=0):
            return {
                "gid": gid,
                "token": token,
                "title": "Mock / Gallery: Test?",
                "cover_url": "https://ehgt.org/t/cover.jpg",
                "category": "Manga",
                "uploader": "tester",
                "rating": 4.8,
                "page_count": 2,
                "image_count": 2,
                "thumbnails_page_count": 1,
                "image_no_from": 0,
                "tags": {"female": ["twintails"]},
                "thumbnails": [
                    {"href": f"https://e-hentai.org/s/aaa/{gid}-1", "thumb_url": ""},
                    {"href": f"https://e-hentai.org/s/bbb/{gid}-2", "thumb_url": ""},
                ],
            }

        async def fetch_image_page(self, href, reload_key=None):
            idx = "1" if href.endswith("-1") else "2"
            return {"image_url": f"https://mock.hath.network/{idx}.png", "reload_key": "R1"}

        async def stream_download_image(self, url, dest_part_path, cancel_event=None, progress_cb=None):
            img = Image.new("RGB", (200, 300), color=(40, 80, 120))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            data = buf.getvalue()
            dest_part_path.parent.mkdir(parents=True, exist_ok=True)
            dest_part_path.write_bytes(data)
            if progress_cb:
                progress_cb(len(data))
            return "image/png", None

    with tempfile.TemporaryDirectory() as eh_dl_tmp:
        dl_root = Path(eh_dl_tmp)
        state_file = dl_root / "eh_state.json"
        mgr = EHDownloadManager(state_file=state_file)
        mock_client = MockEHClient()

        async def _run_both_modes():
            await mgr.enqueue(
                gid=900001,
                token="tok1",
                title="Mock / Gallery: Test?",
                download_format="folder",
                client_override=mock_client,
                download_dir_override=dl_root,
            )
            await mgr._running_jobs[900001]

            await mgr.enqueue(
                gid=900002,
                token="tok2",
                title="Mock Zip Gallery",
                download_format="zip",
                client_override=mock_client,
                download_dir_override=dl_root,
            )
            await mgr._running_jobs[900002]

        asyncio.run(_run_both_modes())
        tasks = {t["gid"]: t for t in mgr.list_tasks()}
        assert tasks[900001]["status"] == "completed"
        assert Path(tasks[900001]["local_path"]).is_dir()
        assert tasks[900002]["status"] == "completed"
        assert Path(tasks[900002]["local_path"]).is_file() and tasks[900002]["local_path"].endswith(".zip")

        # Verify auto-registered bookshelf & readable via comic endpoints
        for gid_check in (900001, 900002):
            cid = tasks[gid_check]["local_comic_id"]
            r_det = client.get(f"/api/comic/details?comic_id={cid}")
            assert r_det.status_code == 200, f"Details failed for {gid_check}: {r_det.text}"
            assert r_det.json()["total_pages"] == 2
        r_zip_dl = client.get(f"/api/comic/download?comic_id={tasks[900002]['local_comic_id']}")
        assert r_zip_dl.status_code == 200 and zipfile.is_zipfile(io.BytesIO(r_zip_dl.content))
    print("✓ E-Hentai download (folder & zip) + auto-bookshelf + comic reader verified")
finally:
    if orig_cfg_eh is not None:
        CONFIG_FILE.write_text(orig_cfg_eh, encoding="utf-8")

# 9.4 E-Hentai tag / artist / group / uploader formatting, tagsuggest & combined search
from backend.ehentai.parser import (
    build_search_params,
    format_tag_token,
    normalize_namespace,
    parse_tag_suggestions,
)

assert normalize_namespace("a") == "artist"
assert normalize_namespace("团队") == "group"
assert normalize_namespace("上传者") == "uploader"
assert format_tag_token("female", "big breasts") == 'female:"big breasts$"'
assert format_tag_token("a", "reimu", excluded=True) == '-artist:"reimu$"'
assert format_tag_token("uploader", "user one") == 'uploader:"user one"'

combined_params = build_search_params(
    keyword="uncensored",
    tags=[
        {"namespace": "parody", "key": "touhou project", "excluded": False},
        {"namespace": "artist", "key": "test artist", "excluded": False},
        {"namespace": "female", "key": "gore", "excluded": True},
    ],
)
assert combined_params["f_search"] == 'parody:"touhou project$" artist:"test artist$" -female:"gore$" uncensored', combined_params

parsed_sugs = parse_tag_suggestions({
    "tags": {
        "1": {"ns": "female", "tn": "big breasts"},
        "2": {"ns": "parody", "tn": "touhou project"},
    }
})
assert len(parsed_sugs) == 2 and parsed_sugs[0]["token"] == 'female:"big breasts$"'

res_bad_tags = client.get("/api/ehentai/search", params={"tags_json": "{not-json"})
assert res_bad_tags.status_code == 400
print("✓ E-Hentai tag/artist/group formatting, tagsuggest & combined search verified")

# 9.5 E-Hentai fuzzy search engine & Chinese tag translation database
from backend.ehentai.tag_db import EHTagDatabase

with tempfile.TemporaryDirectory() as tag_tmp:
    tmp_db_file = Path(tag_tmp) / "eh_tag_test.json"
    tag_db = EHTagDatabase(cache_file=tmp_db_file)
    assert tag_db.has_full_db is False
    # Seed Chinese query works out of the box
    seed_hits = tag_db.search_fuzzy("明日方舟")
    assert len(seed_hits) >= 1 and seed_hits[0]["key"] == "arknights"

    # Load mock EhTagTranslation db.text.json format
    mock_eh_translation = {
        "head": {"committer": {"when": "2026-11-28T00:00:00Z"}},
        "data": [
            {
                "namespace": "female",
                "data": {
                    "twintails": {"name": "双马尾", "intro": "两侧扎起的辫子，傲娇标配"},
                    "big breasts": {"name": "巨乳", "intro": "欧派很大"},
                },
            },
            {
                "namespace": "parody",
                "data": {
                    "arknights": {"name": "明日方舟", "intro": "鹰角手游塔防"},
                    "touhou project": {"name": "东方Project", "intro": "东方同人"},
                },
            },
            {
                "namespace": "artist",
                "data": {
                    "rebecca": {"name": "丽贝卡", "intro": "画风细腻的插画师"},
                },
            },
        ],
    }
    loaded_count = tag_db.load_from_eh_translation_json(mock_eh_translation, save=True)
    assert loaded_count == 5 and tmp_db_file.exists()

    # Reload from disk cache
    tag_db_reloaded = EHTagDatabase(cache_file=tmp_db_file)
    assert tag_db_reloaded.has_full_db is True and len(tag_db_reloaded._entries) == 5

    # Chinese substring + alias intro + operator exclude + inline Chinese namespace
    zh_hits = tag_db_reloaded.search_fuzzy("双马尾")
    assert zh_hits[0]["namespace"] == "female" and zh_hits[0]["key"] == "twintails"
    alias_hits = tag_db_reloaded.search_fuzzy("傲娇标配")
    assert len(alias_hits) == 1 and alias_hits[0]["key"] == "twintails"

    excl_hits = tag_db_reloaded.search_fuzzy("-双马尾")
    assert excl_hits[0]["excluded"] is True and excl_hits[0]["token"] == '-female:"twintails$"'

    ns_hits = tag_db_reloaded.search_fuzzy("作者:reb")
    assert len(ns_hits) == 1 and ns_hits[0]["namespace"] == "artist" and ns_hits[0]["key"] == "rebecca"

    # Subsequence & typo fuzzy match
    subseq_hits = tag_db_reloaded.search_fuzzy("twntls")
    assert any(h["key"] == "twintails" for h in subseq_hits)
    typo_hits = tag_db_reloaded.search_fuzzy("arknight")
    assert any(h["key"] == "arknights" for h in typo_hits)

    # Translation map & related suggestions
    tr_dict = tag_db_reloaded.translate_tags_dict({"female": ["twintails"], "parody": ["arknights"]})
    assert tr_dict["female:twintails"]["name"] == "双马尾"
    related = tag_db_reloaded.suggest_related_tags_for_query("明日方舟")
    assert len(related) == 1 and related[0]["key"] == "arknights"

res_tag_status = client.get("/api/ehentai/tags/status")
assert res_tag_status.status_code == 200 and res_tag_status.json()["tag_count"] > 0
res_zh_suggest = client.get("/api/ehentai/tags/suggest", params={"q": "双马尾"})
assert res_zh_suggest.status_code == 200
zh_sugs = res_zh_suggest.json()["suggestions"]
assert len(zh_sugs) >= 1 and zh_sugs[0]["key"] == "twintails"
print("✓ E-Hentai fuzzy search engine & Chinese tag DB verified")

# 10. Native HTTPS & Dual-Port SSL config, server plan, /api/info, and Secure cookies
import json
from backend.config import get_ssl_config, save_ssl_config
from backend.auth import set_new_password
from run import resolve_runtime_server_plan

orig_cfg_ssl = CONFIG_FILE.read_text(encoding="utf-8") if CONFIG_FILE.exists() else None
try:
    with tempfile.TemporaryDirectory() as ssl_tmp:
        cert_file = Path(ssl_tmp) / "fullchain.pem"
        key_file = Path(ssl_tmp) / "privkey.pem"
        cert_file.write_text("DUMMY CERT", encoding="utf-8")
        key_file.write_text("DUMMY KEY", encoding="utf-8")

        # 10.1 Validation rejects missing cert or colliding ports
        assert client.post("/api/ssl/config", json={"enabled": True, "certfile": "/nonexistent/cert.pem", "keyfile": str(key_file)}).status_code == 400
        assert client.post(
            "/api/ssl/config",
            json={
                "enabled": True,
                "certfile": str(cert_file),
                "keyfile": str(key_file),
                "https_port": 7891,
                "http_enabled": True,
                "http_port": 7891,
            },
        ).status_code == 400

        # 10.2 Valid dual-port SSL save & get
        res_ssl_ok = client.post(
            "/api/ssl/config",
            json={
                "enabled": True,
                "certfile": str(cert_file),
                "keyfile": str(key_file),
                "https_port": 7891,
                "http_enabled": True,
                "http_port": 7892,
                "http_lan_only": True,
            },
        )
        assert res_ssl_ok.status_code == 200
        assert res_ssl_ok.json()["restart_required"] is True
        res_ssl_get = client.get("/api/ssl/config")
        assert res_ssl_get.status_code == 200 and res_ssl_get.json()["enabled"] is True

        # 10.3 resolve_runtime_server_plan behavior
        plan_dual = resolve_runtime_server_plan(get_ssl_config())
        assert plan_dual["ssl_active"] is True and plan_dual["https_port"] == 7891
        assert plan_dual["http_active"] is True and plan_dual["http_port"] == 7892 and plan_dual["http_lan_only"] is True

        plan_fallback = resolve_runtime_server_plan({"enabled": True, "certfile": "/no/such/file.pem", "keyfile": str(key_file)})
        assert plan_fallback["ssl_active"] is False and plan_fallback["http_active"] is True and plan_fallback["warning"]

        # 10.4 /api/info formats HTTPS remote URLs and HTTP LAN URLs when dual-port is active
        old_env = {k: os.environ.get(k) for k in ("LCR_HTTPS_ACTIVE", "LCR_HTTPS_PORT", "LCR_HTTP_ACTIVE", "LCR_HTTP_PORT")}
        try:
            os.environ["LCR_HTTPS_ACTIVE"] = "1"
            os.environ["LCR_HTTPS_PORT"] = "7891"
            os.environ["LCR_HTTP_ACTIVE"] = "1"
            os.environ["LCR_HTTP_PORT"] = "7892"
            cfg_obj = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            cfg_obj["settings"]["custom_domain"] = "demo.example.net"
            CONFIG_FILE.write_text(json.dumps(cfg_obj, ensure_ascii=False, indent=2), encoding="utf-8")

            info_res = client.get("/api/info").json()
            assert info_res["https_enabled"] is True and info_res["https_port"] == 7891 and info_res["http_port"] == 7892
            assert "https://demo.example.net:7891" in info_res["custom_domain_urls"], info_res
            assert all(u.startswith("http://") and u.endswith(":7892") for u in info_res["lan_urls"]), info_res
            assert all(u.startswith("https://") and u.endswith(":7891") for u in info_res["ipv6_urls"]), info_res
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        # 10.5 HTTPS login cookie sets Secure and HttpOnly
        set_new_password("ssl-test-pass")
        https_client = TestClient(app, base_url="https://testserver")
        r_https_login = https_client.post("/api/auth/login", json={"password": "ssl-test-pass", "remember": True})
        assert r_https_login.status_code == 200
        set_cookie_hdr = r_https_login.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie_hdr and "secure" in set_cookie_hdr, set_cookie_hdr
        print("✓ Native HTTPS & dual-port SSL config, /api/info, and Secure cookie verified")
finally:
    if orig_cfg_ssl is not None:
        CONFIG_FILE.write_text(orig_cfg_ssl, encoding="utf-8")

print("\n🎉 ALL TESTS PASSED SUCCESSFULLY!")
