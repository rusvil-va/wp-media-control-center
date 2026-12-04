import os
import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlparse

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

app = FastAPI(title="WP Media Control Center", version="1.4.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

VALID_STATUSES = {"Deleted", "Retained", "For Review", "In Progress", "Issue Deleting", "Human Action Required"}


class SyncRequest(BaseModel):
    site_url: str
    username: str
    password: str
    apps_script_url: Optional[str] = ""


class DeleteRequest(BaseModel):
    site_url: str
    username: str
    password: str
    media_id: int


class AuditItem(BaseModel):
    site_url: Optional[str] = ""
    media_id: Optional[Any] = None
    media_url: str
    wp_admin_link: Optional[str] = ""
    filename: Optional[str] = ""
    status: str = "In Progress"
    suggested_rule: Optional[str] = ""
    source_match: Optional[str] = ""
    reason: Optional[str] = ""
    raw_notes: Optional[str] = ""
    page_location_url: Optional[str] = ""
    width: Optional[Any] = None
    height: Optional[Any] = None
    alt_text: Optional[str] = ""
    caption: Optional[str] = ""
    image_meta: Optional[Dict[str, Any]] = None
    use_ai_reason: bool = False
    tineye_status: Optional[str] = ""
    tineye_match_count: Optional[Any] = None
    tineye_evidence_url: Optional[str] = ""
    tineye_summary: Optional[str] = ""
    lens_status: Optional[str] = ""
    lens_match_count: Optional[Any] = None
    lens_evidence_url: Optional[str] = ""
    lens_summary: Optional[str] = ""
    lens_copyright_response: Optional[str] = ""
    blocker_type: Optional[str] = ""
    blocker_reason: Optional[str] = ""
    human_action_required: bool = False
    screenshot_url: Optional[str] = ""
    search_attempted_at: Optional[str] = ""
    evidence_reviewed: bool = False


class CsvImportRequest(BaseModel):
    apps_script_url: Optional[str] = ""
    items: List[Dict[str, Any]] = Field(default_factory=list)


class AuditLogRequest(BaseModel):
    apps_script_url: str
    n8n_webhook_url: Optional[str] = ""
    use_ai_reason: bool = False
    items: List[AuditItem] = Field(default_factory=list)


class ReverseSearchRequest(BaseModel):
    items: List[AuditItem] = Field(default_factory=list)
    n8n_webhook_url: Optional[str] = ""


class ReverseSearchResult(BaseModel):
    media_url: str
    tineye_status: Optional[str] = ""
    tineye_match_count: Optional[Any] = None
    tineye_evidence_url: Optional[str] = ""
    lens_status: Optional[str] = ""
    lens_match_count: Optional[Any] = None
    lens_evidence_url: Optional[str] = ""
    blocker_type: Optional[str] = ""
    blocker_reason: Optional[str] = ""
    human_action_required: bool = False
    screenshot_url: Optional[str] = ""
    search_attempted_at: Optional[str] = ""
    source_match: Optional[str] = ""
    reason: Optional[str] = ""


class ExportRequest(BaseModel):
    items: List[AuditItem] = Field(default_factory=list)


def clean_site_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="WordPress site URL is required")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    return url.rstrip("/")


def html_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"<[^>]+>", " ", value).replace("&nbsp;", " ").strip()


def extract_meta(media: Dict[str, Any]) -> Dict[str, Any]:
    raw = media.get("image_meta") or {}
    if not isinstance(raw, dict):
        raw = {}
    exif = media.get("acf") or {}
    if not isinstance(exif, dict):
        exif = {}
    return {
        "camera": raw.get("camera") or raw.get("Camera") or exif.get("camera") or "",
        "copyright": raw.get("copyright") or raw.get("Copyright") or exif.get("copyright") or "",
        "credit": raw.get("credit") or raw.get("Credit") or exif.get("credit") or "",
        "software": raw.get("software") or raw.get("Software") or exif.get("software") or "",
        "aperture": raw.get("aperture") or raw.get("focal_length") or "",
    }


def rule_suggest(site_url: str, url: str, filename: str, alt: str, caption: str, meta: Dict[str, Any]) -> str:
    parts = [url, filename, alt, caption]
    parts.extend(str(v) for v in meta.values() if v)
    haystack = " ".join(parts).lower()
    risky = ("shutterstock", "getty", "istock", "alamy", "123rf", "depositphotos", "imgur")
    retained = ("pexels", "unsplash", "logo", "badge", "midjourney", "dall-e", "dalle", "firefly", "ai-generated", "stable diffusion")
    try:
        host = urlparse(site_url).hostname or ""
        if host and host in haystack:
            retained += (host,)
    except Exception:
        pass
    if "blackswanmedia.co" in haystack:
        retained += ("blackswanmedia.co",)
    if any(term in haystack for term in risky):
        return "Delete Suggested"
    if any(term in haystack for term in retained):
        return "Retain Suggested"
    return "No Suggestion"


def auth_error_detail(status_code: int) -> str:
    if status_code in (401, 403):
        return (
            "WordPress authentication was blocked (HTTP %s). Verify the username and Application Password, "
            "and check Wordfence, Cloudflare, or another security plugin for Basic Auth restrictions."
            % status_code
        )
    return f"WordPress returned HTTP {status_code}"


@app.exception_handler(Exception)
async def unhandled_error(request, exc):
    if isinstance(exc, HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return JSONResponse(status_code=500, content={"detail": f"Unexpected server error: {exc}"})


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.post("/api/wp/sync")
async def sync_media(payload: SyncRequest):
    site_url = clean_site_url(payload.site_url)
    if not payload.username or not payload.password:
        raise HTTPException(status_code=400, detail="Username and password/Application Password are required")

    media: List[Dict[str, Any]] = []
    page = 1
    timeout = httpx.Timeout(30.0)
    async with httpx.AsyncClient(timeout=timeout, auth=(payload.username, payload.password), headers={"Accept": "application/json"}) as client:
        while True:
            endpoint = f"{site_url}/wp-json/wp/v2/media"
            try:
                response = await client.get(
                    endpoint,
                    params={"media_type": "image", "per_page": 100, "page": page},
                    follow_redirects=True,
                )
            except httpx.RequestError as exc:
                raise HTTPException(status_code=502, detail=f"Could not reach WordPress: {exc}")
            if response.status_code != 200:
                raise HTTPException(status_code=response.status_code if response.status_code in (401, 403) else 502,
                                    detail=auth_error_detail(response.status_code))
            try:
                batch = response.json()
            except Exception:
                raise HTTPException(status_code=502, detail="WordPress returned a non-JSON or malformed response")
            for m in batch:
                media_url = m.get("source_url") or ""
                if not media_url:
                    continue
                filename = re.split(r"[?#]", urlparse(media_url).path)[0].rsplit("/", 1)[-1]
                media_id = int(m.get("id") or 0)
                alt = html_text((m.get("alt_text") or ""))
                caption = html_text(((m.get("caption") or {}).get("rendered") if isinstance(m.get("caption"), dict) else m.get("caption")))
                meta = extract_meta(m)
                suggested = rule_suggest(site_url, media_url, filename, alt, caption, meta)
                media.append({
                    "media_id": media_id,
                    "media_url": media_url,
                    "wp_admin_link": f"{site_url}/wp-admin/post.php?post={media_id}&action=edit",
                    "filename": filename,
                    "width": m.get("media_details", {}).get("width") if isinstance(m.get("media_details"), dict) else None,
                    "height": m.get("media_details", {}).get("height") if isinstance(m.get("media_details"), dict) else None,
                    "upload_date": m.get("date") or "",
                    "alt_text": alt,
                    "caption": caption,
                    "image_meta": meta,
                    "suggested_rule": "Not Checked",
                    "status": "In Progress",
                    "source_match": "",
                    "reason": "",
                    "raw_notes": "",
                    "site_url": site_url,
                })
            total_pages = int(response.headers.get("X-WP-TotalPages", "1") or 1)
            if page >= total_pages or len(batch) < 100:
                break
            page += 1

    if payload.apps_script_url:
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                existing_response = await client.get(payload.apps_script_url.strip(), follow_redirects=True)
                existing_response.raise_for_status()
                existing_json = existing_response.json()
        except Exception:
            existing_json = {"rows": []}
        rows = existing_json.get("rows", []) if isinstance(existing_json, dict) else existing_json
        if isinstance(rows, list):
            existing_map = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                media_url = row.get("media_url") or row.get("Media URL") or ""
                if media_url:
                    existing_map[media_url] = row
            for item in media:
                row = existing_map.get(item["media_url"])
                if not row:
                    continue
                status = row.get("status") or row.get("Status")
                reason = row.get("reason") or row.get("Reason")
                source = row.get("source_match") or row.get("Source Match")
                notes = row.get("raw_notes") or row.get("Notes")
                if status in VALID_STATUSES:
                    item["status"] = status
                if reason:
                    item["reason"] = reason
                if source:
                    item["source_match"] = source
                if notes:
                    item["raw_notes"] = notes

    return {"site_url": site_url, "count": len(media), "items": media}


@app.post("/api/wp/delete")
async def delete_media(payload: DeleteRequest):
    site_url = clean_site_url(payload.site_url)
    if not payload.media_id:
        raise HTTPException(status_code=400, detail="media_id is required")
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0), auth=(payload.username, payload.password)) as client:
        try:
            response = await client.delete(
                f"{site_url}/wp-json/wp/v2/media/{payload.media_id}",
                params={"force": "true"},
                follow_redirects=True,
            )
        except httpx.RequestError as exc:
            return {"status": "Issue Deleting", "error": str(exc)}
    if 200 <= response.status_code < 300:
        return {"status": "Deleted"}
    detail = response.text[:500] or auth_error_detail(response.status_code)
    if response.status_code in (401, 403):
        detail = auth_error_detail(response.status_code)
    return {"status": "Issue Deleting", "error": f"HTTP {response.status_code}: {detail}"}


@app.post("/api/audit/log")
async def audit_log(payload: AuditLogRequest):
    if not payload.apps_script_url:
        raise HTTPException(status_code=400, detail="apps_script_url is required")
    if not payload.items:
        raise HTTPException(status_code=400, detail="At least one audit item is required")

    prepared = []
    async with httpx.AsyncClient(timeout=httpx.Timeout(45.0)) as client:
        for item in payload.items:
            row = item.model_dump() if hasattr(item, "model_dump") else item.dict()
            if (payload.use_ai_reason or row.get("use_ai_reason")) and payload.n8n_webhook_url:
                try:
                    ai_response = await client.post(payload.n8n_webhook_url.strip(), json={
                        "site_url": row.get("site_url", ""),
                        "media_url": row["media_url"],
                        "status": row.get("status", "In Progress"),
                        "source_match": row.get("source_match", ""),
                        "raw_notes": row.get("raw_notes", "") or row.get("reason", ""),
                    }, follow_redirects=True)
                    ai_response.raise_for_status()
                    ai_json = ai_response.json()
                    reason = ai_json.get("reason") or ai_json.get("clean_reason") or ai_json.get("text") or ai_json.get("message")
                    if not isinstance(reason, str):
                        reason = str(reason) if reason is not None else ""
                    if reason:
                        row["reason"] = reason.strip()
                except Exception as exc:
                    row["reason"] = row.get("raw_notes", "") or row.get("reason", "")
                    row["ai_error"] = str(exc)
            prepared.append(row)

        try:
            sheet_response = await client.post(payload.apps_script_url.strip(), json={"items": prepared}, follow_redirects=True)
            sheet_response.raise_for_status()
        except httpx.RequestError as exc:
            raise HTTPException(status_code=502, detail=f"Could not reach Google Apps Script: {exc}")
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Google Apps Script rejected the log: {exc}")

        try:
            result = sheet_response.json()
        except Exception:
            raise HTTPException(status_code=502, detail="Google Apps Script returned a non-JSON response")
        if isinstance(result, dict) and result.get("ok") is False:
            raise HTTPException(status_code=502, detail=result.get("error", "Google Apps Script rejected the log"))
        return {"ok": True, "logged": len(prepared), "result": result}


@app.post("/api/reverse-search/result")
async def reverse_search_result(result: ReverseSearchResult):
    row = result.model_dump() if hasattr(result, "model_dump") else result.dict()
    if row.get("human_action_required"):
        row["status"] = "Human Action Required"
    else:
        row["status"] = "For Review"
    return {"ok": True, "status": row["status"], "media_url": row["media_url"], "blocker_type": row.get("blocker_type", ""), "blocker_reason": row.get("blocker_reason", "")}


@app.post("/api/csv/import")
async def import_csv(payload: CsvImportRequest):
    if not payload.items:
        raise HTTPException(status_code=400, detail="No CSV rows were provided")

    valid_statuses = VALID_STATUSES
    normalized = []
    for raw in payload.items:
        media_url = str(raw.get("media_url") or raw.get("Media URL") or "").strip()
        if not media_url:
            continue
        status = str(raw.get("status") or raw.get("Status") or "In Progress").strip()
        if status not in valid_statuses:
            status = "In Progress"
        normalized.append({
            "site_url": str(raw.get("site_url") or raw.get("WordPress Site") or "").strip(),
            "media_id": raw.get("media_id") or raw.get("Media ID") or None,
            "media_url": media_url,
            "wp_admin_link": str(raw.get("wp_admin_link") or raw.get("WP Admin Link") or "").strip(),
            "filename": str(raw.get("filename") or raw.get("Filename") or media_url.rsplit("/", 1)[-1]).strip(),
            "width": raw.get("width") or raw.get("Width") or None,
            "height": raw.get("height") or raw.get("Height") or None,
            "status": status,
            "suggested_rule": str(raw.get("suggested_rule") or raw.get("Suggested Rule") or "").strip(),
            "source_match": str(raw.get("source_match") or raw.get("Source Match") or "").strip(),
            "reason": str(raw.get("reason") or raw.get("Reason") or "").strip(),
            "raw_notes": str(raw.get("raw_notes") or raw.get("Raw Notes") or "").strip(),
            "page_location_url": str(raw.get("page_location_url") or raw.get("Page/Location URL") or "").strip(),
            "use_ai_reason": False,
        })

    if not normalized:
        raise HTTPException(status_code=400, detail="CSV contained no rows with a Media URL")

    if payload.apps_script_url:
        async with httpx.AsyncClient(timeout=httpx.Timeout(45.0)) as client:
            try:
                response = await client.post(payload.apps_script_url.strip(), json={"items": normalized}, follow_redirects=True)
                response.raise_for_status()
                result = response.json()
                if isinstance(result, dict) and result.get("ok") is False:
                    raise HTTPException(status_code=502, detail=result.get("error", "Google Apps Script rejected the import"))
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(status_code=502, detail=f"Could not import CSV rows into Google Sheets: {exc}")

    return {"ok": True, "imported": len(normalized), "items": normalized}


@app.post("/api/reverse-search/batch")
async def reverse_search_batch(payload: ReverseSearchRequest):
    if not payload.items:
        raise HTTPException(status_code=400, detail="At least one item is required")

    prepared = []
    for item in payload.items:
        row = item.model_dump() if hasattr(item, "model_dump") else item.dict()
        row["tineye_status"] = row.get("tineye_status") or "Ready for Browser Automation"
        row["lens_status"] = row.get("lens_status") or "Ready for Browser Automation"
        row["tineye_evidence_url"] = f"https://www.tineye.com/search?url={quote(item.media_url, safe=':/?=&')}"
        row["lens_evidence_url"] = f"https://lens.google.com/uploadbyurl?url={quote(item.media_url, safe=':/?=&')}"
        row["status"] = "In Progress"
        prepared.append(row)

    return {
        "ok": True,
        "queued": len(prepared),
        "worker": "browser-assisted",
        "deletion_enabled": False,
        "items": prepared,
    }


@app.post("/api/export/validate")
async def validate_export(payload: ExportRequest):
    if not payload.items:
        raise HTTPException(status_code=400, detail="At least one item is required")

    blocked = []
    for item in payload.items:
        reviewed = item.evidence_reviewed
        both_have_results = bool(item.tineye_status and item.lens_status and item.tineye_status != "Not run" and item.lens_status != "Not run")
        human_blocked = item.human_action_required and bool(item.blocker_type and item.blocker_reason)
        if not (reviewed or both_have_results or human_blocked):
            blocked.append({"media_url": item.media_url, "reason": "TinEye and Google Lens review evidence are incomplete; human review or exact blocker details are required before export."})

    if blocked:
        return {"ok": False, "export_allowed": False, "blocked_count": len(blocked), "blocked": blocked}
    return {"ok": True, "export_allowed": True, "reviewed_count": len(payload.items)}


if not os.getenv("VERCEL"):
    public_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "public"))
    if os.path.isdir(public_dir):
        app.mount("/", StaticFiles(directory=public_dir, html=True), name="public")
