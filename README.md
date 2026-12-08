# BrandFlow AI

BrandFlow AI turns verified product facts into marketing drafts for **Nothing**. The demo uses **Ear (3a)** and **Ear (open)**.

Select a product and click **Generate content**. FastAPI starts a LangGraph workflow that reads the product's facts from Google Sheets, asks Groq to write the drafts, checks the response, and saves a **Pending review** row. Each row contains an Instagram caption and visual concept, an email subject and body, and three ad hooks.

The reviewer can compare the copy with the source facts and choose **Approve** or **Request changes**. Both actions save the review decision. To generate a fresh version, click **Generate content** again. The prototype ends at human review.

[System design](#system-design) · [Run on Windows](#run-on-windows) · [Verify manually](#verify-manually)

## Demo

- [Watch the video walkthrough](https://drive.google.com/file/d/1IqoM7iuMl2hXo4O7zufCQCz2bm_zKZBw/view?usp=sharing)
- [Download the generated sample drafts](BrandFlow%20AI%20-%20Drafts.csv)

## What you need

1. A [Groq API key](https://console.groq.com/keys). The app uses Groq's hosted GPT-OSS 20B.
2. A Google spreadsheet with the two tabs below. Copy its ID from the URL between `/d/` and `/edit`.
3. Google Sheets access. Enable the **Google Sheets API** in your Google Cloud project. For a local demo, use a **Desktop app** OAuth client and sign in with a Google account that can edit the spreadsheet. [Google OAuth setup](https://developers.google.com/workspace/guides/create-credentials)

Paste these tab-separated rows into cell A1 of **Products**.

```tsv
id	name	facts	source
ear-3a	Nothing Ear (3a)	12 mm driver; Hi-Res Audio; active noise cancellation.	https://nothing.tech/products/ear-3a
ear-open	Nothing Ear (open)	Open Sound Technology lets you hear your surroundings while listening; lightweight design with a silicone hook; transparent design.	https://nothing.tech/products/ear-open
```

The app fills in the headers when **Drafts** is blank. To set them manually, paste this row into cell A1.

```tsv
id	created_at	product	facts	source	status	caption	visual	subject	email	hook_1	hook_2	hook_3
```

## Run on Windows

Fill in `GROQ_API_KEY`, `GOOGLE_SHEET_ID`, and `GOOGLE_OAUTH_CLIENT_FILE` in the root `.env` file. If you're starting from a fresh clone, run `Copy-Item .env.example .env` first. Use a full path with forward slashes for the OAuth client file. The app loads `.env` on startup. Values already set in PowerShell take precedence.

In Google Cloud, open **Google Auth Platform** and complete the app setup. Use **Internal** if your Google Workspace organization offers it and your sheet account belongs to it. If you use **External** in testing mode, add the Google account that can edit the sheet under **Audience → Test users**. Under **Clients**, create a **Desktop app** client and download its JSON to the path specified in `.env`.

Open PowerShell in the project folder.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from backend.app.main import sheets; sheets.authorize_google()"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

The authorization command opens a browser for Google sign-in and stores the authorization in the Git-ignored `.env.google-token.json`. Run it before starting the server. If the authorization expires or you change Google accounts, remove that token file and run the command again.

If your project already uses a service account, leave `GOOGLE_OAUTH_CLIENT_FILE` blank and set `GOOGLE_APPLICATION_CREDENTIALS` to its key path. Share the spreadsheet as **Editor** with the service account and skip the browser authorization command.

Open **http://127.0.0.1:8000** in your browser. API documentation is at **http://127.0.0.1:8000/docs**. Restart the server after editing `.env`.

## Verify manually

1. Generate drafts for both products. Each draft should show an Instagram caption ending with three distinct, relevant hashtags, a written visual concept, an email subject and body, and exactly three distinct ad hooks.
2. Open **Verified product facts**. Compare the claims with the source and look for invented specs, discounts, or missing qualifiers.
3. Check **Drafts** in Google Sheets. Each successful run should add one complete **Pending review** row.
4. Click **Approve** or **Request changes**. Refresh the page and check that the status persisted in both places.
5. Stop the server with **Ctrl+C**, set `$env:GROQ_API_KEY = "invalid-for-demo"`, and restart it. Generate again. Expect an error in the browser and no new row. Stop the server, run `Remove-Item Env:GROQ_API_KEY` to clear the temporary override, and restart.

Optional PowerShell checks while the server is running. The POST sends a real Groq request and creates a draft row.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/products
$draft = Invoke-RestMethod http://127.0.0.1:8000/api/drafts -Method Post -ContentType 'application/json' -Body '{"product_id":"ear-3a"}'
$draft
Invoke-RestMethod "http://127.0.0.1:8000/api/drafts/$($draft.id)" -Method Patch -ContentType 'application/json' -Body '{"status":"Approved"}'
Invoke-RestMethod http://127.0.0.1:8000/api/drafts
```

## System design

```mermaid
flowchart LR
    Form["Select product and click Generate"] --> API["FastAPI"]
    API --> Load["LangGraph loads facts"]
    Catalog["Google Sheets · Products"] --> Load
    Load --> Generate["Groq writes channel drafts"]
    Voice["Nothing voice guide"] --> Generate
    Generate --> Validate["Check fields, hooks and numbers"]
    Validate --> Drafts["Google Sheets · Drafts"]
    Drafts --> Review["Human reviews and sets status"]
    Review -. Approved draft .-> Publish["Scheduler and channel APIs · production design"]
```

- **Trigger and enrichment.** A form submits a product ID. The workflow reads its current catalog row and combines the facts with a brand guide based on Nothing's official product copy. The source URL and fact snapshot travel with the draft. Catalog facts are curated once from official pages.
- **Generation and guardrails.** Groq returns structured copy using short sentences, playful understatement, and concrete benefits. Python checks that fields are populated, three hooks are distinct, and numeric tokens come from approved facts, with an allowance for the visual aspect ratio. A reviewer checks meaning, context, and tone.
- **Formatting.** The pack contains an Instagram caption with three distinct hashtags, written 4:5 art direction, an email subject and body, and three one-line ad hooks. Groq returns the hashtags as separate fields, and Python appends them to the caption before saving. Each channel has its own section in the review UI.
- **Approval and publishing.** The app records a human's approval or request for changes. A production scheduler would pick up an approved draft with a scheduled time and send it to the appropriate channel API. The prototype stops at staging and approval.
- **Errors and volume.** The Groq client retries transient errors once. Failed validation stops before staging. If a Sheets write times out, refresh the draft list before generating again because the write may have succeeded. For 100 SKUs, queue one job per product, limit worker concurrency to provider quotas, retry transient failures with backoff, and use a stable job ID in a durable store to prevent duplicate publication. A failed job can be retried independently.
