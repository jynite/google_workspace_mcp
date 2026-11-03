# YouTube Studio MCP on Railway

The `feat/youtube-studio` branch provides a separate YouTube-only Railway service
using the Workspace OAuth 2.1 and Streamable HTTP runtime, updated to Workspace
upstream v2.3.0 (`395d881d`). The existing Workspace production service stays on
its existing branch and deployment.

## Source consolidation, checked 2026-11-03

| Repository | Pinned revision | Contribution |
| --- | --- | --- |
| [i1s-abhishek/youtube-studio-mcp](https://github.com/i1s-abhishek/youtube-studio-mcp) | `96b53536b4c5ec6188d5571ef73e4e6f4824eac6` | Original metadata, thumbnails, comments, analytics and tool names |
| [jlleixab-source/youtube-studio-mcp](https://github.com/jlleixab-source/youtube-studio-mcp) | `240cb2f41c2426d341bfa33f8e3cacc7f9e25abf` | NDJSON stdio framing and Windows/uv client guidance |
| [developerJai/youtube-studio-mcp](https://github.com/developerJai/youtube-studio-mcp) | `8d97abb1633d76eec7f5889aaa6eb1df1f8ef6ea` | SDK-based server, robust OAuth errors, token refresh and private token files |

This is a behavioral consolidation into `gyoutube/youtube_tools.py`, not three
server processes. FastMCP supplies current MCP framing and the Google SDK/shared
OAuth proxy replaces the forks' local token-file handling. No local browser
callback listener or subprocess stdio bridge is exposed on Railway. The legacy
`youtube_start_auth` tool is replaced by the MCP client's standard OAuth flow.
The ten other tools retain their names. Thumbnail upload takes base64 JPEG/PNG
bytes instead of a local workstation path. API errors use the tested Workspace
error handler, including reauthentication and disabled API guidance.

## Deployment and credential boundaries

- Endpoint: `https://youtube-mcp.sympathy.club/mcp`.
- Source: `jynite/google_workspace_mcp`, branch `feat/youtube-studio`.
- Set `TOOLS=youtube`, `WORKSPACE_MCP_TOOLS=youtube`, both tier settings to
  `complete`, `MCP_ENABLE_OAUTH21=true`, and `WORKSPACE_MCP_STATELESS_MODE=true`.
- Google client ID/secret reference the existing Railway Workspace variables.
  The service uses its own JWT signing key and `/data/oauth-proxy` disk store.
- Run a single replica with a persistent volume mounted at `/data`.
- The Google callback is `https://youtube-mcp.sympathy.club/oauth2callback`.
  Add it to the existing Web client without removing Workspace's callback.
- Enable YouTube Data API v3 and YouTube Analytics API in that same Cloud project.
- Scopes: `youtube.readonly`, `youtube.force-ssl`, `yt-analytics.readonly`, plus
  the runtime's identity scopes. The redundant broad `youtube` scope is omitted.
- Consent and selected YouTube/Brand channel are separate from sharing the
  OAuth app credentials. Existing Workspace grants do not grant YouTube access.
- Connect with Streamable HTTP and OAuth. Do not paste the Google client secret
  into MCP clients. Existing Workspace tokens are neither copied nor modified.

## Writes and verification

Metadata edits, thumbnail changes and comments require `confirm=true` after the
owner approves the specific action. They verify ownership first. Metadata merges
preserve unrelated writable fields and omit API output-only fields. No write is
used as a deployment smoke test. Read-only mode removes the write scopes/tools.

Run `python -X utf8 -m pytest tests/test_youtube.py tests/test_scopes.py
tests/core/test_public_pages.py tests/core/test_http_oauth_scope_config.py -q`.
Then start the HTTP server with YouTube-only services, verify OAuth discovery,
unauthenticated 401 protection and the ten-tool catalogue. After owner consent,
call `youtube_auth_status` and `youtube_channel_overview` to verify the intended
channel before requesting private analytics.

For updates, compare all three source branches and Workspace upstream, review
changes, run regression checks and deploy a pinned reviewed commit. Do not
automatically pull arbitrary upstream code at container startup.
