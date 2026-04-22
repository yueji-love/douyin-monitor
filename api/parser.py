import re
from dataclasses import dataclass
from typing import Optional


_URL_RE = re.compile(r"https?://[^\s`<>\"]+", re.IGNORECASE)


def extract_first_url(text: str) -> Optional[str]:
    if not text:
        return None

    match = _URL_RE.search(text)
    if not match:
        loose = re.search(r"(?i)\b(v\.douyin\.com/[^\s`<>\"]+)", text)
        if not loose:
            return None
        url = "https://" + loose.group(1)
    else:
        url = match.group(0)

    url = url.strip()
    url = url.strip("\"'`<>（）()[]{}，,。.;；！？!?“”")
    return url or None


def room_key_from_live_url(url: str) -> Optional[str]:
    if not url:
        return None

    m = re.search(r"https?://live\.douyin\.com/([^/?#]+)", url)
    if not m:
        return None
    return m.group(1)


@dataclass(frozen=True)
class ParseResult:
    source_url: str
    room_key: str
    normalized_live_url: str
    anchor_name: Optional[str] = None
    avatar_url: Optional[str] = None


class ParseError(RuntimeError):
    pass


def _extract_avatar_url(stream_data: dict) -> Optional[str]:
    if not isinstance(stream_data, dict):
        return None
    owner = stream_data.get("owner")
    if isinstance(owner, dict):
        avatar_thumb = owner.get("avatar_thumb")
        if isinstance(avatar_thumb, dict):
            url_list = avatar_thumb.get("url_list")
            if isinstance(url_list, list) and url_list:
                return str(url_list[0])
            avatar_uri = avatar_thumb.get("uri")
            if avatar_uri:
                return str(avatar_uri)
    avatar_thumb = stream_data.get("avatar_thumb")
    if isinstance(avatar_thumb, dict):
        url_list = avatar_thumb.get("url_list")
        if isinstance(url_list, list) and url_list:
            return str(url_list[0])
    return None


class DouyinRoomKeyResolver:
    async def resolve_room_key(self, url: str) -> str:
        from src.room import get_sec_user_id, get_unique_id, get_live_room_id, UnsupportedUrlError

        try:
            room_id, sec_uid = await get_sec_user_id(url)
            web_rid = await get_live_room_id(room_id, sec_uid)
            if not web_rid:
                raise ParseError("无法从分享链接解析到直播间标识")
            return web_rid
        except UnsupportedUrlError:
            unique_id = await get_unique_id(url)
            if not unique_id:
                raise ParseError("无法从主页链接解析到抖音号")
            return unique_id


async def parse_input_to_room_key(text_or_url: str, resolver: Optional[DouyinRoomKeyResolver] = None) -> ParseResult:
    resolver = resolver or DouyinRoomKeyResolver()
    url = extract_first_url(text_or_url) or text_or_url.strip()
    if not url:
        raise ParseError("请输入抖音分享链接/主页链接/直播间链接")

    direct = room_key_from_live_url(url)
    if direct:
        return ParseResult(source_url=url, room_key=direct, normalized_live_url=f"https://live.douyin.com/{direct}")

    room_key = await resolver.resolve_room_key(url)
    return ParseResult(source_url=url, room_key=room_key, normalized_live_url=f"https://live.douyin.com/{room_key}")


async def resolve_room_profile(room_key: str) -> dict:
    from src.spider import get_douyin_stream_data

    result = {"anchorName": None, "avatarUrl": None}
    try:
        data = await get_douyin_stream_data(f"https://live.douyin.com/{room_key}")
    except Exception:
        return result
    if not isinstance(data, dict):
        return result
    anchor_name = data.get("anchor_name")
    if isinstance(anchor_name, str) and anchor_name.strip():
        result["anchorName"] = anchor_name.strip()
    avatar_url = _extract_avatar_url(data)
    if avatar_url:
        result["avatarUrl"] = avatar_url
    return result
