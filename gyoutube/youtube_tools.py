"""Combined YouTube Studio tools, adapted for authenticated remote hosting.

See docs/youtube-studio.md for source revisions and integration decisions.
"""

import asyncio
import base64
import binascii
import io
import json
from datetime import date

from googleapiclient.http import MediaIoBaseUpload
from mcp.types import ToolAnnotations

from auth.scopes import (
    YOUTUBE_READONLY_SCOPE,
    YOUTUBE_WRITE_SCOPE,
    YOUTUBE_ANALYTICS_SCOPE,
)
from auth.service_decorator import require_google_service
from core.server import server
from core.utils import UserInputError, handle_http_errors

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True)
METRICS = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained,subscribersLost"


def _limit(value: int, maximum: int) -> int:
    if not 1 <= value <= maximum:
        raise UserInputError(f"max_results must be between 1 and {maximum}.")
    return value


def _dates(start: str, end: str) -> None:
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError as exc:
        raise UserInputError("Dates must use YYYY-MM-DD.") from exc
    if first > last:
        raise UserInputError("start_date must not follow end_date.")


async def _execute(request) -> dict:
    return await asyncio.to_thread(request.execute)


async def _owned_video(service, video_id: str) -> dict:
    video = await _execute(service.videos().list(part="snippet,status", id=video_id))
    if not video.get("items"):
        raise UserInputError("Video not found or unavailable to the signed-in channel.")
    item = video["items"][0]
    channels = await _execute(service.channels().list(part="id", mine=True))
    if item["snippet"]["channelId"] not in {c["id"] for c in channels.get("items", [])}:
        raise UserInputError(
            "This write requires a video owned by the signed-in channel."
        )
    return item


def _confirmed(confirm: bool) -> None:
    if not confirm:
        raise UserInputError(
            "A write requires confirm=true after the user approves the exact change."
        )


@server.tool(annotations=READ)
@handle_http_errors("youtube_auth_status", is_read_only=True, service_type="youtube")
@require_google_service("youtube", YOUTUBE_READONLY_SCOPE)
async def youtube_auth_status(service, user_google_email: str) -> str:
    """Verify YouTube access and show the selected channel without exposing credentials."""
    result = await _execute(service.channels().list(part="id,snippet", mine=True))
    return json.dumps({"authenticated": True, "channels": result.get("items", [])})


@server.tool(annotations=READ)
@handle_http_errors(
    "youtube_channel_overview", is_read_only=True, service_type="youtube"
)
@require_google_service("youtube", YOUTUBE_READONLY_SCOPE)
async def youtube_channel_overview(service, user_google_email: str) -> str:
    """Read the signed-in channel's profile, branding, statistics and uploads playlist."""
    return json.dumps(
        await _execute(
            service.channels().list(
                part="snippet,statistics,brandingSettings,contentDetails", mine=True
            )
        )
    )


@server.tool(annotations=READ)
@handle_http_errors("youtube_list_videos", is_read_only=True, service_type="youtube")
@require_google_service("youtube", YOUTUBE_READONLY_SCOPE)
async def youtube_list_videos(
    service,
    user_google_email: str,
    max_results: int = 10,
    page_token: str | None = None,
) -> str:
    """List recent uploads and metadata, preserving playlist order and pagination."""
    _limit(max_results, 50)
    channels = await _execute(service.channels().list(part="contentDetails", mine=True))
    if not channels.get("items"):
        raise UserInputError("No YouTube channel is selected for this Google account.")
    playlist = channels["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    page = await _execute(
        service.playlistItems().list(
            part="contentDetails",
            playlistId=playlist,
            maxResults=max_results,
            pageToken=page_token,
        )
    )
    ids = [i["contentDetails"]["videoId"] for i in page.get("items", [])]
    items = []
    if ids:
        details = await _execute(
            service.videos().list(
                part="snippet,status,statistics,contentDetails", id=",".join(ids)
            )
        )
        by_id = {v["id"]: v for v in details.get("items", [])}
        items = [by_id[v] for v in ids if v in by_id]
    return json.dumps(
        {
            "items": items,
            "nextPageToken": page.get("nextPageToken"),
            "pageInfo": page.get("pageInfo", {}),
        }
    )


@server.tool(annotations=READ)
@handle_http_errors("youtube_get_video", is_read_only=True, service_type="youtube")
@require_google_service("youtube", YOUTUBE_READONLY_SCOPE)
async def youtube_get_video(service, user_google_email: str, video_id: str) -> str:
    """Read a video's metadata, statistics, privacy and content details."""
    return json.dumps(
        await _execute(
            service.videos().list(
                part="snippet,status,statistics,contentDetails", id=video_id
            )
        )
    )


@server.tool(annotations=WRITE)
@handle_http_errors("youtube_update_video", service_type="youtube")
@require_google_service("youtube", YOUTUBE_WRITE_SCOPE)
async def youtube_update_video(
    service,
    user_google_email: str,
    video_id: str,
    title: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
    category_id: str | None = None,
    default_language: str | None = None,
    privacy_status: str | None = None,
    confirm: bool = False,
) -> str:
    """Update approved metadata on an owned video. Requires confirm=true; other writable fields are preserved."""
    _confirmed(confirm)
    if privacy_status is not None and privacy_status not in {
        "private",
        "unlisted",
        "public",
    }:
        raise UserInputError("privacy_status must be private, unlisted or public.")
    updates = {
        "title": title,
        "description": description,
        "tags": tags,
        "categoryId": category_id,
        "defaultLanguage": default_language,
    }
    if all(v is None for v in updates.values()) and privacy_status is None:
        raise UserInputError("Specify at least one field to update.")
    old = await _owned_video(service, video_id)
    body, parts = {"id": video_id}, []
    if any(v is not None for v in updates.values()):
        writable = {
            "title",
            "description",
            "tags",
            "categoryId",
            "defaultLanguage",
            "defaultAudioLanguage",
        }
        snippet = {k: v for k, v in old["snippet"].items() if k in writable}
        snippet.update({k: v for k, v in updates.items() if v is not None})
        body["snippet"] = snippet
        parts.append("snippet")
    if privacy_status is not None:
        writable = {
            "privacyStatus",
            "license",
            "embeddable",
            "publicStatsViewable",
            "publishAt",
            "selfDeclaredMadeForKids",
            "containsSyntheticMedia",
        }
        status = {k: v for k, v in old["status"].items() if k in writable}
        status["privacyStatus"] = privacy_status
        if privacy_status != "private":
            status.pop("publishAt", None)
        body["status"] = status
        parts.append("status")
    return json.dumps(
        await _execute(service.videos().update(part=",".join(parts), body=body))
    )


@server.tool(annotations=WRITE)
@handle_http_errors("youtube_upload_thumbnail", service_type="youtube")
@require_google_service("youtube", YOUTUBE_WRITE_SCOPE)
async def youtube_upload_thumbnail(
    service,
    user_google_email: str,
    video_id: str,
    image_base64: str,
    mime_type: str = "image/jpeg",
    confirm: bool = False,
) -> str:
    """Upload approved JPEG/PNG thumbnail bytes (base64, at most 2 MB) to an owned video."""
    _confirmed(confirm)
    if mime_type not in {"image/jpeg", "image/png"}:
        raise UserInputError("Thumbnail must be JPEG or PNG.")
    if len(image_base64) > 2796204:
        raise UserInputError("Thumbnail exceeds 2 MB.")
    try:
        data = base64.b64decode(image_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise UserInputError("Invalid base64 image.") from exc
    if not data or len(data) > 2097152:
        raise UserInputError("Thumbnail must contain 1 byte to 2 MB.")
    signature = b"\x89PNG\r\n\x1a\n" if mime_type == "image/png" else b"\xff\xd8\xff"
    if not data.startswith(signature):
        raise UserInputError("Image bytes do not match the declared MIME type.")
    await _owned_video(service, video_id)
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mime_type, resumable=False)
    return json.dumps(
        await _execute(service.thumbnails().set(videoId=video_id, media_body=media))
    )


@server.tool(annotations=READ)
@handle_http_errors(
    "youtube_channel_analytics", is_read_only=True, service_type="youtubeAnalytics"
)
@require_google_service("youtubeAnalytics", YOUTUBE_ANALYTICS_SCOPE)
async def youtube_channel_analytics(
    service, user_google_email: str, start_date: str, end_date: str
) -> str:
    """Read aggregate channel analytics for an inclusive YYYY-MM-DD date range."""
    _dates(start_date, end_date)
    return json.dumps(
        await _execute(
            service.reports().query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics=METRICS,
            )
        )
    )


@server.tool(annotations=READ)
@handle_http_errors(
    "youtube_video_analytics", is_read_only=True, service_type="youtubeAnalytics"
)
@require_google_service("youtubeAnalytics", YOUTUBE_ANALYTICS_SCOPE)
async def youtube_video_analytics(
    service, user_google_email: str, video_id: str, start_date: str, end_date: str
) -> str:
    """Read daily analytics for a video belonging to the signed-in channel."""
    _dates(start_date, end_date)
    if not video_id or any(c in video_id for c in ";,="):
        raise UserInputError("Provide one video ID.")
    return json.dumps(
        await _execute(
            service.reports().query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics=METRICS,
                dimensions="day",
                filters=f"video=={video_id}",
                sort="day",
            )
        )
    )


@server.tool(annotations=WRITE)
@handle_http_errors("youtube_post_comment", service_type="youtube")
@require_google_service("youtube", YOUTUBE_WRITE_SCOPE)
async def youtube_post_comment(
    service, user_google_email: str, video_id: str, text: str, confirm: bool = False
) -> str:
    """Post an approved top-level comment on an owned video. Requires confirm=true."""
    _confirmed(confirm)
    if not text.strip():
        raise UserInputError("Comment text must not be empty.")
    await _owned_video(service, video_id)
    body = {
        "snippet": {
            "videoId": video_id,
            "topLevelComment": {"snippet": {"textOriginal": text}},
        }
    }
    return json.dumps(
        await _execute(service.commentThreads().insert(part="snippet", body=body))
    )


@server.tool(annotations=READ)
@handle_http_errors("youtube_list_comments", is_read_only=True, service_type="youtube")
@require_google_service("youtube", YOUTUBE_READONLY_SCOPE)
async def youtube_list_comments(
    service,
    user_google_email: str,
    video_id: str,
    max_results: int = 20,
    page_token: str | None = None,
) -> str:
    """Read top-level comment threads, with pagination."""
    _limit(max_results, 100)
    return json.dumps(
        await _execute(
            service.commentThreads().list(
                part="snippet,replies",
                videoId=video_id,
                maxResults=max_results,
                pageToken=page_token,
                textFormat="plainText",
            )
        )
    )
