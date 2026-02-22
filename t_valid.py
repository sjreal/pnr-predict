import requests
from bs4 import BeautifulSoup
import re
import argparse
import json
import sys

def parse_args():
    parser = argparse.ArgumentParser(
        description="Detect valid 't' ranges with adaptive search and linear probes"
    )
    parser.add_argument('--t-start', type=int, required=True,
                        help="Starting t value (inclusive)")
    parser.add_argument('--t-end', type=int, required=True,
                        help="Ending t value (inclusive)")
    parser.add_argument('--output', type=str, default=None,
                        help="Output JSON filename (defaults to ranges_<start>_<end>.json)")
    return parser.parse_args()

def is_valid_t(t, cache):
    """
    Check if the page at indiarailinfo.com/pnr?t=<t> contains any <div id='P-...'> tags.
    Uses cache to avoid duplicate requests.
    """
    if t in cache:
        return cache[t]
    url = f"https://indiarailinfo.com/pnr?t={t}"
    try:
        resp = requests.get(url, timeout=10)
        content = resp.text
    except Exception as e:
        print(f"Error fetching t={t}: {e}", file=sys.stderr)
        cache[t] = False
        return False
    soup = BeautifulSoup(content, 'html.parser')
    found = soup.find_all('div', id=re.compile(r"^P-"))
    valid = bool(found)
    cache[t] = valid
    print(f"Checked t={t}: {'Valid' if valid else 'Invalid'}")
    return valid

def find_range_around(seed, t_start, t_end, cache):
    """
    Given a valid seed 't', expand outwards exponentially to find the contiguous valid range,
    then use binary search to find the exact boundaries.
    """
    # Expand left from seed
    left = seed
    step = 1
    while True:
        test = left - step
        if test < t_start or not is_valid_t(test, cache):
            break
        left = test
        step *= 2
    low = max(t_start, left - step + 1)
    high = left
    left_boundary = left
    while low <= high:
        mid = (low + high) // 2
        if is_valid_t(mid, cache):
            left_boundary = mid
            high = mid - 1
        else:
            low = mid + 1

    # Expand right from seed
    right = seed
    step = 1
    while True:
        test = right + step
        if test > t_end or not is_valid_t(test, cache):
            break
        right = test
        step *= 2
    low = right
    high = min(t_end, right + step - 1)
    right_boundary = right
    while low <= high:
        mid = (low + high) // 2
        if is_valid_t(mid, cache):
            right_boundary = mid
            low = mid + 1
        else:
            high = mid - 1

    return left_boundary, right_boundary

def main():
    args = parse_args()
    t_start = args.t_start
    t_end = args.t_end
    output_file = args.output or f"ranges_{t_start}_{t_end}.json"
    cache = {}
    ranges = []

    # Initial seed at t_start
    if is_valid_t(t_start, cache):
        l, r = find_range_around(t_start, t_start, t_end, cache)
        ranges.append((l, r))
        print(f"Found valid range: {l} to {r}")

    # Low-frequency probes every 250
    for t in range(t_start, t_end + 1, 100):
        print(f"Low-frequency probe at t={t}")
        if t in cache:
            valid = cache[t]
        else:
            valid = is_valid_t(t, cache)
        if valid:
            # Skip if already in an existing range
            if any(start <= t <= end for start, end in ranges):
                print(f"  t={t} already covered by existing range")
                continue
            l, r = find_range_around(t, t_start, t_end, cache)
            ranges.append((l, r))
            print(f"Found valid range (probe seed): {l} to {r}")

    # Optional check at t_end if not yet checked
    if t_end not in cache:
        print(f"Checking boundary t_end={t_end}")
        if is_valid_t(t_end, cache):
            if not any(start <= t_end <= end for start, end in ranges):
                l, r = find_range_around(t_end, t_start, t_end, cache)
                ranges.append((l, r))
                print(f"Found valid range at end: {l} to {r}")

    # Merge overlapping/adjacent ranges
    ranges.sort()
    merged = []
    for start, end in ranges:
        if not merged or start > merged[-1][1] + 1:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)

    # Print final ranges
    print("\nAll valid ranges found:")
    for start, end in merged:
        print(f"- {start} to {end}")

    # Write output JSON
    output_data = [{"start": start, "end": end} for start, end in merged]
    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)
    print(f"\nRanges written to {output_file}")

if __name__ == "__main__":
    main()
