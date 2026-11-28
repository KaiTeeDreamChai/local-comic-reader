import asyncio
import difflib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..config import CONFIG_DIR
from .parser import EH_NAMESPACE_ALIASES, format_tag_token, normalize_namespace

EH_TAG_DB_URLS: List[str] = [
    "https://fastly.jsdelivr.net/gh/EhTagTranslation/DatabaseReleases/db.text.json",
    "https://cdn.jsdelivr.net/gh/EhTagTranslation/DatabaseReleases/db.text.json",
    "https://raw.githubusercontent.com/EhTagTranslation/DatabaseReleases/master/db.text.json",
]

EH_TAG_DB_CACHE_FILE: Path = CONFIG_DIR / "cache" / "eh_tag_translation.json"

EH_NAMESPACE_ZH: Dict[str, str] = {
    "reclass": "重新分类",
    "language": "语言",
    "parody": "原作",
    "character": "角色",
    "group": "团队",
    "artist": "作者",
    "cosplayer": "Coser",
    "male": "男性",
    "female": "女性",
    "mixed": "混合",
    "other": "其他",
    "location": "地点",
    "temp": "临时",
    "uploader": "上传者",
}

# Adapted from JHenTai / EhSyringe TagTranslationService scoring weights
EH_NAMESPACE_WEIGHTS: Dict[str, float] = {
    "other": 10.0,
    "female": 9.0,
    "male": 8.5,
    "mixed": 8.0,
    "parody": 3.3,
    "character": 2.8,
    "artist": 2.5,
    "cosplayer": 2.4,
    "group": 2.2,
    "language": 2.0,
    "reclass": 1.0,
    "location": 1.0,
    "temp": 0.1,
    "rows": 0.0,
}

# Built-in seed tags so Chinese & English fuzzy search works immediately before downloading full DB
BUILTIN_SEED_TAGS: List[Tuple[str, str, str, str]] = [
    ("language", "chinese", "中文", "中文翻译或中文原版作品"),
    ("language", "translated", "已翻译", "非原作者母语的翻译版本"),
    ("language", "japanese", "日语", "日语原版作品"),
    ("language", "english", "英语", "英语版本作品"),
    ("language", "korean", "韩语", "韩语版本作品"),
    ("language", "textless", "无字", "无对话文字版本"),
    ("language", "speechless", "无字/无对白", "几乎不含对白文字的作品"),
    ("parody", "touhou project", "东方Project", "上海爱丽丝幻乐团东方系列同人作品"),
    ("parody", "arknights", "明日方舟", "鹰角网络手游 Arknights 同人作品"),
    ("parody", "genshin impact", "原神", "米哈游手游 Genshin Impact 同人作品"),
    ("parody", "blue archive", "碧蓝档案", "蔚蓝档案 / 档案"),
    ("parody", "honkai star rail", "崩坏：星穹铁道", "星穹铁道 / 崩铁"),
    ("parody", "honkai gakuen", "崩坏学园", "崩坏系列作品"),
    ("parody", "wuthering waves", "鸣潮", "库洛游戏鸣潮同人"),
    ("parody", "fate grand order", "Fate/Grand Order", "FGO / 命运-冠位指定"),
    ("parody", "azur lane", "碧蓝航线", "舰B / Azur Lane"),
    ("parody", "kantai collection", "舰队Collection", "舰C / 舰娘"),
    ("parody", "hololive", "Hololive", "虚拟主播团体 Hololive"),
    ("parody", "pokemon", "宝可梦", "精灵宝可梦 / 口袋妖怪"),
    ("parody", "neon genesis evangelion", "新世纪福音战士", "EVA"),
    ("parody", "idolmaster", "偶像大师", "IM@S 系列"),
    ("parody", "love live", "Love Live!", "学园偶像系列"),
    ("parody", "original", "原创", "原创非二创作品"),
    ("character", "reimu hakurei", "博丽灵梦", "东方Project 主角"),
    ("character", "marisa kirisame", "雾雨魔理沙", "东方Project 主角"),
    ("character", "remilia scarlet", "蕾米莉亚·斯卡蕾特", "东方红魔乡"),
    ("character", "flandre scarlet", "芙兰朵露·斯卡蕾特", "东方红魔乡"),
    ("character", "skadi", "斯卡蒂", "明日方舟干员"),
    ("character", "amiya", "阿米娅", "明日方舟主角"),
    ("character", "mudrock", "泥岩", "明日方舟干员"),
    ("character", "surtr", "史尔特尔", "明日方舟干员 / 42姐"),
    ("character", "raiden shogun", "雷电将军", "原神稻妻神明"),
    ("character", "hu tao", "胡桃", "原神璃月角色"),
    ("character", "nahida", "纳西妲", "原神草神"),
    ("character", "furina", "芙宁娜", "原神枫丹角色"),
    ("character", "firefly", "流萤", "崩坏星穹铁道"),
    ("character", "kafka", "卡芙卡", "崩坏星穹铁道"),
    ("character", "shiroko sunaookami", "砂狼白子", "碧蓝档案"),
    ("character", "hoshino takanashi", "小鸟游星野", "碧蓝档案"),
    ("other", "full color", "全彩", "全篇彩色绘制"),
    ("other", "uncensored", "无修正", "无马赛克/圣光修正"),
    ("other", "mosaic censorship", "马赛克修正", "带有马赛克遮挡"),
    ("other", "censored", "有修正", "经过遮挡修正"),
    ("other", "story arc", "剧情连载", "具有完整连续剧情的故事"),
    ("other", "anthology", "合集", "多位作者或短篇合集"),
    ("other", "tankoubon", "单行本", "商业出版单行本"),
    ("other", "webtoon", "条漫", "纵向滚动网络漫画 / 韩漫"),
    ("other", "non-h imageset", "非H图集", "无成人向内容的插画或写真图集"),
    ("other", "artbook", "画集", "插画设定集或美术画集"),
    ("other", "multi-work series", "多部曲系列", "系列连续作品"),
    ("female", "twintails", "双马尾", "两侧扎起的马尾发型"),
    ("female", "ponytail", "单马尾", "单束马尾发型"),
    ("female", "big breasts", "巨乳", "胸部丰满的女性角色"),
    ("female", "small breasts", "贫乳", "娇小胸部的女性角色"),
    ("female", "medium breasts", "中等胸部", "中等身材女性"),
    ("female", "pantyhose", "连裤袜", "丝袜 / 黑丝 / 连裤袜"),
    ("female", "stockings", "长筒袜", "过膝袜 / 吊带袜"),
    ("female", "thighhighs", "过膝袜", "大腿袜"),
    ("female", "kemonomimi", "兽耳", "猫耳、狐耳、兔耳等动物耳朵"),
    ("female", "catgirl", "猫娘", "猫耳猫尾女性角色"),
    ("female", "foxgirl", "狐娘", "狐耳女性角色"),
    ("female", "elf", "精灵", "尖耳精灵族角色"),
    ("female", "glasses", "眼镜", "佩戴眼镜的女性角色"),
    ("female", "schoolgirl uniform", "水手服/校服", "女子学生制服 / JK"),
    ("female", "maid", "女仆", "女仆装扮"),
    ("female", "swimsuit", "泳装", "比基尼、死库水等泳装"),
    ("female", "bikini", "比基尼", "两件式泳装"),
    ("female", "bunny girl", "兔女郎", "兔耳兔女郎服饰"),
    ("female", "kimono", "和服", "传统和服或浴衣"),
    ("female", "horns", "角", "头上有角的角色特征"),
    ("female", "tail", "尾巴", "带有尾巴特征"),
    ("female", "wings", "翅膀", "天使/恶魔等翅膀"),
    ("female", "very long hair", "超长发", "及腰或更长的头发"),
    ("female", "silver hair", "银发", "银色或白色头发"),
    ("female", "sole female", "单女主", "作品中仅包含一位主要女性角色"),
    ("female", "yuri", "百合", "女性之间的恋爱互动"),
    ("female", "netorare", "NTR / 寝取", "背叛/夺爱题材"),
    ("male", "sole male", "单男主", "作品中仅包含一位主要男性角色"),
    ("male", "yaoi", "耽美 / BL", "男性之间的恋爱互动"),
    ("mixed", "vanilla", "纯爱", "温馨甜蜜、无暴力或背叛的恋爱关系"),
    ("mixed", "incest", "乱伦", "亲属关系题材"),
    ("mixed", "twins", "双胞胎", "双胞胎角色"),
]

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_WHITESPACE_RE = re.compile(r"\s+")
_COMPACT_STRIP_RE = re.compile(r"[\s_\-]+")
_QUERY_SPLIT_RE = re.compile(r"[\s_]+")
_NS_COLON_RE = re.compile(r"^([^:\s：\"']+)[：:](.*)$")


def _strip_markup(text: str) -> str:
    if not text:
        return ""
    cleaned = _MD_LINK_RE.sub(r"\1", text)
    cleaned = _HTML_TAG_RE.sub(" ", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    if len(cleaned) > 160:
        cleaned = cleaned[:157].rstrip() + "..."
    return cleaned


def _subsequence_span(needle: str, haystack: str) -> Optional[int]:
    """Return compact match span if needle is an ordered subsequence of haystack, else None."""
    if not needle or not haystack or len(needle) > len(haystack):
        return None
    ni = 0
    first_pos = -1
    n_len = len(needle)
    for hi, ch in enumerate(haystack):
        if ch == needle[ni]:
            if first_pos == -1:
                first_pos = hi
            ni += 1
            if ni == n_len:
                return hi - first_pos + 1
    return None


class EHTagDatabase:
    """In-memory indexed E-Hentai tag translation & fuzzy search engine."""

    def __init__(self, cache_file: Optional[Path] = None):
        self.cache_file = cache_file or EH_TAG_DB_CACHE_FILE
        # Tuple layout: (ns, key, name, intro, key_l, name_l, intro_l)
        self._entries: List[Tuple[str, str, str, str, str, str, str]] = []
        self._lookup: Dict[Tuple[str, str], Tuple[str, str]] = {}
        self.has_full_db: bool = False
        self.updated_at: str = ""
        self.source_commit_time: str = ""
        self.updating: bool = False
        self.last_error: str = ""
        self._update_lock = asyncio.Lock()
        self._load_initial()

    def _set_entries(self, raw_rows: List[Tuple[str, str, str, str]], has_full_db: bool) -> None:
        entries: List[Tuple[str, str, str, str, str, str, str]] = []
        lookup: Dict[Tuple[str, str], Tuple[str, str]] = {}
        seen = set()
        for ns, key, name, intro in raw_rows:
            norm_ns = normalize_namespace(ns) or "temp"
            clean_key = (key or "").strip()
            if not clean_key:
                continue
            key_l = clean_key.lower()
            pair = (norm_ns, key_l)
            if pair in seen:
                continue
            seen.add(pair)
            clean_name = (name or "").strip()
            clean_intro = (intro or "").strip()
            entries.append((
                norm_ns,
                clean_key,
                clean_name,
                clean_intro,
                key_l,
                clean_name.lower(),
                clean_intro.lower(),
            ))
            if clean_name or clean_intro:
                lookup[pair] = (clean_name, clean_intro)

        self._entries = entries
        self._lookup = lookup
        self.has_full_db = has_full_db

    def _load_initial(self) -> None:
        if self.cache_file.exists():
            try:
                cached = json.loads(self.cache_file.read_text(encoding="utf-8"))
                raw_tags = cached.get("tags") or []
                if isinstance(raw_tags, list) and len(raw_tags) > 0:
                    parsed_rows: List[Tuple[str, str, str, str]] = []
                    for item in raw_tags:
                        if isinstance(item, (list, tuple)) and len(item) >= 3:
                            ns = str(item[0])
                            key = str(item[1])
                            name = str(item[2])
                            intro = str(item[3]) if len(item) > 3 else ""
                            parsed_rows.append((ns, key, name, intro))
                    if parsed_rows:
                        self._set_entries(parsed_rows, has_full_db=True)
                        self.updated_at = str(cached.get("updated_at") or "")
                        self.source_commit_time = str(cached.get("source_commit_time") or "")
                        return
            except Exception:
                pass

        self._set_entries(BUILTIN_SEED_TAGS, has_full_db=False)

    def load_from_eh_translation_json(self, raw_data: Dict[str, Any], save: bool = True) -> int:
        if not isinstance(raw_data, dict) or not isinstance(raw_data.get("data"), list):
            raise ValueError("无效的 EhTagTranslation 数据格式")

        rows: List[Tuple[str, str, str, str]] = []
        for ns_block in raw_data["data"]:
            if not isinstance(ns_block, dict):
                continue
            ns = normalize_namespace(str(ns_block.get("namespace") or ""))
            if not ns or ns == "rows":
                continue
            tag_map = ns_block.get("data")
            if not isinstance(tag_map, dict):
                continue
            for key, info in tag_map.items():
                if not isinstance(info, dict):
                    continue
                name = _strip_markup(str(info.get("name") or ""))
                intro = _strip_markup(str(info.get("intro") or ""))
                rows.append((ns, str(key), name, intro))

        if not rows:
            raise ValueError("词库中未解析到有效标签数据")

        self._set_entries(rows, has_full_db=True)
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        commit_when = ""
        try:
            commit_when = str(raw_data.get("head", {}).get("committer", {}).get("when") or "")
        except Exception:
            commit_when = ""
        self.updated_at = now_iso
        self.source_commit_time = commit_when
        self.last_error = ""

        if save:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "updated_at": now_iso,
                "source_commit_time": commit_when,
                "tag_count": len(self._entries),
                "tags": [[e[0], e[1], e[2], e[3]] for e in self._entries],
            }
            tmp_file = self.cache_file.with_suffix(".tmp")
            tmp_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_file, self.cache_file)

        return len(self._entries)

    async def update_from_remote(self, client_factory) -> Dict[str, Any]:
        async with self._update_lock:
            self.updating = True
            self.last_error = ""
            last_err: Optional[Exception] = None
            try:
                for url in EH_TAG_DB_URLS:
                    try:
                        async with client_factory(timeout_override=45.0) as client:
                            resp = await client.get(url)
                            resp.raise_for_status()
                            data = resp.json()
                        self.load_from_eh_translation_json(data, save=True)
                        return self.get_status()
                    except Exception as e:
                        last_err = e
                        continue
                self.last_error = f"下载中文标签词库失败: {last_err}"
                raise RuntimeError(self.last_error)
            finally:
                self.updating = False

    def get_status(self) -> Dict[str, Any]:
        return {
            "ready": True,
            "has_full_db": self.has_full_db,
            "updating": self.updating,
            "tag_count": len(self._entries),
            "updated_at": self.updated_at,
            "source_commit_time": self.source_commit_time,
            "error": self.last_error,
        }

    def parse_query_input(self, raw_query: str, default_namespace: str = "") -> Dict[str, Any]:
        q = (raw_query or "").strip()
        excluded = False
        operator = ""
        if q.startswith("-"):
            excluded = True
            operator = "-"
            q = q[1:].strip()
        elif q.startswith("~"):
            operator = "~"
            q = q[1:].strip()

        q = q.strip("\"'")
        parsed_ns = normalize_namespace(default_namespace)

        ns_match = _NS_COLON_RE.match(q)
        if ns_match:
            candidate_alias = ns_match.group(1).strip().lower()
            if candidate_alias in EH_NAMESPACE_ALIASES:
                parsed_ns = normalize_namespace(candidate_alias)
                q = ns_match.group(2).strip().strip("\"'")

        return {
            "term": q,
            "namespace": parsed_ns,
            "excluded": excluded,
            "operator": operator,
        }

    def search_fuzzy(self, query: str, namespace: str = "", limit: int = 20) -> List[Dict[str, Any]]:
        parsed = self.parse_query_input(query, default_namespace=namespace)
        term = parsed["term"]
        target_ns = parsed["namespace"]
        excluded = parsed["excluded"]

        if not term:
            return []

        if target_ns == "uploader":
            return [{
                "namespace": "uploader",
                "translated_namespace": EH_NAMESPACE_ZH.get("uploader", "uploader"),
                "key": term,
                "name": "",
                "intro": "",
                "excluded": excluded,
                "token": format_tag_token("uploader", term, excluded=excluded),
                "score": 100.0,
                "source": "local",
            }]

        q_l = term.lower()
        tokens = [tok for tok in _QUERY_SPLIT_RE.split(q_l) if tok]
        q_compact = _COMPACT_STRIP_RE.sub("", q_l)
        is_ascii = q_compact.isascii()

        pass1_hits: List[Tuple[float, Tuple[str, str, str, str, str, str, str]]] = []
        matched_keys = set()

        for entry in self._entries:
            ns, key, name, intro, key_l, name_l, intro_l = entry
            if target_ns and target_ns != "temp" and ns != target_ns:
                continue

            ns_w = EH_NAMESPACE_WEIGHTS.get(ns, 1.0)
            score = 0.0

            if key_l == q_l or (name_l and name_l == q_l):
                score += 60.0 + ns_w * 3.0

            key_idx = key_l.find(q_l)
            if key_idx >= 0:
                score += ns_w * ((len(q_l) + 1) / max(len(key_l), 1)) * (2.2 if key_idx == 0 else 1.0)

            name_idx = name_l.find(q_l) if name_l else -1
            if name_idx >= 0:
                score += ns_w * ((len(q_l) + 1) / max(len(name_l), 1)) * (2.5 if name_idx == 0 else 1.15)

            if intro_l:
                intro_idx = intro_l.find(q_l)
                if intro_idx >= 0:
                    score += ns_w * 0.45 * ((len(q_l) + 1) / max(min(len(intro_l), 60), 1)) * (1.4 if intro_idx == 0 else 1.0)

            if score == 0.0 and len(tokens) >= 2:
                combined = f"{key_l} {name_l} {intro_l}"
                if all(tok in combined for tok in tokens):
                    denom = max(len(key_l) + len(name_l), 1)
                    score += ns_w * 1.4 * sum(len(tok) for tok in tokens) / denom

            if score > 0.0:
                pass1_hits.append((score, entry))
                matched_keys.add((ns, key_l))

        pass1_hits.sort(key=lambda pair: (-pair[0], len(pair[1][4]), pair[1][4]))
        results: List[Tuple[float, Tuple[str, str, str, str, str, str, str]]] = pass1_hits[:limit]

        # Pass 2: Ordered subsequence & typo-tolerant fuzzy fallback
        if len(results) < limit and len(q_compact) >= 2:
            pass2_hits: List[Tuple[float, Tuple[str, str, str, str, str, str, str]]] = []
            q_len = len(q_l)
            max_len_diff = max(3, q_len // 2)
            for entry in self._entries:
                ns, key, name, intro, key_l, name_l, _ = entry
                if target_ns and target_ns != "temp" and ns != target_ns:
                    continue
                if (ns, key_l) in matched_keys:
                    continue

                ns_w = EH_NAMESPACE_WEIGHTS.get(ns, 1.0)
                f_score = 0.0

                key_compact = _COMPACT_STRIP_RE.sub("", key_l)
                span_k = _subsequence_span(q_compact, key_compact)
                if span_k is not None:
                    f_score = max(f_score, ns_w * 0.65 * (len(q_compact) / max(span_k, 1)))

                if name_l:
                    name_compact = _COMPACT_STRIP_RE.sub("", name_l)
                    span_n = _subsequence_span(q_compact, name_compact)
                    if span_n is not None:
                        f_score = max(f_score, ns_w * 0.75 * (len(q_compact) / max(span_n, 1)))

                if f_score == 0.0 and is_ascii and len(q_compact) >= 3 and key_l:
                    if abs(len(key_l) - q_len) <= max_len_diff:
                        prefix_ok = key_l[0] == q_l[0] if q_len < 4 else (key_l[:2] == q_l[:2] or key_l[0] == q_l[0])
                        if prefix_ok:
                            ratio = difflib.SequenceMatcher(None, q_l, key_l).ratio()
                            if ratio >= 0.72:
                                f_score = ns_w * ratio * 0.8

                if f_score > 0.0:
                    pass2_hits.append((f_score, entry))

            pass2_hits.sort(key=lambda pair: (-pair[0], len(pair[1][4]), pair[1][4]))
            results.extend(pass2_hits[: max(0, limit - len(results))])

        out: List[Dict[str, Any]] = []
        for score, entry in results[:limit]:
            ns, key, name, intro, _, _, _ = entry
            out.append({
                "namespace": ns,
                "translated_namespace": EH_NAMESPACE_ZH.get(ns, ns),
                "key": key,
                "name": name,
                "intro": intro,
                "excluded": excluded,
                "token": format_tag_token(ns, key, excluded=excluded),
                "score": round(score, 3),
                "source": "local",
            })
        return out

    def translate_tag(self, namespace: str, key: str) -> Dict[str, str]:
        norm_ns = normalize_namespace(namespace)
        clean_key = (key or "").strip().lower()
        if not clean_key:
            return {"name": "", "intro": "", "translated_namespace": EH_NAMESPACE_ZH.get(norm_ns, norm_ns)}

        hit = self._lookup.get((norm_ns, clean_key)) if norm_ns else None
        if not hit and not norm_ns:
            for (entry_ns, entry_key), val in self._lookup.items():
                if entry_key == clean_key:
                    hit = val
                    norm_ns = entry_ns
                    break
        name, intro = hit if hit else ("", "")
        return {
            "name": name,
            "intro": intro,
            "translated_namespace": EH_NAMESPACE_ZH.get(norm_ns, norm_ns),
        }

    def translate_tags_dict(self, tags: Dict[str, List[str]]) -> Dict[str, Dict[str, str]]:
        translations: Dict[str, Dict[str, str]] = {}
        if not isinstance(tags, dict):
            return translations
        for ns, keys in tags.items():
            norm_ns = normalize_namespace(ns)
            if not isinstance(keys, list):
                continue
            for key in keys:
                clean_key = str(key or "").strip()
                if not clean_key:
                    continue
                tr = self.translate_tag(norm_ns, clean_key)
                if tr["name"] or tr["intro"]:
                    translations[f"{norm_ns}:{clean_key.lower()}"] = {
                        "name": tr["name"],
                        "intro": tr["intro"],
                    }
        return translations

    def translate_tag_strings(self, tag_strings: List[str]) -> Dict[str, Dict[str, str]]:
        translations: Dict[str, Dict[str, str]] = {}
        for pair in tag_strings or []:
            if not isinstance(pair, str) or ":" not in pair:
                continue
            ns, key = pair.split(":", 1)
            norm_ns = normalize_namespace(ns)
            clean_key = key.strip()
            if not clean_key:
                continue
            tr = self.translate_tag(norm_ns, clean_key)
            if tr["name"] or tr["intro"]:
                translations[f"{norm_ns}:{clean_key.lower()}"] = {
                    "name": tr["name"],
                    "intro": tr["intro"],
                }
        return translations

    def suggest_related_tags_for_query(
        self,
        query: str,
        exclude_tags: Optional[List[Dict[str, Any]]] = None,
        limit: int = 8,
    ) -> List[Dict[str, Any]]:
        clean_q = (query or "").strip()
        if not clean_q:
            return []

        existing = set()
        for t in exclude_tags or []:
            if isinstance(t, dict) and t.get("key"):
                existing.add((normalize_namespace(str(t.get("namespace") or "")), str(t["key"]).strip().lower()))

        candidates = self.search_fuzzy(clean_q, limit=limit + 6)
        if not candidates and " " in clean_q:
            seen_cand = set()
            for part in _QUERY_SPLIT_RE.split(clean_q):
                if len(part.strip()) < 2:
                    continue
                for hit in self.search_fuzzy(part, limit=4):
                    pair = (hit["namespace"], hit["key"].lower())
                    if pair not in seen_cand:
                        seen_cand.add(pair)
                        candidates.append(hit)

        filtered: List[Dict[str, Any]] = []
        for item in candidates:
            pair = (item["namespace"], item["key"].lower())
            if pair in existing or item["namespace"] == "uploader":
                continue
            filtered.append(item)
            if len(filtered) >= limit:
                break
        return filtered


eh_tag_db = EHTagDatabase()
