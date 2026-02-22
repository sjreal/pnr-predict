import csv
import time
import sys
from urllib.parse import urlparse, parse_qs

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import SeleniumAdblock

# --- Configuration ---
INPUT_TEMP_CSV = "train_t_params_4.csv"
OUTPUT_CSV     = "train_t_params_5.csv"
FALLBACK_TEMP  = "train_t_params_partial_5.csv"  # where to save on fatal error
PNR_URL        = "https://indiarailinfo.com/pnr"
ADV_SEARCH_TXT = "Advanced Search"

# --- Selenium + AdBlock setup ---
adblock = SeleniumAdblock.SeleniumAdblock()
options = adblock._startAdBlock()
driver = webdriver.Chrome(options=options)
wait = WebDriverWait(driver, 20)

def write_results(path, rows):
    """Write the list of (train, t_param) tuples to CSV."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["train_number", "t_param"])
        writer.writerows(rows)

# 1) Load existing temp CSV (train, old_t)
all_rows = []
zero_trains = []
with open(INPUT_TEMP_CSV, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        train = r["train_number"].strip()
        old_t = r["t_param"].strip()
        all_rows.append({"train": train, "t": old_t})
        if old_t == "0":
            zero_trains.append(train)

# If no zeros, just copy to final
if not zero_trains:
    final = [(r["train"], r["t"]) for r in all_rows]
    write_results(OUTPUT_CSV, final)
    print(f"No t=0 entries. Wrote {OUTPUT_CSV}.")
    sys.exit(0)

updated_map = {}

try:
    # 2) Open PNR advanced search
    driver.get(PNR_URL)
    adv = wait.until(EC.element_to_be_clickable((By.LINK_TEXT, ADV_SEARCH_TXT)))
    driver.execute_script("arguments[0].removeAttribute('target')", adv)
    driver.execute_script("arguments[0].click();", adv)
    wait.until(EC.presence_of_element_located((By.ID, "TrainIDBox")))

    # 3) Re-query only zero_t trains
    for train in zero_trains:
        try:
            box = wait.until(EC.element_to_be_clickable((By.ID, "TrainIDBox")))
            box.clear()
            box.send_keys(train)
            time.sleep(0.5)
            box.send_keys(Keys.DOWN, Keys.ENTER)

            # click submit (with fallbacks)
            try:
                btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".stntrnbtnboth")))
            except:
                try:
                    btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".stntrnbtn")))
                except:
                    btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "input[type='submit']")))
            btn.click()

            # extract new t
            wait.until(lambda d: "t=" in d.current_url)
            qp = parse_qs(urlparse(driver.current_url).query)
            t_new = qp.get("t", ["0"])[0] or "0"
            updated_map[train] = t_new
            print(f"[OK] {train} → new t={t_new}")

        except Exception as e:
            print(f"[ERROR] {train} lookup failed: {e}")
            updated_map[train] = "0"

        finally:
            # reset form
            adv = wait.until(EC.element_to_be_clickable((By.LINK_TEXT, ADV_SEARCH_TXT)))
            driver.execute_script("arguments[0].removeAttribute('target')", adv)
            driver.execute_script("arguments[0].click();", adv)
            wait.until(EC.presence_of_element_located((By.ID, "TrainIDBox")))

    # 4) Merge results and write final CSV
    final_rows = []
    for r in all_rows:
        train = r["train"]
        final_t = updated_map.get(train, r["t"])
        final_rows.append((train, final_t))
    write_results(OUTPUT_CSV, final_rows)
    print(f"Done — wrote {OUTPUT_CSV} with updated t_params.")

except Exception as fatal:
    # Fatal error: write partial results to fallback temp CSV
    print(f"[FATAL] {fatal}", file=sys.stderr)
    partial = []
    for r in all_rows:
        train = r["train"]
        t_val = updated_map.get(train, r["t"])
        partial.append((train, t_val))
    write_results(FALLBACK_TEMP, partial)
    print(f"Partial results saved to {FALLBACK_TEMP}", file=sys.stderr)
    sys.exit(1)

finally:
    driver.quit()
