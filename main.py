import os
import json
from datetime import date
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
import gspread
from google.oauth2 import service_account

SHEET_NAME = "Theatre Jobs"

ROLE_KEYWORDS = [
    "theatre technician",
    "theater technician",
    "perioperative theatre",
    "perioperative theater",
    "cssd technician",
    "theatre tech",
    "theater tech",
]

ENTRY_KEYWORDS = [
    "intern",
    "internship",
    "entry level",
    "entry-level",
    "graduate",
    "no experience",
    "fresh graduate",
    "trainee",
]

SOURCES = [
    {
        "name": "MyJobMag Kenya",
        "urls": [
            "https://www.myjobmag.co.ke/search/jobs?q=theatre+technician",
            "https://www.myjobmag.co.ke/search/jobs?q=perioperative+theatre",
        ],
    },
    {
        "name": "BrighterMonday Kenya",
        "urls": [
            "https://www.brightermonday.co.ke/jobs?q=theatre+technician",
            "https://www.brightermonday.co.ke/jobs?q=perioperative+theatre",
        ],
    },
    {
        "name": "Fuzu Kenya",
        "urls": [
            "https://www.fuzu.com/kenya/jobs?search=theatre+technician",
        ],
    },
]

SKIP_PATTERNS = [
    "/login", "/register", "/signup", "/about", "/contact",
    "/privacy", "/terms", "javascript:", "mailto:", "#",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def get_sheet():
    raw = os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]
    creds_info = json.loads(raw)
    creds = service_account.Credentials.from_service_account_info(
        creds_info,
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ],
    )
    gc = gspread.authorize(creds)
    sh = gc.open_by_key(os.environ["GOOGLE_SHEET_ID"])
    try:
        ws = sh.worksheet(SHEET_NAME)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=SHEET_NAME, rows=1000, cols=6)
    first_row = ws.row_values(1)
    if not first_row or first_row == [""]:
        ws.append_row([
            "Job Title", "Employer", "Location",
            "Date Posted", "Link", "Entry-Level Signal",
        ])
    return ws


def existing_links(ws):
    try:
        values = ws.col_values(5)
        return set(v.strip() for v in values[1:] if v.strip())
    except Exception:
        return set()


def contains_any(text, keywords):
    text = text.lower()
    return any(k in text for k in keywords)


def entry_signal(text):
    text = text.lower()
    for k in ENTRY_KEYWORDS:
        if k in text:
            return k
    return "—"


def fetch_candidates(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=25)
        r.raise_for_status()
    except Exception as e:
        print(f"  fetch failed for {url}: {e}")
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    found = []
    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text(" ", strip=True).split())
        if not text or len(text) < 6:
            continue
        href = urljoin(url, a["href"])
        if any(p in href.lower() for p in SKIP_PATTERNS):
            continue
        parent = a.find_parent(["article", "li", "div"])
        context = ""
        if parent:
            context = " ".join(parent.get_text(" ", strip=True).split())[:600]
        combined = f"{text} {context}".lower()
        if not contains_any(combined, ROLE_KEYWORDS):
            continue
        found.append({
            "title": text,
            "link": href,
            "context": context,
        })
    return found


def main():
    ws = get_sheet()
    seen = existing_links(ws)
    new_rows = []

    for source in SOURCES:
        print(f"=== {source['name']} ===")
        for url in source["urls"]:
            print(f"  trying {url}")
            candidates = fetch_candidates(url)
            print(f"  found {len(candidates)} candidate link(s)")
            for c in candidates:
                link = c["link"]
                if link in seen:
                    continue
                seen.add(link)
                combined = f"{c['title']} {c['context']}"
                new_rows.append([
                    c["title"][:200],
                    "—",
                    "Kenya",
                    date.today().isoformat(),
                    link,
                    entry_signal(combined),
                ])

    if new_rows:
        ws.append_rows(new_rows, value_input_option="USER_ENTERED")
        print(f"Appended {len(new_rows)} new row(s).")
    else:
        print("No new matching jobs found this run.")


if __name__ == "__main__":
    main()
