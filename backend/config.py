import copy
import json
import os
from pathlib import Path
from typing import List, Dict, Any

CONFIG_DIR = Path(__file__).resolve().parent.parent / "data"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "bookshelves": [],
    "settings": {
        "theme": "dark",
        "default_reading_mode": "paged",  # "paged" or "scroll"
        "default_reading_direction": "ltr",  # "ltr" (left to right) or "rtl" (right to left)
        "thumbnail_quality": 80,
        "max_thumbnail_size": 400,
        "custom_domain": "",  # e.g. "mycomic.dynv6.net" or custom IPv6 address
        "remote_auth_enabled": True,
        "lan_bypass_auth": True,
        "trust_proxy_headers": False,
        "remote_password_hash": "",
        "remote_password_salt": "",
        "auth_secret_key": ""
    },
    "ehentai": {
        "proxy_url": "",
        "download_dir": "",
        "bookshelf_name": "E-Hentai",
        "download_format": "folder",  # "folder" | "zip"
        "concurrency": 2,
        "request_interval_ms": 400,
        "timeout_seconds": 30
    }
}


def load_config() -> Dict[str, Any]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        default_copy = copy.deepcopy(DEFAULT_CONFIG)
        save_config(default_copy)
        return default_copy
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                return copy.deepcopy(DEFAULT_CONFIG)
            if not isinstance(data.get("bookshelves"), list):
                data["bookshelves"] = []
            if not isinstance(data.get("settings"), dict):
                data["settings"] = {}
            for k, v in DEFAULT_CONFIG["settings"].items():
                data["settings"].setdefault(k, copy.deepcopy(v))
            if not isinstance(data.get("ehentai"), dict):
                data["ehentai"] = {}
            for k, v in DEFAULT_CONFIG["ehentai"].items():
                data["ehentai"].setdefault(k, copy.deepcopy(v))
            return data
    except Exception as e:
        print(f"Error loading config: {e}")
        return copy.deepcopy(DEFAULT_CONFIG)


def get_ehentai_config() -> Dict[str, Any]:
    cfg = load_config()
    return dict(cfg.get("ehentai", copy.deepcopy(DEFAULT_CONFIG["ehentai"])))


def save_ehentai_config(updates: Dict[str, Any]) -> Dict[str, Any]:
    cfg = load_config()
    eh_cfg = cfg.setdefault("ehentai", copy.deepcopy(DEFAULT_CONFIG["ehentai"]))

    if "proxy_url" in updates and updates["proxy_url"] is not None:
        eh_cfg["proxy_url"] = str(updates["proxy_url"]).strip()
    if "download_dir" in updates and updates["download_dir"] is not None:
        eh_cfg["download_dir"] = str(updates["download_dir"]).strip()
    if "bookshelf_name" in updates and updates["bookshelf_name"] is not None:
        name = str(updates["bookshelf_name"]).strip()
        eh_cfg["bookshelf_name"] = name or "E-Hentai"
    if "download_format" in updates and updates["download_format"] is not None:
        fmt = str(updates["download_format"]).strip().lower()
        if fmt not in ("folder", "zip"):
            raise ValueError("download_format 必须为 'folder' 或 'zip'")
        eh_cfg["download_format"] = fmt
    if "concurrency" in updates and updates["concurrency"] is not None:
        eh_cfg["concurrency"] = max(1, min(5, int(updates["concurrency"])))
    if "request_interval_ms" in updates and updates["request_interval_ms"] is not None:
        eh_cfg["request_interval_ms"] = max(100, min(5000, int(updates["request_interval_ms"])))
    if "timeout_seconds" in updates and updates["timeout_seconds"] is not None:
        eh_cfg["timeout_seconds"] = max(5, min(120, int(updates["timeout_seconds"])))

    save_config(cfg)
    return dict(eh_cfg)


def get_ehentai_download_dir() -> Path:
    eh_cfg = get_ehentai_config()
    custom_dir = eh_cfg.get("download_dir", "").strip()
    if custom_dir:
        return Path(custom_dir).expanduser().resolve()
    return (CONFIG_DIR / "downloads" / "ehentai").resolve()


def get_allowed_roots() -> List[Path]:
    cfg = load_config()
    return [
        Path(shelf["path"]).resolve()
        for shelf in cfg.get("bookshelves", [])
        if shelf.get("path")
    ]


def save_config(config: Dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def add_bookshelf(path_str: str, name: str = "") -> Dict[str, Any]:
    config = load_config()
    clean_path = str(Path(path_str.strip()).resolve())
    
    if not os.path.exists(clean_path):
        raise ValueError(f"路径不存在: {path_str}")
    if not os.path.isdir(clean_path):
        raise ValueError(f"指定路径不是有效文件夹: {path_str}")
        
    for shelf in config["bookshelves"]:
        if str(Path(shelf["path"]).resolve()) == clean_path:
            return shelf
            
    shelf_name = name.strip() if name.strip() else Path(clean_path).name or clean_path
    new_shelf = {
        "id": str(abs(hash(clean_path))),
        "name": shelf_name,
        "path": clean_path
    }
    config["bookshelves"].append(new_shelf)
    save_config(config)
    return new_shelf


def remove_bookshelf(shelf_id: str) -> bool:
    config = load_config()
    initial_len = len(config["bookshelves"])
    config["bookshelves"] = [s for s in config["bookshelves"] if s["id"] != shelf_id]
    if len(config["bookshelves"]) != initial_len:
        save_config(config)
        return True
    return False
