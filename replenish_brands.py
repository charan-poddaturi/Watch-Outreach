import csv
import os
import re
import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

CSV_FILE = "brands_enriched.csv"
SENT_LOG = "sent_log.txt"
MIN_BUFFER = 20        # Trigger refill when unsent brands drop below this
BATCH_ADD = 30         # Max new brands to scrape per refill (keeps Action fast)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
}
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
IGNORE_DOMAINS = ("sentry.io", "wixpress.com", "shopify.com", "example.com", "klaviyo.com")
IGNORE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".css", ".js")

# Expandable pool of heritage, luxury, and independent watch brands
BRAND_POOL = [
    # Big Heritage & Entry-Luxury Brands
    ("Tissot", "Switzerland", "tissotwatches.com", ""),
    ("Hamilton", "Switzerland", "hamiltonwatch.com", ""),
    ("Longines", "Switzerland", "longines.com", ""),
    ("Oris", "Switzerland", "oris.ch", ""),
    ("Nomos Glashütte", "Germany", "nomos-glashuette.com", ""),
    ("Sinn Spezialuhren", "Germany", "sinn.de", ""),
    ("Junghans", "Germany", "junghans.de", ""),
    ("Seiko", "Japan", "seikowatches.com", ""),
    ("Citizen", "Japan", "citizenwatch-global.com", ""),
    ("Orient Watch", "Japan", "orient-watch.com", ""),
    ("Mido", "Switzerland", "midowatches.com", ""),
    ("Certina", "Switzerland", "certina.com", ""),
    ("Rado", "Switzerland", "rado.com", ""),
    ("Frederique Constant", "Switzerland", "frederiqueconstant.com", ""),
    ("Maurice Lacroix", "Switzerland", "mauricelacroix.com", ""),
    ("Baume & Mercier", "Switzerland", "baume-et-mercier.com", ""),
    ("Doxa", "Switzerland", "doxawatches.com", ""),
    ("Bell & Ross", "France", "bellross.com", ""),
    ("Titoni", "Switzerland", "titoni.ch", ""),

    # Luxury & Ultra-Luxury Brands
    ("Tudor", "Switzerland", "tudorwatch.com", ""),
    ("Omega", "Switzerland", "omegawatches.com", ""),
    ("TAG Heuer", "Switzerland", "tagheuer.com", ""),
    ("Breitling", "Switzerland", "breitling.com", ""),
    ("IWC Schaffhausen", "Switzerland", "iwc.com", ""),
    ("Zenith", "Switzerland", "zenith-watches.com", ""),
    ("Jaeger-LeCoultre", "Switzerland", "jaeger-lecoultre.com", ""),
    ("Panerai", "Italy", "panerai.com", ""),
    ("Hublot", "Switzerland", "hublot.com", ""),
    ("Blancpain", "Switzerland", "blancpain.com", ""),
    ("Breguet", "Switzerland", "breguet.com", ""),
    ("Chopard", "Switzerland", "chopard.com", ""),
    ("Girard-Perregaux", "Switzerland", "girard-perregaux.com", ""),
    ("Ulysse Nardin", "Switzerland", "ulysse-nardin.com", ""),
    ("Glashütte Original", "Germany", "glashuette-original.com", ""),
    ("A. Lange & Söhne", "Germany", "alange-soehne.com", ""),
    ("Vacheron Constantin", "Switzerland", "vacheron-constantin.com", ""),
    ("Audemars Piguet", "Switzerland", "audemarspiguet.com", ""),
    ("Patek Philippe", "Switzerland", "patek.com", ""),
    ("H. Moser & Cie", "Switzerland", "h-moser.com", "Edouard"),
    ("MB&F", "Switzerland", "mbandf.com", "Max"),
    ("F.P. Journe", "Switzerland", "fpjourne.com", ""),
    ("Richard Mille", "Switzerland", "richardmille.com", ""),

    # Microbrands & Independents
    ("Baltic", "France", "baltic-watches.com", "Etienne"),
    ("Nodus", "USA", "noduswatches.com", "Wesley"),
    ("Halios", "Canada", "halioswatches.com", "Jason"),
    ("Studio Underd0g", "United Kingdom", "underd0g.com", "Richard"),
    ("Christopher Ward", "United Kingdom", "christopherward.com", "Mike"),
    ("Serica", "France", "serica-watches.com", "Jérôme"),
    ("Unimatic", "Italy", "unimaticwatches.com", "Giovanni"),
    ("Venezianico", "Italy", "venezianico.com", "Alberto"),
    ("Formex", "Switzerland", "formexwatch.com", "Raphael"),
    ("Nivada Grenchen", "Switzerland", "nivadagrenchenofficial.com", "Guillaume"),
    ("Yema", "France", "yema.com", ""),
    ("Charlie Paris", "France", "charlie-paris.com", "Adrien"),
    ("Lip", "France", "lip.fr", ""),
    ("Vario", "Singapore", "vario.sg", "Ivan"),
    ("Boldr Supply Co", "Singapore", "boldrsupply.co", "Leon"),
    ("Namica", "Japan", "namicawatches.com", ""),
    ("Kuoe Kyoto", "Japan", "kuoe-en.com", "Kenji"),
    ("Knot", "Japan", "en.knot-designs.com", ""),
    ("Weiss Watch Company", "USA", "weisswatchcompany.com", "Cameron"),
    ("Astor+Banks", "USA", "astorandbanks.com", "Andrew"),
    ("Jack Mason", "USA", "jackmasonbrand.com", "Peter"),
    ("DuFrane Watches", "USA", "dufranewatches.com", "Steven"),
    ("NTH Watches", "USA", "nthwatches.com", ""),
    ("Raven Watches", "USA", "ravenwatches.com", "Steve"),
    ("Scurfa Watches", "United Kingdom", "scurfawatches.com", "Paul"),
    ("Clemence Watches", "United Kingdom", "clemencewatches.com", "Tom"),
    ("Fears Watches", "United Kingdom", "fearswatches.com", "Nicholas"),
    ("Mr Jones Watches", "United Kingdom", "mrjoneswatches.com", "Crispin"),
    ("Paulin Watches", "Scotland, UK", "paulinwatches.com", ""),
    ("Laco", "Germany", "laco.de", ""),
    ("Stowa", "Germany", "stowa.de", ""),
    ("Damasko", "Germany", "damasko-watches.com", ""),
    ("Circula", "Germany", "circulawatches.com", "Cornelius"),
    ("Sternglas", "Germany", "sternglas.com", "Dustin"),
    ("Hanhart", "Germany", "hanhart.com", ""),
    ("Havaan Tuvali", "Taiwan", "havaantuvali.com", "Eric"),
    ("second/hour", "Australia", "secondhour.com.au", "Peter"),
    ("Bausele", "Australia", "bausele.com", "Christophe"),
    ("Erebus Watches", "Australia", "erebuswatches.com", "Jody"),
    ("Jaipur Watch Company", "India", "jaipurwatches.com", "Gaurav"),
    ("HMT Watches", "India", "hmtwatches.in", ""),
    ("Boderry", "China", "boderry.com", ""),
    ("San Martin", "China", "sanmartin-watch.com", ""),
]


def load_set(path: str) -> set[str]:
    if not os.path.exists(path):
        return set()
    with open(path, "r", encoding="utf-8") as f:
        return {line.strip().lower() for line in f if line.strip()}


def clean_emails(raw_emails: list[str]) -> list[str]:
    valid = []
    for e in raw_emails:
        e_low = e.lower().strip(".")
        if any(e_low.endswith(ext) for ext in IGNORE_EXTS):
            continue
        if any(dom in e_low for dom in IGNORE_DOMAINS):
            continue
        if "noreply" in e_low or "no-reply" in e_low:
            continue
        if e_low not in valid:
            valid.append(e_low)
    priority = ("founder", "hello", "press", "pr@", "media", "info", "contact", "support")
    valid.sort(key=lambda x: next((i for i, p in enumerate(priority) if p in x), 99))
    return valid


def fetch_soup(url: str, timeout: int = 10) -> BeautifulSoup | None:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        if resp.status_code == 200 and "text/html" in resp.headers.get("Content-Type", ""):
            return BeautifulSoup(resp.text, "html.parser")
    except requests.RequestException:
        pass
    return None


def scrape_site(website: str) -> tuple[str, str]:
    url = website if website.startswith("http") else f"https://{website}"
    soup = fetch_soup(url)
    if not soup:
        return "", ""

    meta = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
    blurb = meta.get("content", "").strip() if meta and meta.get("content") else ""

    found = EMAIL_REGEX.findall(soup.get_text(" "))
    for a in soup.select("a[href^='mailto:']"):
        found.append(a["href"].replace("mailto:", "").split("?")[0])

    base_domain = urlparse(url).netloc
    subpages = set()
    for a in soup.find_all("a", href=True):
        if any(k in a["href"].lower() for k in ("contact", "about", "press")):
            full = urljoin(url, a["href"])
            if urlparse(full).netloc == base_domain:
                subpages.add(full)

    for sub_url in list(subpages)[:2]:
        sub_soup = fetch_soup(sub_url)
        if not sub_soup:
            continue
        found.extend(EMAIL_REGEX.findall(sub_soup.get_text(" ")))
        for a in sub_soup.select("a[href^='mailto:']"):
            found.append(a["href"].replace("mailto:", "").split("?")[0])
        time.sleep(0.4)

    cleaned = clean_emails(found)
    blurb = blurb.replace("\n", " ").strip()[:280]
    if not blurb or "cookie" in blurb.lower():
        blurb = "Mechanical watchmaking brand."
    return (cleaned[0] if cleaned else ""), blurb


def main() -> None:
    sent_emails = load_set(SENT_LOG)
    existing_rows = []
    existing_domains = set()
    existing_emails = set()

    if os.path.exists(CSV_FILE):
        with open(CSV_FILE, "r", encoding="utf-8") as f:
            existing_rows = list(csv.DictReader(f))
            for r in existing_rows:
                existing_domains.add(r["website"].lower().replace("www.", "").strip("/"))
                existing_emails.add(r["email"].lower().strip())

    unsent_count = sum(1 for r in existing_rows if r["email"].lower().strip() not in sent_emails)
    print(f"Unsent brands remaining: {unsent_count}")

    if unsent_count >= MIN_BUFFER:
        print("Buffer is healthy. No replenishment needed today.")
        return

    print("Running auto-replenishment...")
    added = 0
    new_rows = []

    for brand, country, website, founder in BRAND_POOL:
        if added >= BATCH_ADD:
            break
        dom = website.lower().replace("www.", "").strip("/")
        if dom in existing_domains:
            continue

        email, blurb = scrape_site(website)
        if email and email not in existing_emails and email not in sent_emails:
            new_rows.append({
                "brand_name": brand,
                "country": country,
                "website": website,
                "email": email,
                "brand_blurb": blurb,
                "founder_name": founder,
            })
            existing_domains.add(dom)
            existing_emails.add(email)
            added += 1
            print(f"  [ADDED {added}/{BATCH_ADD}] {brand} -> {email}")
        else:
            print(f"  [SKIP] {brand} (no new email found)")
        time.sleep(0.5)

    if new_rows:
        needs_newline = False
        if os.path.exists(CSV_FILE) and os.path.getsize(CSV_FILE) > 0:
            with open(CSV_FILE, "rb") as f:
                f.seek(-1, os.SEEK_END)
                needs_newline = f.read(1) != b"\n"

        with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
            if needs_newline:
                f.write("\n")
            writer = csv.DictWriter(
                f, fieldnames=["brand_name", "country", "website", "email", "brand_blurb", "founder_name"]
            )
            writer.writerows(new_rows)
        print(f"Appended {len(new_rows)} new brands to {CSV_FILE}.")


if __name__ == "__main__":
    main()
