import requests
from bs4 import BeautifulSoup
import re
import json
import time
import argparse

BASE = "https://indiarailinfo.com/pnr"

def fetch_page(t):
    url = f"{BASE}?t={t}"
    print(f"\nFetching URL: {url}")
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            return resp.text
        else:
            print(f"Received status code {resp.status_code} for t={t}")
    except requests.exceptions.RequestException as e:
        print(f"Request error for t={t}: {e}")
    return None

def extract_train_number(entry_soup):
    train_anchor = entry_soup.find("a", href=re.compile(r"^/train/"))
    if train_anchor:
        text = train_anchor.get_text(separator=" ", strip=True)
        return text.split("/", 1)[0].strip() if "/" in text else text
    return None

def scrape_by_t(t_start, t_end):
    result = []
    for t in range(t_start, t_end + 1):
        print(f"\nProcessing t={t}")
        html = fetch_page(t)
        if not html:
            print(f"  → Failed to fetch t={t}. Skipping.")
            continue

        soup = BeautifulSoup(html, "html.parser")
        entries = soup.find_all("div", id=re.compile(r"^P-\d+"))

        if not entries:
            print(f"  → No entries found for t={t}. Moving on.")
            continue

        print(f"  → Found {len(entries)} entries for t={t}, taking the first one only")

        first_entry = entries[0]
        train_no = extract_train_number(first_entry)
        if train_no:
            print(f"    • t={t} → Train No: {train_no}")
            result.append({
                "t": t,
                "train_no": train_no
            })

        time.sleep(0.1)

    return result

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Scrape only the first train number per t (omit p entirely)."
    )
    parser.add_argument("--t-start", type=int, default=1,
                        help="Starting t parameter (inclusive)")
    parser.add_argument("--t-end", type=int, default=100,
                        help="Ending t parameter (inclusive)")
    parser.add_argument("--output", type=str, default="trainnos_by_t.json",
                        help="Output JSON filename")
    args = parser.parse_args()

    data = scrape_by_t(args.t_start, args.t_end)
    print(f"\nTotal train entries fetched: {len(data)}")
    with open(args.output, "w") as f:
        json.dump(data, f, indent=4)
    print(f"Saved t+train_no pairs to {args.output}")