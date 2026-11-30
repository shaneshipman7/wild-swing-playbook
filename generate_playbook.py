import feedparser
from bs4 import BeautifulSoup
import pandas as pd
import re
from datetime import datetime
import argparse

FEED_URL = "https://wildswingtrades.blogspot.com/feeds/posts/default?alt=rss&max-results=40"
LOOKBACK_DAYS = 21

SKIP = {
    "TICKER", "COMPANY", "NOTES", "ENTRY", "STOP", "TARGET", "LEVEL",
    "METRIC", "SECTOR", "RISK", "REWARD", "PROBABILITY", "CONVICTION",
    "DATE", "STATUS", "LINK", "TITLE", "NAME", "SYMBOL", "PRICE",
    "RETURN", "LOSS", "NOTES", "CHART", "FORCES", "ILLUSTRATIVE"
}

def extract_levels_from_tables(soup):
    levels = {}
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue

        ticker = None
        prev = table.find_previous(["h1", "h2", "h3", "h4"])
        if prev:
            m = re.search(r'\b([A-Z]{2,6})\b', prev.get_text())
            if m and m.group(1) not in SKIP:
                ticker = m.group(1)
        if not ticker:
            continue

        data = {
            "Entry": "", "Stop_Loss": "", "Target_1": "", "Target_2": "",
            "Entry_Pct": "", "Stop_Pct": "", "T1_Pct": "", "T2_Pct": ""
        }

        for row in rows[1:]:
            cells = [c.get_text(strip=True) for c in row.find_all(["td", "th"])]
            if len(cells) < 2:
                continue
            label = cells[0].lower()
            price = cells[1].replace(",", "").replace("$", "")
            pct = cells[2].strip() if len(cells) > 2 else ""

            if "entry" in label:
                data["Entry"] = price
                data["Entry_Pct"] = pct
            elif "stop" in label:
                data["Stop_Loss"] = price
                data["Stop_Pct"] = pct
            elif "target 1" in label or (label == "target" and not data["Target_1"]):
                data["Target_1"] = price
                data["T1_Pct"] = pct
            elif "target 2" in label:
                data["Target_2"] = price
                data["T2_Pct"] = pct

        if data["Entry"] or data["Stop_Loss"] or data["Target_1"]:
            levels[ticker] = data
    return levels

def extract_tickers_simple(soup):
    tickers = []
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all(["td", "th"])
            if not cells:
                continue
            text = cells[0].get_text(strip=True).upper()
            if re.fullmatch(r'[A-Z]{1,6}', text) and text not in SKIP:
                tickers.append(text)
    return list(dict.fromkeys(tickers))

def generate_playbook(debug=False):
    print("Fetching blog feed...")
    feed = feedparser.parse(FEED_URL)
    all_records = []
    now = datetime.now()

    for entry in feed.entries:
        try:
            pub_date = datetime(*entry.published_parsed[:6])
            if (now - pub_date).days > LOOKBACK_DAYS:
                continue

            title = entry.title
            link = entry.link
            content = entry.get("description", "") or entry.get("summary", "")
            soup = BeautifulSoup(content, "lxml")

            level_map = extract_levels_from_tables(soup)
            tickers = list(level_map.keys()) or extract_tickers_simple(soup)

            if not tickers:
                continue

            if debug:
                print(f"  {title[:50]} → {len(tickers)} names, {len(level_map)} with levels")

            for ticker in tickers:
                d = level_map.get(ticker, {})
                all_records.append({
                    "Date": pub_date.strftime("%Y-%m-%d"),
                    "Ticker": ticker,
                    "Title": title,
                    "Entry": d.get("Entry", ""),
                    "Stop_Loss": d.get("Stop_Loss", ""),
                    "Target_1": d.get("Target_1", ""),
                    "Target_2": d.get("Target_2", ""),
                    "Entry_Pct": d.get("Entry_Pct", ""),
                    "Stop_Pct": d.get("Stop_Pct", ""),
                    "T1_Pct": d.get("T1_Pct", ""),
                    "T2_Pct": d.get("T2_Pct", ""),
                    "Link": link,
                    "Status": "TRACKING",
                    "Generated_At": now.strftime("%Y-%m-%d %H:%M")
                })
        except Exception as e:
            if debug:
                print("Error:", e)

    if not all_records:
        print("No records extracted.")
        return

    df = pd.DataFrame(all_records)
    df = df.sort_values("Date", ascending=False).drop_duplicates("Ticker", keep="first")
    filename = f"Master_Playbook_Database_{now.strftime('%Y-%m-%d')}.csv"
    df.to_csv(filename, index=False)
    print(f"Generated {filename} with {len(df)} tickers.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    generate_playbook(debug=args.debug)