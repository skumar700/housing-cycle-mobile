"""
Functions that download each metric for the dashboard.

Every function returns a pandas DataFrame with a "date" column plus value column(s).
No API keys are needed: FRED offers free CSV downloads and SEC EDGAR offers free JSON.
"""

import hashlib
import html
import json
import re
import time
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

START_DATE = "2015-01-01"
DATA_DIR = Path(__file__).parent / "data"

# SEC asks automated visitors to identify themselves in the User-Agent.
# A generic project name is used so no personal information is stored in the code.
SEC_HEADERS = {"User-Agent": "housing-macro-dashboard research-tool"}
HOME_DEPOT_CIK = "0000354950"
LOWES_CIK = "0000060667"


def _archive_headers() -> dict:
    """The SEC document archive (www.sec.gov/Archives) also requires a contact email.
    It is read from the private .env file (never uploaded) as SEC_CONTACT_EMAIL=..."""
    env = Path(__file__).parent / ".env"
    email = ""
    if env.exists():
        for line in env.read_text().splitlines():
            if line.strip().startswith("SEC_CONTACT_EMAIL="):
                email = line.split("=", 1)[1].strip().strip('"')
    if not email:
        raise RuntimeError("Add SEC_CONTACT_EMAIL=you@example.com to the .env file to download SEC filings.")
    return {"User-Agent": f"housing-macro-dashboard {email}"}


# ---------------------------------------------------------------------------
# FRED (Federal Reserve Bank of St. Louis) - free CSV download, no key needed
# ---------------------------------------------------------------------------
def fred_series(series_id: str, start: str = "2014-01-01") -> pd.DataFrame:
    """Download one FRED series as a DataFrame with columns: date, value."""
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start}"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    df = pd.read_csv(StringIO(resp.text))
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")  # FRED uses "." for missing
    return df.dropna()


# ---------------------------------------------------------------------------
# Metric 1: Interest rates
# ---------------------------------------------------------------------------
def interest_rates() -> pd.DataFrame:
    """30-yr mortgage rate (weekly), 10-yr Treasury and Fed Funds (monthly)."""
    series = {
        "30-Year Mortgage Rate": "MORTGAGE30US",  # Freddie Mac weekly survey
        "10-Year Treasury": "GS10",               # monthly average
        "Fed Funds Rate": "FEDFUNDS",             # monthly average
    }
    frames = []
    for name, sid in series.items():
        df = fred_series(sid, START_DATE)
        df["series"] = name
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Metric 2: Housing turnover (Home Depot definition)
# ---------------------------------------------------------------------------
# From Home Depot's Dec 2025 Investor & Analyst Conference (slide 63):
#   "Total housing turnover equals SAAR SF existing home and SF new home sales
#    over all total housing stock."
# HD's slide showed 2.9% latest vs a 50-year average of 4.4%.
#
# Pieces:
#   SF new home sales (SAAR, thousands)   -> FRED HSN1F (Census)
#   SF existing home sales (SAAR, units)  -> FRED EXSFHSUSM495S (NAR)
#        NOTE: NAR licensing means FRED only shares the most recent ~12 months.
#        Older months are read from data/existing_sf_sales_history.csv.
#   Total housing stock (thousands)       -> FRED ETOTALUSQ176N (Census, quarterly)
HISTORY_FILE = DATA_DIR / "existing_sf_sales_history.csv"


def existing_sf_sales() -> pd.DataFrame:
    """Single-family existing home sales (SAAR, units): saved history + latest FRED data."""
    recent = fred_series("EXSFHSUSM495S")
    if HISTORY_FILE.exists():
        hist = pd.read_csv(HISTORY_FILE, parse_dates=["date"])
        combined = pd.concat([hist, recent]).drop_duplicates("date", keep="last")
    else:
        combined = recent
    return combined.sort_values("date").reset_index(drop=True)


def save_existing_sales_history() -> int:
    """Append the latest FRED months to the local history file so history builds up.
    Run this locally (python data_sources.py) at least once a year."""
    df = existing_sf_sales()
    DATA_DIR.mkdir(exist_ok=True)
    df.to_csv(HISTORY_FILE, index=False, date_format="%Y-%m-%d")
    return len(df)


def housing_turnover() -> pd.DataFrame:
    new = fred_series("HSN1F").rename(columns={"value": "new_sf_sales"})
    new["new_sf_sales"] *= 1000  # thousands -> units
    existing = existing_sf_sales().rename(columns={"value": "existing_sf_sales"})
    stock = fred_series("ETOTALUSQ176N").rename(columns={"value": "housing_stock"})
    stock["housing_stock"] *= 1000  # thousands -> units

    df = new.merge(existing, on="date", how="inner").sort_values("date")
    # Housing stock is quarterly; carry the latest quarter forward to each month.
    df = pd.merge_asof(df, stock.sort_values("date"), on="date", direction="backward")
    df["turnover_pct"] = (df["new_sf_sales"] + df["existing_sf_sales"]) / df["housing_stock"] * 100
    return df[df["date"] >= START_DATE].dropna().reset_index(drop=True)


# ---------------------------------------------------------------------------
# Metric 5: Home Depot gross margin (SEC EDGAR XBRL data)
# ---------------------------------------------------------------------------
REVENUE_TAGS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "Revenues"]


def _quarterly_values(facts: dict, tags: list[str]) -> pd.Series:
    """Build a series of single-quarter values (indexed by quarter end date).
    10-Qs report quarters directly; Q4 is computed as full year minus Q1-Q3."""
    rows = []
    for tag in tags:
        if tag in facts:
            rows += facts[tag]["units"]["USD"]
    df = pd.DataFrame(rows)[["start", "end", "val", "filed"]]
    df["start"] = pd.to_datetime(df["start"])
    df["end"] = pd.to_datetime(df["end"])
    df = df.sort_values("filed").drop_duplicates(["start", "end"], keep="last")
    df["days"] = (df["end"] - df["start"]).dt.days

    quarters = df[df["days"].between(80, 100)].set_index("end")["val"]
    for _, fy in df[df["days"].between(350, 380)].iterrows():
        if fy["end"] in quarters.index:
            continue
        inside = quarters[(quarters.index > fy["start"]) & (quarters.index < fy["end"])]
        if len(inside) == 3:
            quarters.loc[fy["end"]] = fy["val"] - inside.sum()
    return quarters.sort_index()


def home_depot_gross_margin() -> pd.DataFrame:
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{HOME_DEPOT_CIK}.json"
    resp = requests.get(url, headers=SEC_HEADERS, timeout=20)
    resp.raise_for_status()
    facts = resp.json()["facts"]["us-gaap"]

    gross_profit = _quarterly_values(facts, ["GrossProfit"])
    revenue = _quarterly_values(facts, REVENUE_TAGS)
    df = pd.DataFrame({"gross_profit": gross_profit, "revenue": revenue}).dropna()
    df["gross_margin_pct"] = df["gross_profit"] / df["revenue"] * 100
    df.index.name = "date"
    df = df.reset_index()
    return df[df["date"] >= START_DATE].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Metric 4: Home Depot comparable sales (from earnings press releases on SEC)
# ---------------------------------------------------------------------------
# Each quarter Home Depot files its earnings press release with the SEC as an
# 8-K (Item 2.02) with the release attached as Exhibit 99.1. We read the
# headline sentence, e.g. "Comparable sales for the second quarter of fiscal
# 2026 increased 1.7%". Downloading ~50 releases is slow, so this runs from
# the update script and saves to data/hd_comparable_sales.csv.
COMPS_FILE = DATA_DIR / "hd_comparable_sales.csv"
QUARTER_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4}
COMPS_PATTERN = re.compile(
    r"[Cc]omparable(?: store)? sales for the (first|second|third|fourth) quarter"
    r"(?: of)?(?: fiscal)?(?: year)? ?(\d{4})?,? (?:were )?(increased|decreased|rose|declined|were up|were down|were positive|were negative)"
    r" ([\d.]+) ?(?:%|percent)"
)


# Filed documents never change, so each one is saved after its first download
# (in .sec_cache/, which is not uploaded). Later updates only fetch new filings.
SEC_CACHE = Path(__file__).parent / ".sec_cache"


class _Cached:
    def __init__(self, text: str):
        self.text = text

    def json(self):
        return json.loads(self.text)


def _sec_get(url: str):
    archive = "www.sec.gov/Archives" in url
    cache_file = SEC_CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".txt")
    if archive and cache_file.exists():
        return _Cached(cache_file.read_text(encoding="utf-8"))
    headers = _archive_headers() if archive else SEC_HEADERS
    for attempt in range(4):
        time.sleep(0.15 + attempt * 2)  # SEC allows max 10 requests/second; wait longer after a failure
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            resp.raise_for_status()
            break
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError):
            # SEC servers occasionally drop connections or return a false "404"; try again.
            if attempt == 3:
                raise
    if archive:
        SEC_CACHE.mkdir(exist_ok=True)
        cache_file.write_text(resp.text, encoding="utf-8")
    return resp


def _earnings_filings(since: str = "2015-01-01", cik: str = HOME_DEPOT_CIK) -> list[dict]:
    """All 8-K filings with Item 2.02 (results of operations) for one company."""
    base = "https://data.sec.gov/submissions/"
    subs = _sec_get(f"{base}CIK{cik}.json").json()
    blocks = [subs["filings"]["recent"]]
    blocks += [_sec_get(base + f["name"]).json() for f in subs["filings"].get("files", [])]
    out = []
    for b in blocks:
        for i, form in enumerate(b["form"]):
            if form == "8-K" and "2.02" in b["items"][i] and b["filingDate"][i] >= since:
                out.append({"filed": b["filingDate"][i], "accession": b["accessionNumber"][i]})
    return sorted(out, key=lambda x: x["filed"])


def _press_release_text(accession: str, cik: str = HOME_DEPOT_CIK) -> str:
    folder = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"
    items = _sec_get(folder + "index.json").json()["directory"]["item"]
    names = [x["name"] for x in items if x["name"].lower().endswith(".htm")]
    exhibit = next((n for n in names if re.search(r"ex(hibit)?[-_ x]*99", n, re.I)), None)
    if exhibit is None:
        return ""
    raw = _sec_get(folder + exhibit).text
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return re.sub(r"\s+", " ", text)


def update_comparable_sales() -> pd.DataFrame:
    """Download every earnings release since 2015 and extract the comps headline."""
    rows = []
    for f in _earnings_filings():
        text = _press_release_text(f["accession"])
        m = COMPS_PATTERN.search(text)
        if not m:
            print(f"  ! no comps sentence found in filing {f['filed']}")
            continue
        quarter = QUARTER_WORDS[m.group(1)]
        pct = float(m.group(4).rstrip("."))
        if m.group(3) in ("decreased", "declined", "were down", "were negative"):
            pct = -pct
        fy = int(m.group(2)) if m.group(2) else None
        rows.append({"filed": f["filed"], "fiscal_year": fy, "quarter": quarter, "comparable_sales_pct": pct})
    df = pd.DataFrame(rows)
    # If a release didn't state the year, infer it: Q4 is reported in the next calendar year.
    filed_year = pd.to_datetime(df["filed"]).dt.year
    df["fiscal_year"] = df["fiscal_year"].fillna(filed_year - (df["quarter"] == 4).astype(int)).astype(int)
    df["label"] = "Q" + df["quarter"].astype(str) + " FY" + df["fiscal_year"].astype(str)
    DATA_DIR.mkdir(exist_ok=True)
    df.to_csv(COMPS_FILE, index=False)
    return df


def home_depot_comparable_sales() -> pd.DataFrame:
    df = pd.read_csv(COMPS_FILE, parse_dates=["filed"])
    return df.sort_values("filed").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Metric 3: Big-ticket transactions (over $1,000)
# ---------------------------------------------------------------------------
# Home Depot only mentions this on its quarterly earnings call (not in the
# press release), as the % change in comparable transactions over $1,000.
# Collected by hand into data/hd_big_ticket.csv.
BIG_TICKET_FILE = DATA_DIR / "hd_big_ticket.csv"


def home_depot_big_ticket() -> pd.DataFrame:
    df = pd.read_csv(BIG_TICKET_FILE)
    df["label"] = "Q" + df["quarter"].astype(str) + " FY" + df["fiscal_year"].astype(str)
    return df.sort_values(["fiscal_year", "quarter"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Tab 2: Home Depot vs. Lowe's - comps, customer transactions, average ticket
# ---------------------------------------------------------------------------
# Home Depot: all three come from its earnings press releases (8-K).
# Lowe's: comps from its press releases; transactions and ticket from the
#   "Other Metrics" table in its 10-Q / 10-K. Lowe's Q4 is only in the annual
#   10-K, so Q4 = full year minus the first nine months.
# Both companies' transaction counts cover retail stores only (no SRS / HD Supply
# for Home Depot; Lowe's describes them as "retail locations").
# Saved to data/retail_metrics.csv by update_retail_metrics() (needs .env email).
RETAIL_FILE = DATA_DIR / "retail_metrics.csv"

HD_TXN = re.compile(r"(?:Number of )?Customer Transactions(?: \(in millions\))?(?: \(\d\))? ([\d,]+\.\d) ([\d,]+\.\d)", re.I)
HD_TICKET = re.compile(r"Average Ticket(?: \(actual\))?(?: \(\d\))? \$ ([\d.,]+) \$ ([\d.,]+)", re.I)
LOW_COMPS = re.compile(r"[Cc]omparable sales(?: \d)? (?:for the (?:fourth |third |second |first )?quarter )?"
                       r"(increased|decreased|declined|rose)(?: by)? ([\d.]+) ?(?:%|percent)")

# Quarters that were 14 weeks long (or compare against one), and other one-offs.
# Year-over-year transaction changes in these quarters are distorted.
RETAIL_NOTES = {
    ("Home Depot", 2018, 4): "14-week quarter",
    ("Home Depot", 2019, 4): "Compared with a 14-week quarter",
    ("Home Depot", 2024, 4): "14-week quarter",
    ("Home Depot", 2025, 4): "Compared with a 14-week quarter",
    ("Lowe's", 2017, 4): "14-week quarter",
    ("Lowe's", 2018, 4): "Compared with a 14-week quarter",
    ("Lowe's", 2022, 4): "14-week quarter",
    ("Lowe's", 2023, 4): "Compared with a 14-week quarter; Canadian stores sold",
    ("Lowe's", 2023, 1): "Canadian stores sold in Feb 2023",
    ("Lowe's", 2023, 2): "Canadian stores sold in Feb 2023",
    ("Lowe's", 2023, 3): "Canadian stores sold in Feb 2023",
    ("Lowe's", 2025, 1): "Lowe's stopped counting order changes as transactions (prior year restated)",
}


def _fiscal_quarter(period_end: str) -> tuple[int, int]:
    """Both retailers' fiscal years start in early February and are named for the
    calendar year they start in. A quarter ending Oct/Nov 2026 = Q3 FY2026."""
    d = pd.Timestamp(period_end)
    q = {1: 4, 2: 4, 3: 4, 4: 1, 5: 1, 6: 1, 7: 2, 8: 2, 9: 2, 10: 3, 11: 3, 12: 3}[d.month]
    return (d.year - 1 if q == 4 else d.year), q


def _release_quarter(filed: str) -> tuple[int, int]:
    """Fiscal quarter reported by an earnings release, from its filing date
    (Q4 results come out in Feb/Mar of the next calendar year)."""
    d = pd.Timestamp(filed)
    return _fiscal_quarter((d - pd.DateOffset(days=25)).strftime("%Y-%m-%d"))


def _last_numbers(segment: str, n: int) -> list[float]:
    """The last n numbers in a stretch of table text (skips footnote markers before them)."""
    nums = re.findall(r"\d[\d,]*\.?\d*", segment)
    return [float(x.replace(",", "")) for x in nums[-n:]]


def _home_depot_rows() -> list[dict]:
    rows = []
    for f in _earnings_filings(cik=HOME_DEPOT_CIK):
        text = _press_release_text(f["accession"], HOME_DEPOT_CIK)
        fy, q = _release_quarter(f["filed"])
        row = {"company": "Home Depot", "fiscal_year": fy, "quarter": q, "filed": f["filed"]}
        if m := COMPS_PATTERN.search(text):
            pct = float(m.group(4).rstrip("."))
            row["comp_pct"] = -pct if m.group(3) in ("decreased", "declined", "were down", "were negative") else pct
        if m := HD_TXN.search(text):
            row["transactions_m"], row["transactions_prior_m"] = (float(x.replace(",", "")) for x in m.groups())
        if m := HD_TICKET.search(text):
            row["avg_ticket"], row["avg_ticket_prior"] = (float(x.replace(",", "")) for x in m.groups())
        rows.append(row)
    return rows


def _lowes_comps() -> dict:
    out = {}
    for f in _earnings_filings(cik=LOWES_CIK):
        text = _press_release_text(f["accession"], LOWES_CIK)
        if m := LOW_COMPS.search(text):
            pct = float(m.group(2))
            out[_release_quarter(f["filed"])] = (-pct if m.group(1) in ("decreased", "declined") else pct, f["filed"])
    return out


def _lowes_reports() -> list[dict]:
    """Every Lowe's 10-Q / 10-K since 2015 with its Other Metrics numbers."""
    base = "https://data.sec.gov/submissions/"
    subs = _sec_get(f"{base}CIK{LOWES_CIK}.json").json()
    blocks = [subs["filings"]["recent"]] + [_sec_get(base + f["name"]).json() for f in subs["filings"].get("files", [])]
    out = []
    for b in blocks:
        for i, form in enumerate(b["form"]):
            if form not in ("10-Q", "10-K") or b["reportDate"][i] < "2015-01-01":
                continue
            url = (f"https://www.sec.gov/Archives/edgar/data/{int(LOWES_CIK)}/"
                   f"{b['accessionNumber'][i].replace('-', '')}/{b['primaryDocument'][i]}")
            text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", _sec_get(url).text)))
            m = re.search(r"[Cc]ustomer transactions \(in millions\)(.{0,60}?)Average ticket(.{0,80}?)At end of", text)
            if not m:
                print(f"  ! no Other Metrics table in Lowe's {form} for {b['reportDate'][i]}")
                continue
            fy, q = _fiscal_quarter(b["reportDate"][i])
            n = 3 if form == "10-K" else (2 if q == 1 else 4)
            out.append({"fy": fy, "q": q, "filed": b["filingDate"][i],
                        "txn": _last_numbers(m.group(1), n), "ticket": _last_numbers(m.group(2), n)})
    return sorted(out, key=lambda r: (r["fy"], r["q"]))


def _lowes_rows() -> list[dict]:
    comps = _lowes_comps()
    reports = {(r["fy"], r["q"]): r for r in _lowes_reports()}
    rows = []
    for (fy, q), (comp, filed) in sorted(comps.items()):
        row = {"company": "Lowe's", "fiscal_year": fy, "quarter": q, "filed": filed, "comp_pct": comp}
        r = reports.get((fy, q))
        if r and q in (1, 2, 3):
            row["transactions_m"], row["transactions_prior_m"] = r["txn"][0], r["txn"][1]
            row["avg_ticket"], row["avg_ticket_prior"] = r["ticket"][0], r["ticket"][1]
        elif r and q == 4 and (fy, 3) in reports:
            # Q4 = full year minus first nine months (Q3 10-Q year-to-date columns).
            nine = reports[(fy, 3)]
            for cur, i9 in (("", 2), ("_prior", 3)):
                fy_txn, fy_tkt = r["txn"][0 if not cur else 1], r["ticket"][0 if not cur else 1]
                q4_txn = fy_txn - nine["txn"][i9]
                row[f"transactions{cur}_m"] = q4_txn
                row[f"avg_ticket{cur}"] = round((fy_txn * fy_tkt - nine["txn"][i9] * nine["ticket"][i9]) / q4_txn, 2)
        rows.append(row)
    return rows


def update_retail_metrics() -> pd.DataFrame:
    """Download both companies' filings and save data/retail_metrics.csv.
    Also refreshes data/hd_comparable_sales.csv (page 1) from the same releases."""
    df = pd.DataFrame(_home_depot_rows() + _lowes_rows())
    df = df[df["fiscal_year"] >= 2014].copy()
    df["transactions_pct"] = (df["transactions_m"] / df["transactions_prior_m"] - 1) * 100
    df["ticket_pct"] = (df["avg_ticket"] / df["avg_ticket_prior"] - 1) * 100
    df["note"] = [RETAIL_NOTES.get((c, y, q), "") for c, y, q in zip(df["company"], df["fiscal_year"], df["quarter"])]
    df["label"] = "Q" + df["quarter"].astype(str) + " FY" + df["fiscal_year"].astype(str)
    df = df.sort_values(["company", "fiscal_year", "quarter"]).round(2)
    DATA_DIR.mkdir(exist_ok=True)
    df.to_csv(RETAIL_FILE, index=False)

    hd = df[(df["company"] == "Home Depot") & df["comp_pct"].notna()]
    hd[["filed", "fiscal_year", "quarter", "comp_pct", "label"]].rename(
        columns={"comp_pct": "comparable_sales_pct"}).to_csv(COMPS_FILE, index=False)
    return df


# Online sales growth: collected by hand into data/online_growth.csv (one row per
# company per quarter, each with its source). Home Depot Q1-Q3 come from its 10-Q;
# Q4s and all Lowe's values come from earnings releases or call transcripts.
ONLINE_FILE = DATA_DIR / "online_growth.csv"


def online_growth() -> pd.DataFrame:
    df = pd.read_csv(ONLINE_FILE)
    df["label"] = "Q" + df["quarter"].astype(str) + " FY" + df["fiscal_year"].astype(str)
    return df.sort_values(["company", "fiscal_year", "quarter"]).reset_index(drop=True)


def retail_metrics() -> pd.DataFrame:
    return pd.read_csv(RETAIL_FILE).sort_values(["company", "fiscal_year", "quarter"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Saved copies ("snapshots") used when a live source is slow or unreachable
# ---------------------------------------------------------------------------
SNAPSHOT_DIR = DATA_DIR / "snapshots"


def save_snapshot(name: str, df: pd.DataFrame) -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(SNAPSHOT_DIR / f"{name}.csv", index=False, date_format="%Y-%m-%d")


def load_snapshot(name: str) -> pd.DataFrame:
    return pd.read_csv(SNAPSHOT_DIR / f"{name}.csv", parse_dates=["date"])


if __name__ == "__main__":
    # Running "python data_sources.py" tests every source, saves sales history,
    # and refreshes the saved snapshots the dashboard falls back to.
    r = interest_rates()
    print("Rates:", r.groupby("series")["value"].last().to_dict())
    print("Existing-sales history rows saved:", save_existing_sales_history())
    t = housing_turnover()
    print(f"Turnover: {len(t)} months, latest {t.iloc[-1]['date']:%b %Y} = {t.iloc[-1]['turnover_pct']:.2f}%")
    g = home_depot_gross_margin()
    print(f"Gross margin: {len(g)} quarters, latest {g.iloc[-1]['date']:%b %Y} = {g.iloc[-1]['gross_margin_pct']:.1f}%")
    for name, df in [("rates", r), ("turnover", t), ("gross_margin", g)]:
        save_snapshot(name, df)
    print("Snapshots saved to", SNAPSHOT_DIR)
