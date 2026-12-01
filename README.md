# WP Media Control Center

## Version 1.1

Version 1.1 adds browser-assisted TinEye/Google Lens queueing, evidence fields, exact automation blocker reporting, and `Human Action Required` status. Automated deletion remains disabled. Roll back with `git switch master` or `git checkout v1.0.0` for the original 1.0 code.

A zero-build, Vercel-deployable control application for managing WordPress Media Library images, triaging TinEye and Google Lens evidence, logging decisions in Google Sheets, and deleting confirmed removals. Dedicated website auditing can remain in a separate application.

The FastAPI process serves both `/api/*` and the dashboard from `public/index.html`. Open `http://127.0.0.1:8000/` locally. In Vercel deployment, `/api/*` and `/` share the same origin.

## Local setup

```bash
cd /root/wp-media-control-center
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn api.index:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` and test against a staging WordPress site first.

## CSV evidence import

The dashboard **Import CSV** button and `POST /api/csv/import` support these flexible headers:

- `Media URL` (required)
- `WordPress Site`
- `Media ID`
- `WP Admin Link`
- `Filename`
- `Width`
- `Height`
- `Status`
- `Suggested Rule`
- `Source Match`
- `Reason`
- `Raw Notes`
- `Page/Location URL`

Rows match existing items by Media URL first or filename second. A CSV import updates or adds local records and can optionally upsert them to Google Sheets. Importing CSV data never deletes WordPress media.

## Google Apps Script

1. Create or open a Google spreadsheet.
2. Open **Extensions → Apps Script**.
3. Paste `apps-script/Code.gs`.
4. Deploy as a Web app with access set to **Anyone**.
5. Paste the `/exec` web-app URL into the dashboard Webhooks drawer.

The script creates an `Audit_Log` tab and upserts by Media URL using `LockService`.

## n8n AI rephrasing

Import `n8n/workflow.json`, configure an OpenAI or Anthropic credential, activate the workflow, and paste the production Webhook URL into the dashboard. AI is called only for items with **Rephrase reason via n8n AI** enabled. Keep credentials in n8n/Vercel, not in the browser.

## Testing checklist

1. Create a disposable image on a WordPress staging site.
2. Create a staging Application Password.
3. Sync and verify thumbnails, dimensions, metadata, and WP admin links.
4. Import a CSV containing the staging Media URL and a Page/Location URL.
5. Verify status, source match, notes, and CSV export.
6. Open a TinEye and Google Lens link for the uncertain test item.
7. Delete only the disposable test image using **Delete from WP**.
8. Verify the result is `Deleted` or `Issue Deleting` and logged in Google Sheets.

Never test deletion on production until the staging flow and WordPress security/plugin behavior are verified.

## Deployment

Push this folder to GitHub, import it into Vercel, and deploy. `vercel.json` rewrites `/api/*` to the FastAPI handler and public routes to `public/`. No WordPress credentials are stored server-side; the browser stores non-secret convenience credentials only in `localStorage`.
