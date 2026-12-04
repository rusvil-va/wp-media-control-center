import asyncio
import re
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from playwright.async_api import async_playwright

app = FastAPI(title="WP Media Reverse-Search Worker", version="1.4.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class CheckRequest(BaseModel):
    media_url: str
    filename: Optional[str] = ""
    copyright_prompt: Optional[str] = ""


BLOCKERS = (
    ("captcha", "CAPTCHA"),
    ("verify you are human", "CAPTCHA"),
    ("sign in", "Login required"),
    ("log in", "Login required"),
    ("unusual traffic", "Bot blocked"),
    ("access denied", "Access denied"),
)


def classifier(text: str):
    lower = text.lower()
    for phrase, blocker in BLOCKERS:
        if phrase in lower:
            return True, blocker, phrase
    return False, "", ""


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/check/tineye")
async def check_tineye(payload: CheckRequest):
    url = f"https://tineye.com/search?url={payload.media_url}"
    return await run_check("tineye", url, payload, 18)


@app.post("/check/lens")
async def check_lens(payload: CheckRequest):
    url = f"https://lens.google.com/uploadbyurl?url={payload.media_url}"
    return await run_check("lens", url, payload, 22)


async def run_check(provider: str, url: str, payload: CheckRequest, wait_seconds: int):
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(viewport={"width": 1280, "height": 900})
            page = await context.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(wait_seconds * 1000)
            body = await page.locator("body").inner_text(timeout=10000)
            blocked, blocker_type, phrase = classifier(body)
            if blocked:
                await browser.close()
                return {
                    "ok": True,
                    "provider": provider,
                    "human_action_required": True,
                    "blocker_type": blocker_type,
                    "blocker_reason": f"Detected '{phrase}' on the provider page.",
                    "summary": "",
                    "evidence_url": page.url,
                }

            summary = re.sub(r"\s+", " ", body).strip()
            summary = summary[:2000]
            match_count = None
            for line in summary.splitlines() if False else summary.lower().split("."):
                if "match" in line:
                    match_count = 1
                    break

            copyright_response = ""
            if provider == "lens" and payload.copyright_prompt:
                selectors = ['textarea', 'input[type="text"]', '[role="textbox"]', '[contenteditable="true"]']
                for selector in selectors:
                    try:
                        element = page.locator(selector).first
                        if await element.count():
                            await element.fill(payload.copyright_prompt)
                            await element.press("Enter")
                            await page.wait_for_timeout(12000)
                            copyright_response = re.sub(r"\s+", " ", await page.locator("body").inner_text(timeout=10000)).strip()[:3000]
                            break
                    except Exception:
                        continue

            await browser.close()
            return {
                "ok": True,
                "provider": provider,
                "human_action_required": False,
                "blocker_type": "",
                "blocker_reason": "",
                "summary": summary[:1200],
                "copyright_response": copyright_response,
                "match_count": match_count,
                "evidence_url": page.url,
            }
    except Exception as exc:
        lower = str(exc).lower()
        blocker = "Timeout" if "timeout" in lower else "Worker or service error"
        return {
            "ok": True,
            "provider": provider,
            "human_action_required": True,
            "blocker_type": blocker,
            "blocker_reason": str(exc)[:1000],
            "summary": "",
            "evidence_url": url,
        }
