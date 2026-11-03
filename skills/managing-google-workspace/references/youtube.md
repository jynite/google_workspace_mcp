# YouTube Studio tools

Use OAuth to select the intended YouTube or Brand channel. Writes need exact owner approval and `confirm=true`. Thumbnail data is base64 bytes, never a workstation path.


### `youtube_auth_status`

Verify YouTube access and show the selected channel without exposing credentials.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |

### `youtube_channel_overview`

Read the signed-in channel's profile, branding, statistics and uploads playlist.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |

### `youtube_list_videos`

List recent uploads and metadata, preserving playlist order and pagination.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |
| `max_results` | See the tool schema for type and default. |
| `page_token` | See the tool schema for type and default. |

### `youtube_get_video`

Read a video's metadata, statistics, privacy and content details.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |
| `video_id` | See the tool schema for type and default. |

### `youtube_update_video`

Update approved metadata on an owned video. Requires confirm=true; other writable fields are preserved.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |
| `video_id` | See the tool schema for type and default. |
| `title` | See the tool schema for type and default. |
| `description` | See the tool schema for type and default. |
| `tags` | See the tool schema for type and default. |
| `category_id` | See the tool schema for type and default. |
| `default_language` | See the tool schema for type and default. |
| `privacy_status` | See the tool schema for type and default. |
| `confirm` | See the tool schema for type and default. |

### `youtube_upload_thumbnail`

Upload approved JPEG/PNG thumbnail bytes (base64, at most 2 MB) to an owned video.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |
| `video_id` | See the tool schema for type and default. |
| `image_base64` | See the tool schema for type and default. |
| `mime_type` | See the tool schema for type and default. |
| `confirm` | See the tool schema for type and default. |

### `youtube_channel_analytics`

Read aggregate channel analytics for an inclusive YYYY-MM-DD date range.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |
| `start_date` | See the tool schema for type and default. |
| `end_date` | See the tool schema for type and default. |

### `youtube_video_analytics`

Read daily analytics for a video belonging to the signed-in channel.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |
| `video_id` | See the tool schema for type and default. |
| `start_date` | See the tool schema for type and default. |
| `end_date` | See the tool schema for type and default. |

### `youtube_post_comment`

Post an approved top-level comment on an owned video. Requires confirm=true.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |
| `video_id` | See the tool schema for type and default. |
| `text` | See the tool schema for type and default. |
| `confirm` | See the tool schema for type and default. |

### `youtube_list_comments`

Read top-level comment threads, with pagination.

| Parameter | Meaning |
| --- | --- |
| `user_google_email` | Authenticated Google identity (managed by OAuth 2.1). |
| `video_id` | See the tool schema for type and default. |
| `max_results` | See the tool schema for type and default. |
| `page_token` | See the tool schema for type and default. |
