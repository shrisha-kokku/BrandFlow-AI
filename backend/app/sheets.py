import os
from datetime import datetime, timezone
from functools import cache
from pathlib import Path
from uuid import uuid4

import gspread
from google.oauth2.credentials import Credentials


PRODUCT_COLUMNS = ("id", "name", "facts", "source")
CONTENT_COLUMNS = ("caption", "visual", "subject", "email", "hook_1", "hook_2", "hook_3")
DRAFT_COLUMNS = ("id", "created_at", "product", "facts", "source", "status", *CONTENT_COLUMNS)
PENDING = "Pending review"
SHEETS_SCOPES = ("https://www.googleapis.com/auth/spreadsheets",)
GOOGLE_TOKEN = Path(__file__).resolve().parents[2] / ".env.google-token.json"


def authorize_google():
    client_file = os.getenv("GOOGLE_OAUTH_CLIENT_FILE")
    if not client_file or not Path(client_file).is_file():
        raise SystemExit("Set GOOGLE_OAUTH_CLIENT_FILE in .env to the full path of your downloaded Desktop app JSON.")
    gspread.oauth(
        scopes=SHEETS_SCOPES,
        credentials_filename=client_file,
        authorized_user_filename=GOOGLE_TOKEN,
    )


@cache
def spreadsheet():
    if os.getenv("GOOGLE_OAUTH_CLIENT_FILE"):
        credentials = Credentials.from_authorized_user_file(str(GOOGLE_TOKEN), scopes=SHEETS_SCOPES)
        client = gspread.authorize(credentials)
    else:
        client = gspread.service_account(
            filename=os.environ["GOOGLE_APPLICATION_CREDENTIALS"], scopes=SHEETS_SCOPES
        )
    client.set_timeout(15)
    return client.open_by_key(os.environ["GOOGLE_SHEET_ID"])


def products():
    header, *rows = spreadsheet().worksheet("Products").get_all_values() or [[]]
    if tuple(header) != PRODUCT_COLUMNS:
        raise ValueError("The Products tab needs the headers listed in the README.")
    catalog = []
    seen = set()
    for row in rows:
        if not any(row):
            continue
        values = [value.strip() for value in row]
        if len(values) != len(PRODUCT_COLUMNS) or not all(values):
            raise ValueError("Every product needs an ID, name, facts, and source.")
        item = dict(zip(PRODUCT_COLUMNS, values))
        if item["id"] in seen:
            raise ValueError("Product IDs must be unique.")
        seen.add(item["id"])
        catalog.append(item)
    return catalog


def draft_tab():
    tab = spreadsheet().worksheet("Drafts")
    header = tab.row_values(1)
    if tuple(header) == DRAFT_COLUMNS:
        return tab

    blank_tab = not header and not any(any(row) for row in tab.get_all_values())
    pasted_as_one_cell = len(header) == 1 and tuple(header[0].split()) == DRAFT_COLUMNS
    if blank_tab or pasted_as_one_cell:
        tab.update([list(DRAFT_COLUMNS)], "A1:M1", value_input_option="RAW")
        return tab

    raise ValueError("Set the Drafts headers in row 1, one header per cell from A1 to M1. See the README.")


def drafts():
    rows = draft_tab().get_all_values()[1:]
    return [dict(zip(DRAFT_COLUMNS, row)) for row in reversed(rows) if row and row[0]]


def save_draft(product, content):
    draft = {
        "id": str(uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "product": product["name"],
        "facts": product["facts"],
        "source": product["source"],
        "status": PENDING,
        **content,
    }
    draft_tab().append_row([draft[column] for column in DRAFT_COLUMNS], value_input_option="RAW")
    return draft


def review_draft(draft_id, status):
    tab = draft_tab()
    match = tab.find(draft_id, in_column=1)
    if match is None or match.row == 1:
        raise LookupError("Draft not found.")
    tab.update_cell(match.row, DRAFT_COLUMNS.index("status") + 1, status)
