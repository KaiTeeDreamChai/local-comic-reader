import os
import sys
from pathlib import Path
from typing import Optional, Dict, Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import load_config, save_config, add_bookshelf, remove_bookshelf, get_ssl_config, save_ssl_config
from ..utils import get_local_ips, get_server_network_info

router = APIRouter(tags=["System & Config"])


class BookshelfCreate(BaseModel):
    path: str
    name: Optional[str] = ""


class SettingsUpdate(BaseModel):
    settings: Dict[str, Any]


class SSLConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    certfile: Optional[str] = None
    keyfile: Optional[str] = None
    https_port: Optional[int] = None
    http_enabled: Optional[bool] = None
    http_port: Optional[int] = None
    http_lan_only: Optional[bool] = None


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@router.get("/api/info")
def get_system_info():
    """Return platform info, LAN IPv4 addresses, Remote IPv6 addresses, custom domain URLs, and TLS/HTTP port info."""
    default_port = int(os.environ.get("PORT", 7891))
    https_active = _env_flag("LCR_HTTPS_ACTIVE", False)
    http_active = _env_flag("LCR_HTTP_ACTIVE", not https_active)
    https_port = int(os.environ.get("LCR_HTTPS_PORT", default_port))
    http_port = int(os.environ.get("LCR_HTTP_PORT", default_port))

    cfg = load_config()
    custom_domain = cfg.get("settings", {}).get("custom_domain", "").strip()

    net_info = get_server_network_info()
    ipv4_list = net_info.get("ipv4", [])
    ipv6_list = net_info.get("ipv6", [])

    lan_proto = "http" if http_active else "https"
    lan_port = http_port if http_active else https_port
    lan_urls = [f"{lan_proto}://{ip}:{lan_port}" for ip in ipv4_list]

    remote_proto = "https" if https_active else "http"
    remote_port = https_port if https_active else http_port
    ipv6_urls = [f"{remote_proto}://[{ip}]:{remote_port}" for ip in ipv6_list]

    custom_domain_urls = []
    if custom_domain:
        clean_domain = custom_domain
        protocol = "https" if https_active else "http"
        if clean_domain.startswith("https://"):
            protocol = "https"
            clean_domain = clean_domain[8:]
        elif clean_domain.startswith("http://"):
            protocol = "http"
            clean_domain = clean_domain[7:]

        clean_domain = clean_domain.rstrip("/")
        domain_default_port = https_port if (protocol == "https" and https_active) else remote_port

        if clean_domain.startswith("[") and "]" in clean_domain:
            if clean_domain.endswith("]"):
                custom_domain_urls.append(f"{protocol}://{clean_domain}:{domain_default_port}")
            else:
                custom_domain_urls.append(f"{protocol}://{clean_domain}")
        elif ":" in clean_domain:
            custom_domain_urls.append(f"{protocol}://{clean_domain}")
        else:
            import ipaddress
            try:
                ip_obj = ipaddress.ip_address(clean_domain)
                if ip_obj.version == 6:
                    custom_domain_urls.append(f"{protocol}://[{clean_domain}]:{domain_default_port}")
                else:
                    custom_domain_urls.append(f"{protocol}://{clean_domain}:{domain_default_port}")
            except Exception:
                custom_domain_urls.append(f"{protocol}://{clean_domain}:{domain_default_port}")

    return {
        "app": "Local Comic & Album Reader",
        "platform": sys.platform,
        "port": remote_port if https_active else http_port,
        "https_enabled": https_active,
        "https_port": https_port,
        "http_enabled": http_active,
        "http_port": http_port,
        "local_ips": ipv4_list,
        "lan_urls": lan_urls,
        "ipv6_ips": ipv6_list,
        "ipv6_urls": ipv6_urls,
        "custom_domain": custom_domain,
        "custom_domain_urls": custom_domain_urls
    }


@router.get("/api/ssl/config")
def get_ssl_configuration():
    """Retrieve HTTPS / SSL configuration and active runtime state."""
    ssl_cfg = get_ssl_config()
    ssl_cfg["https_active"] = _env_flag("LCR_HTTPS_ACTIVE", False)
    ssl_cfg["http_active"] = _env_flag("LCR_HTTP_ACTIVE", not ssl_cfg["https_active"])
    return ssl_cfg


@router.post("/api/ssl/config")
def update_ssl_configuration(payload: SSLConfigUpdate):
    """Validate and save HTTPS / SSL dual-port configuration (requires server restart to apply)."""
    try:
        updated = save_ssl_config(payload.model_dump(exclude_none=True))
        updated["https_active"] = _env_flag("LCR_HTTPS_ACTIVE", False)
        updated["http_active"] = _env_flag("LCR_HTTP_ACTIVE", not updated["https_active"])
        return {
            "status": "success",
            "ssl": updated,
            "restart_required": True,
            "message": "HTTPS / 双端口设置已保存，重启服务端后生效",
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存 HTTPS 配置失败: {str(e)}")


@router.get("/api/config")
def get_configuration():
    """Retrieve full bookshelf and settings configuration."""
    return load_config()


@router.post("/api/config/settings")
def update_settings(payload: SettingsUpdate):
    """Save updated global preferences."""
    cfg = load_config()
    cfg["settings"].update(payload.settings)
    save_config(cfg)
    return {"status": "success", "settings": cfg["settings"]}


@router.post("/api/config/bookshelves")
def create_bookshelf(shelf: BookshelfCreate):
    """Add a new local root folder to bookshelf configuration."""
    try:
        new_shelf = add_bookshelf(shelf.path, shelf.name or "")
        return {"status": "success", "bookshelf": new_shelf}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"添加书架失败: {str(e)}")


@router.delete("/api/config/bookshelves/{shelf_id}")
def delete_bookshelf(shelf_id: str):
    """Remove a bookshelf entry by ID."""
    success = remove_bookshelf(shelf_id)
    if not success:
        raise HTTPException(status_code=404, detail="书架未找到")
    return {"status": "success"}


@router.get("/api/filesystem/drives")
def list_drives_or_roots():
    """List available system roots/drives for easier browsing."""
    roots = []
    if sys.platform == "win32":
        import string
        from ctypes import windll
        bitmask = windll.kernel32.GetLogicalDrives()
        for letter in string.ascii_uppercase:
            if bitmask & 1:
                drive_path = f"{letter}:\\"
                roots.append({"name": f"本地磁盘 ({letter}:)", "path": drive_path})
            bitmask >>= 1
    else:
        # Mac / Linux
        home = str(Path.home())
        roots.append({"name": "主目录 (~)", "path": home})
        downloads = str(Path.home() / "Downloads")
        if os.path.exists(downloads):
            roots.append({"name": "下载 (Downloads)", "path": downloads})
        pictures = str(Path.home() / "Pictures")
        if os.path.exists(pictures):
            roots.append({"name": "图片 (Pictures)", "path": pictures})
        roots.append({"name": "根目录 (/)", "path": "/"})
        if sys.platform == "darwin" and os.path.exists("/Volumes"):
            roots.append({"name": "外置卷 (/Volumes)", "path": "/Volumes"})
    return roots


@router.post("/api/system/allow-firewall")
def configure_windows_firewall():
    """Trigger Windows Firewall configuration for port 7891."""
    if sys.platform != "win32":
        return {"status": "skipped", "message": "非 Windows 系统无需配置防火墙规则"}
    
    port = int(os.environ.get("PORT", 7891))
    import subprocess
    try:
        # Try direct netsh first
        add_cmd = [
            "netsh", "advfirewall", "firewall", "add", "rule",
            f"name=ComicReader-{port}", "dir=in", "action=allow",
            "protocol=TCP", f"localport={port}", "profile=any",
            "description=Allow Comic Reader IPv4 and IPv6 access"
        ]
        res = subprocess.run(add_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode == 0:
            return {"status": "success", "message": f"Windows 防火墙已成功放行端口 {port}！"}
        
        # If elevation needed, trigger PowerShell UAC prompt
        ps_cmd = f'Start-Process netsh -ArgumentList "advfirewall firewall add rule name=\\"ComicReader-{port}\\" dir=in action=allow protocol=TCP localport={port} profile=any" -Verb RunAs'
        subprocess.run(["powershell", "-Command", ps_cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return {"status": "success", "message": "已在 Windows 弹出提权授权窗口，请在电脑上点击【是】确认放行！"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"防火墙配置失败: {str(e)}")


