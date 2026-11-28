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
    },
    "ssl": {
        "enabled": False,
        "certfile": "",
        "keyfile": "",
        "https_port": 7891,
        "http_enabled": True,
        "http_port": 7890,
        "http_lan_only": True,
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
            if not isinstance(data.get("ssl"), dict):
                data["ssl"] = {}
            for k, v in DEFAULT_CONFIG["ssl"].items():
                data["ssl"].setdefault(k, copy.deepcopy(v))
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


def _parse_env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def get_ssl_config() -> Dict[str, Any]:
    cfg = load_config()
    ssl_cfg = dict(cfg.get("ssl", copy.deepcopy(DEFAULT_CONFIG["ssl"])))
    ssl_cfg["enabled"] = _parse_env_bool("LCR_SSL_ENABLED", bool(ssl_cfg.get("enabled", False)))
    env_cert = os.environ.get("LCR_SSL_CERTFILE", "").strip()
    if env_cert:
        ssl_cfg["certfile"] = env_cert
    env_key = os.environ.get("LCR_SSL_KEYFILE", "").strip()
    if env_key:
        ssl_cfg["keyfile"] = env_key
    ssl_cfg["https_port"] = _parse_env_int("LCR_HTTPS_PORT", int(ssl_cfg.get("https_port", 7891)))
    ssl_cfg["http_enabled"] = _parse_env_bool("LCR_HTTP_ENABLED", bool(ssl_cfg.get("http_enabled", True)))
    ssl_cfg["http_port"] = _parse_env_int("LCR_HTTP_PORT", int(ssl_cfg.get("http_port", 7890)))
    ssl_cfg["http_lan_only"] = _parse_env_bool("LCR_HTTP_LAN_ONLY", bool(ssl_cfg.get("http_lan_only", True)))
    return ssl_cfg


def save_ssl_config(updates: Dict[str, Any]) -> Dict[str, Any]:
    cfg = load_config()
    ssl_cfg = cfg.setdefault("ssl", copy.deepcopy(DEFAULT_CONFIG["ssl"]))

    next_cfg = dict(ssl_cfg)
    if "enabled" in updates and updates["enabled"] is not None:
        next_cfg["enabled"] = bool(updates["enabled"])
    if "certfile" in updates and updates["certfile"] is not None:
        next_cfg["certfile"] = str(updates["certfile"]).strip()
    if "keyfile" in updates and updates["keyfile"] is not None:
        next_cfg["keyfile"] = str(updates["keyfile"]).strip()
    if "https_port" in updates and updates["https_port"] is not None:
        next_cfg["https_port"] = int(updates["https_port"])
    if "http_enabled" in updates and updates["http_enabled"] is not None:
        next_cfg["http_enabled"] = bool(updates["http_enabled"])
    if "http_port" in updates and updates["http_port"] is not None:
        next_cfg["http_port"] = int(updates["http_port"])
    if "http_lan_only" in updates and updates["http_lan_only"] is not None:
        next_cfg["http_lan_only"] = bool(updates["http_lan_only"])

    for port_key in ("https_port", "http_port"):
        val = next_cfg[port_key]
        if not (1 <= val <= 65535):
            raise ValueError(f"{port_key} 必须在 1 到 65535 之间")

    if next_cfg["enabled"]:
        cert_raw = next_cfg["certfile"]
        key_raw = next_cfg["keyfile"]
        if not cert_raw or not key_raw:
            raise ValueError("启用 HTTPS 时必须同时填写证书 (certfile) 和私钥 (keyfile) 路径")
        cert_path = Path(cert_raw).expanduser()
        key_path = Path(key_raw).expanduser()
        if not cert_path.is_file():
            raise ValueError(f"证书文件不存在或不可读: {cert_raw}")
        if not key_path.is_file():
            raise ValueError(f"私钥文件不存在或不可读: {key_raw}")
        if next_cfg["http_enabled"] and next_cfg["https_port"] == next_cfg["http_port"]:
            raise ValueError("双端口模式下 HTTPS 端口与局域网 HTTP 端口不能相同")

    cfg["ssl"] = next_cfg
    save_config(cfg)
    return dict(next_cfg)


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
