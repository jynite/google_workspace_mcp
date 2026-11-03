import base64
import inspect
import json
from unittest.mock import MagicMock

import pytest

from auth import scopes
from auth.permissions import get_scopes_for_permission
from core.server import server
from core.tool_registry import get_tool_components
from core.tool_tier_loader import ToolTierLoader
from core.utils import UserInputError
from gyoutube import youtube_tools as yt  # noqa: F401


def original(name):
    component = get_tool_components(server)[name]
    return inspect.unwrap(getattr(component, "fn", component))


@pytest.fixture
def service():
    mock = MagicMock()
    mock.videos().list().execute.return_value = {
        "items": [
            {
                "id": "v",
                "snippet": {
                    "channelId": "mine",
                    "title": "old",
                    "categoryId": "20",
                    "description": "keep",
                    "tags": ["keep"],
                    "localized": {"title": "read only"},
                },
                "status": {
                    "privacyStatus": "private",
                    "license": "youtube",
                    "uploadStatus": "processed",
                },
            }
        ]
    }
    mock.channels().list().execute.return_value = {
        "items": [
            {
                "id": "mine",
                "contentDetails": {"relatedPlaylists": {"uploads": "uploads"}},
            }
        ]
    }
    mock.videos().update().execute.return_value = {"id": "v"}
    mock.thumbnails().set().execute.return_value = {"items": []}
    mock.commentThreads().insert().execute.return_value = {"id": "comment"}
    mock.reset_mock()
    return mock


def test_all_tools_registered_and_tiered():
    names = {n for n in get_tool_components(server) if n.startswith("youtube_")}
    assert len(names) == 10
    assert names == set(ToolTierLoader().get_tools_up_to_tier("complete", ["youtube"]))


def test_scopes_isolated_and_read_only():
    scopes.set_read_only(False)
    full = set(scopes.get_scopes_for_tools(["youtube"]))
    assert full == set(
        scopes.BASE_SCOPES
        + [
            scopes.YOUTUBE_READONLY_SCOPE,
            scopes.YOUTUBE_WRITE_SCOPE,
            scopes.YOUTUBE_ANALYTICS_SCOPE,
        ]
    )
    try:
        scopes.set_read_only(True)
        assert scopes.YOUTUBE_WRITE_SCOPE not in scopes.get_scopes_for_tools(
            ["youtube"]
        )
    finally:
        scopes.set_read_only(False)
    assert scopes.YOUTUBE_WRITE_SCOPE in get_scopes_for_permission("youtube", "full")


@pytest.mark.asyncio
async def test_metadata_preserved_and_read_only_fields_removed(service):
    await original("youtube_update_video")(
        service, "a@example.com", "v", title="new", confirm=True
    )
    kwargs = service.videos().update.call_args.kwargs
    assert kwargs["part"] == "snippet"
    assert kwargs["body"]["snippet"] == {
        "title": "new",
        "categoryId": "20",
        "description": "keep",
        "tags": ["keep"],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name,extra",
    [
        ("youtube_update_video", {"title": "new"}),
        ("youtube_upload_thumbnail", {"image_base64": "a"}),
        ("youtube_post_comment", {"text": "hello"}),
    ],
)
async def test_writes_require_confirmation_before_api_calls(service, name, extra):
    with pytest.raises(UserInputError, match="confirm=true"):
        await original(name)(service, "a@example.com", "v", **extra)
    assert not service.mock_calls


@pytest.mark.asyncio
async def test_foreign_channel_write_rejected(service):
    service.channels().list().execute.return_value = {"items": [{"id": "other"}]}
    with pytest.raises(UserInputError, match="owned"):
        await original("youtube_update_video")(
            service, "a@example.com", "v", title="new", confirm=True
        )
    service.videos().update.assert_not_called()


@pytest.mark.asyncio
async def test_privacy_only_does_not_rewrite_snippet(service):
    await original("youtube_update_video")(
        service, "a@example.com", "v", privacy_status="unlisted", confirm=True
    )
    kwargs = service.videos().update.call_args.kwargs
    assert kwargs["part"] == "status"
    assert kwargs["body"]["status"] == {
        "privacyStatus": "unlisted",
        "license": "youtube",
    }


@pytest.mark.asyncio
async def test_analytics_dates_and_video_filter(service):
    fn = original("youtube_video_analytics")
    with pytest.raises(UserInputError):
        await fn(service, "a@example.com", "v", "2026-11-03", "2026-11-01")
    with pytest.raises(UserInputError):
        await fn(service, "a@example.com", "v;country==US", "2026-11-01", "2026-11-03")
    service.reports().query().execute.return_value = {"rows": []}
    await fn(service, "a@example.com", "v", "2026-11-01", "2026-11-03")
    assert service.reports().query.call_args.kwargs["filters"] == "video==v"


@pytest.mark.asyncio
async def test_remote_thumbnail_bytes(service):
    data = b"\x89PNG\r\n\x1a\nexample"
    await original("youtube_upload_thumbnail")(
        service,
        "a@example.com",
        "v",
        base64.b64encode(data).decode(),
        mime_type="image/png",
        confirm=True,
    )
    media = service.thumbnails().set.call_args.kwargs["media_body"]
    assert media.getbytes(0, media.size()) == data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data",
    ["bad!", base64.b64encode(b"wrong signature").decode(), "a" * 2796205],
    ids=["invalid-base64", "wrong-signature", "oversized"],
)
async def test_bad_thumbnail_rejected_before_api(service, data):
    with pytest.raises(UserInputError):
        await original("youtube_upload_thumbnail")(
            service, "a@example.com", "v", data, confirm=True
        )
    assert not service.mock_calls


@pytest.mark.asyncio
async def test_upload_order_and_pagination(service):
    service.playlistItems().list().execute.return_value = {
        "items": [
            {"contentDetails": {"videoId": "b"}},
            {"contentDetails": {"videoId": "a"}},
        ],
        "nextPageToken": "next",
    }
    service.videos().list().execute.return_value = {"items": [{"id": "a"}, {"id": "b"}]}
    result = json.loads(
        await original("youtube_list_videos")(
            service, "a@example.com", page_token="page"
        )
    )
    assert [i["id"] for i in result["items"]] == ["b", "a"]
    assert result["nextPageToken"] == "next"
    assert service.playlistItems().list.call_args.kwargs["pageToken"] == "page"
