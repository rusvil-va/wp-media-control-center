# WP Media Control Center

Review the images in a WordPress Media Library for possible copyright problems. Check each one with TinEye or Google Lens, record a decision, and delete the images you confirm should go.

**Live demo:** https://wp-media-control-center.vercel.app

The dashboard starts empty. Images appear only after you connect a WordPress site.

## Before you start

You need:

- A WordPress site you are allowed to manage, served over HTTPS.
- A user that can manage its media, such as an Administrator or Editor.
- An **Application Password** for that user: in WordPress, go to **Users → Profile → Application Passwords**, enter a name, and click **Add New Application Password**. Do not use your normal login password.

Try it on a staging site first. Deleting is permanent.

## Quick start

1. Open the dashboard.
2. Enter the site URL, username and Application Password.
3. Click **Connect & Scrape Media**. All images in the Media Library are listed, 30 per page.
4. For each image, click **TinEye** or **Google Lens** to see where else it appears.
5. Pick a **Source Match**, add notes, and click a status button.
6. Click **Export CSV** to keep a copy of your work.

## Your work is not saved in the browser

Images, decisions, notes and passwords are held only while the page is open. **Reloading or closing the tab clears them.** Before you leave, export a CSV or connect a Google Sheet (below).

The only things the browser remembers are the two addresses under **Webhooks Config**.

## The dashboard

| Control | What it does |
|---|---|
| Status and rule filters, search, **Hide <250px** | Narrow the list |
| **Retained**, **For Review**, **Issue Deleting** | Record a decision |
| **Deleted** | Marks the image as deleted. It does **not** remove it from WordPress |
| **Delete from WP** | Permanently deletes the image from WordPress, after a confirmation |
| **Batch Open Next 10** | Opens ten TinEye or Lens tabs (allow pop-ups) |
| **Bulk Mark Visible as Retained** | Marks every image on the current page |
| **Import CSV** / **Export CSV** | Load evidence, or download the filtered list |
| Site buttons | Switch between sites connected since the page was opened |

A **Cross-Site / Filename duplicate** badge means the same file name or address was found on another connected site.

Keyboard shortcuts act on the first image of the page: `1` retain, `2` open TinEye and Lens, `3` mark as deleted.

## Google Sheets log (optional)

Keeps a record that survives reloads.

1. Create a Google Sheet and open **Extensions → Apps Script**.
2. Paste in `apps-script/Code.gs`.
3. **Deploy → New deployment → Web app**, with access set to **Anyone**.
4. Paste the `/exec` address into **Webhooks Config → Google Apps Script URL**, before you connect.

Status buttons then write to an `Audit_Log` tab. The next time you connect, saved statuses, source matches and notes are restored.

Anyone who has the `/exec` address can read and write that log, so keep it private.

## AI-written reasons with n8n (optional)

1. Import `n8n/workflow.json` into n8n.
2. Add an OpenAI credential and activate the workflow.
3. Paste its production webhook address into **Webhooks Config → Self-hosted n8n Webhook URL**, replacing the prefilled one.
4. Tick **Rephrase reason via n8n AI** on an image, then click a status button.

This needs the Google Sheets log to be set up.

## CSV import

Only `Media URL` is required. Other columns: `WordPress Site`, `Media ID`, `WP Admin Link`, `Filename`, `Width`, `Height`, `Status`, `Suggested Rule`, `Source Match`, `Reason`, `Raw Notes`, `Page/Location URL`.

Rows are matched by address, then by file name. Connect your site first, then import, because connecting replaces the list. Importing never deletes anything in WordPress.

## Troubleshooting

| Problem | Try |
|---|---|
| Authentication blocked (401 or 403) | Check the username and Application Password. Security plugins or Cloudflare may block this kind of login |
| Could not reach WordPress | Check the site address, and that `https://your-site/wp-json/` opens |
| Thumbnails do not load | The site may block images being shown on other domains |
| Nothing in the Sheet | Check the `/exec` address and that access is **Anyone** |

## Privacy

Your WordPress login is sent to this app's server with each connect and delete request, and passed to your site. The server does not store it. If you would rather not send it through the public demo, run your own copy.

## Run it yourself

```bash
git clone https://github.com/rusvil-va/wp-media-control-center.git
cd wp-media-control-center
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn api.index:app --reload --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/.

**Deploy to Vercel:** import the repository in Vercel and deploy. `vercel.json` already sets up the routes.

**Change styles:** `npm install && npm run build` rebuilds `public/styles.css`.
