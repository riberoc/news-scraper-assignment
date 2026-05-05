# Online tracking and privacy - assignment 2

Assignment for the Online Tracking and Privacy course at Radboud University. We crawled 40 news websites under three cookie consent conditions and analyzed the resulting network traffic to measure third-party tracking.

## What it does

1. **Crawl** - visits 40 news sites in three modes: accept cookies, reject cookies, or block trackers via a blocklist
2. **Record** - captures HAR files (full network logs), screen recordings (.webm), and pre/post-consent screenshots
3. **Analyze** - parses the HAR files to measure tracking across consent modes and regions

## Sites

40 news outlets across 6 countries: Netherlands, Germany, France, Italy, UK, and US.

## Crawl modes

| Mode | Behavior |
|------|----------|
| `accept` | Clicks accept buttons (250+ multilingual phrases) |
| `reject` | Clicks reject buttons, handles secondary dialogs |
| `block` | Blocks requests to Advertising, Analytics, Social, and Fingerprinting domains using the Disconnect blocklist |

## Analysis (Jupyter notebook)

- Total, third-party, and distinct domain/entity request counts per mode
- Category breakdown: Advertising, Analytics, Social, Fingerprinting
- US vs EU regional comparison
- Client-side (JavaScript) cookie detection
- Top 10 most prevalent third-party domains
- HTTP redirects across tracking entities
- First-party subdomain CNAME tracking
- `Permissions-Policy`, `Referrer-Policy`, and `Accept-CH` header analysis

## Project structure

```
crawler_src/    crawler (Playwright/Firefox)
analysis/       Jupyter notebook + utilities
crawl_data_accept/   HAR files, videos, screenshots (accept mode)
lists/          site list, accept-word dictionary, Disconnect entity data
```

## Setup

```bash
pip install -r requirements.txt
playwright install firefox
```

## Running the crawler

```bash
# Single mode
python3 crawler_src/crawl.py -m accept -l lists/site_list.csv

# All three modes sequentially
bash crawler_src/crawl.sh
```

## Running the analysis

Open `analysis/analyse.ipynb` in Jupyter.
