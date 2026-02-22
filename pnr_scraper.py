import requests
from bs4 import BeautifulSoup
import re
import json
import time
import argparse
import csv
import tempfile

BASE = "https://indiarailinfo.com/pnr"

def fetch_page(t, page):
    url = f"{BASE}/{page}?t={t}"
    print(f"Fetching URL: {url}")
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            return resp.text
        else:
            print(f"Received status code {resp.status_code} for t={t}, page={page}")
    except requests.exceptions.RequestException as e:
        print(f"Request error for t={t}, page={page}: {e}")
    return None


def extract_entry_data(entry_soup):
    journey_info = entry_soup.find("div", class_="pinkColor")
    journey_text = journey_info.get_text(separator=" ", strip=True) if journey_info else "N/A"

    date_match = re.search(r"([A-Za-z]{3}\s+[A-Za-z]{3}\s+\d{2},\s*\d{4})", journey_text)
    date = date_match.group(1).strip() if date_match else None

    dep_match = re.search(r"Dep:\s*([^@]+)@\s*([0-9:]+)", journey_text)
    dep_station = dep_match.group(1).strip() if dep_match else None
    dep_time = dep_match.group(2).strip() if dep_match else None

    arr_match = re.search(r"Arr:\s*([^@]+)@\s*([0-9:]+)", journey_text)
    arr_station = arr_match.group(1).strip() if arr_match else None
    arr_time = arr_match.group(2).strip() if arr_match else None

    distance_match = re.search(r"Distance:\s*([^C]+)Class:", journey_text)
    distance = distance_match.group(1).strip() if distance_match else None

    class_tag = journey_info.find("b") if journey_info else None
    travel_class = class_tag.get_text(strip=True) if class_tag else None

    tot_seats_match = re.search(r"Tot Seats\s*:\s*([^|]+)", journey_text)
    tot_seats = tot_seats_match.group(1).strip() if tot_seats_match else None

    chart_match = re.search(r"Charting\s*@\s*([0-9:]+)", journey_text)
    chart_time = chart_match.group(1).strip() if chart_match else None

    train_anchor = entry_soup.find("a", href=re.compile(r"^/train/"))
    if train_anchor:
        train_info_text = train_anchor.get_text(separator=" ", strip=True)
        if "/" in train_info_text:
            train_no, train_name = train_info_text.split("/", 1)
            train_no = train_no.strip()
            train_name = train_name.strip()
        else:
            train_no = None
            train_name = train_info_text
    else:
        train_no = None
        train_name = None

    pnr_anchor = entry_soup.find("a", class_="grayColor", href=re.compile(r"/pnr/blog/"))
    if pnr_anchor:
        pnr_text = pnr_anchor.get_text(strip=True)
        pnr_match = re.search(r"PNR:\s*(.*)", pnr_text)
        pnr = pnr_match.group(1).strip() if pnr_match else None
    else:
        pnr = None

    latest_status_div = entry_soup.find("div", class_="latestpnrstatus")
    latest_html = latest_status_div.decode_contents() if latest_status_div else ""

    passenger_pattern = (
        r"Passenger\s+(\d+):\s*<span class=\"[^\"]+\">(?:Waiting:\s*)?([^<]+)</span>.*?\(Booking Status:\s*<span class=\"[^\"]+\">([^<]+)</span>\)"
    )
    passenger_matches = re.findall(passenger_pattern, latest_html, flags=re.DOTALL)
    passengers = []
    for match in passenger_matches:
        passengers.append({
            "passenger_no": int(match[0]),
            "current_status": match[1].strip(),
            "booking_status": match[2].strip()
        })
    no_of_passengers = len(passengers)

    is_chart_prepared = not bool(re.search(r"Chart NOT Prepared", latest_html))

    return {
        "date": date,
        "dep_station": dep_station,
        "dep_time": dep_time,
        "arr_station": arr_station,
        "arr_time": arr_time,
        "distance": distance,
        "class": travel_class,
        "tot_seats": tot_seats,
        "chart_time": chart_time,
        "train_no": train_no,
        "train_name": train_name,
        "pnr": pnr,
        "no_of_passengers": no_of_passengers,
        "passengers": passengers,
        "is_chart_prepared": is_chart_prepared
    }


def scrape_t_list(t_list, max_pages_cap):
    all_entries = []
    for t in t_list:
        print(f"\nStarting t={t}")
        first_html = fetch_page(t, 0)
        if not first_html:
            print(f"No response for t={t}, page=0. Skipping.")
            continue

        first_soup = BeautifulSoup(first_html, "html.parser")
        header_div = first_soup.find("div", style=re.compile(r"font-weight\s*:\s*bold"))
        total_entries = 0
        if header_div:
            m = re.search(r"(\d+)\s+PNR Entries", header_div.get_text())
            if m:
                total_entries = int(m.group(1))
        page_limit = min(total_entries // 10, max_pages_cap)
        print(f"Total entries={total_entries}, scraping pages 0..{page_limit}")

        for page in range(page_limit + 1):
            html = first_html if page == 0 else fetch_page(t, page)
            if not html:
                print(f"No response for t={t}, page={page}. Continuing.")
                continue

            soup = BeautifulSoup(html, "html.parser")
            entries = soup.find_all("div", id=re.compile(r"^P-\d+"))
            if not entries:
                print(f"No entries at t={t}, page={page}. Breaking.")
                break

            print(f"Found {len(entries)} entries on t={t}, page={page}")
            for entry in entries:
                data = extract_entry_data(entry)
                if data.get("is_chart_prepared"):
                    data.update({"t": t, "page": page})
                    all_entries.append(data)
            # time.sleep(0.1)
        print(f"Completed t={t}")
    return all_entries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape PNR data for a list of t values from CSV.")
    parser.add_argument("--t-file", type=str, required=True,
                        help="Path to CSV file containing one t value per line (no header)")
    parser.add_argument("--row-start", type=int, default=1,
                        help="Starting row number in CSV (1-based, inclusive)")
    parser.add_argument("--row-end", type=int,
                        help="Ending row number in CSV (1-based, inclusive). Defaults to last row.")
    parser.add_argument("--max-pages-cap", type=int, default=1000,
                        help="Maximum page cap (inclusive)")
    parser.add_argument("--output", type=str,
                        help="Output JSON filename. If omitted, will be auto-generated based on rows.")
    args = parser.parse_args()

    # Read t values from CSV
    t_values = []
    with open(args.t_file, newline='') as csvfile:
        reader = csv.reader(csvfile)
        for row in reader:
            if row:
                try:
                    t_values.append(int(row[0]))
                except ValueError:
                    pass

    # Determine slice of rows
    start_idx = max(args.row_start - 1, 0)
    end_idx = args.row_end if args.row_end and args.row_end <= len(t_values) else len(t_values)
    selected_ts = t_values[start_idx:end_idx]

    # Generate output filename if not provided
    if args.output:
        output_file = args.output
    else:
        output_file = f"pnr_data_rows{args.row_start}_{end_idx}.json"

    results = []
    try:
        results = scrape_t_list(selected_ts, args.max_pages_cap)
        print(f"Total entries fetched: {len(results)}")
        with open(output_file, "w") as f:
            json.dump(results, f, indent=4)
        print(f"Data saved to {output_file}")
    except Exception as e:
        tmp_fd, tmp_path = tempfile.mkstemp(prefix="pnr_partial_", suffix=".json")
        with open(tmp_path, "w") as tf:
            json.dump(results, tf, indent=4)
        print(f"Error occurred: {e}\nPartial data saved to {tmp_path}")
        raise