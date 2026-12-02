# Yahoo Finance News Scraper

A Python CLI tool that scrapes Yahoo Finance news, filters by keywords,
saves results to CSV, and optionally generates an AI-powered financial
summary using Claude. 

For security reasons I have removed my Claude API key and left a placeholder.

## Usage

### Interactive mode (just double-click `scraper.bat` or run with no flags)
```
python scraper.py
```
You'll be prompted for keywords, and asked whether to generate an AI summary.

---

### Common CLI examples

```bash
# Search for Apple and NVIDIA news
python scraper.py -k "AAPL, NVDA"

# Search with AI summary
python scraper.py -k "Tesla, EV stocks" --summarize

# Save results to a custom file
python scraper.py -k "interest rates" -o fed_news.csv

# Only include articles where keywords appear in the body text
python scraper.py -k "Bitcoin" --strict

# Process up to 30 articles with a 2-second delay between requests
python scraper.py -k "S&P 500" --max 30 --delay 2

# Full example with API key inline
python scraper.py -k "MSFT, cloud computing" --summarize --api-key sk-ant-...
```

Using the `.bat` launcher (same flags work):
```
scraper.bat -k "AAPL" --summarize
```

---

## All CLI Flags

| Flag               | Short | Description                                          | Default        |
|--------------------|-------|------------------------------------------------------|----------------|
| `--keywords`       | `-k`  | Comma-separated keywords or ticker symbols           | (interactive)  |
| `--output`         | `-o`  | Output CSV filename                                  | articles.csv   |
| `--summarize`      | `-s`  | Generate Claude AI summary                           | off            |
| `--api-key`        |       | Anthropic API key                                    | env variable   |
| `--max N`          |       | Max articles to process                              | 20             |
| `--delay SECS`     |       | Seconds between requests (be polite to servers)      | 1.5            |
| `--strict`         |       | Only keep articles with keyword matches in body      | off            |

---

## Output Files

| File                     | Contents                                      |
|--------------------------|-----------------------------------------------|
| `articles.csv`           | One row per article (title, URL, date, etc.)  |
| `articles_summary.txt`   | Claude AI summary (if --summarize was used)   |

If you use `-o myfile.csv`, the summary will be saved as `myfile_summary.txt`.

---

## How It Works

```
Keywords entered
      │
      ▼
yfinance.Search() + Ticker.news    ← discovers relevant article URLs
      │
      ▼
requests + BeautifulSoup           ← fetches & parses each article
      │
      ▼
Keyword matching                   ← checks which keywords appear in body
      │
      ▼
CSV saved                          ← structured output you can open in Excel
      │
      ▼  (optional)
Claude API                         ← reads all articles, writes financial summary
      │
      ▼
summary.txt saved
```

---

## Troubleshooting

**"No articles found"**
- Try actual ticker symbols: `AAPL`, `TSLA`, `NVDA`, `BTC-USD`
- Broad topic searches work best with `yf.Search`: `AI stocks`, `crypto`, `earnings`

**"anthropic package not found"**
- Run: `pip install anthropic`

**"No API key found"**
- Set the environment variable or pass `--api-key YOUR_KEY`

**Articles have no body text**
- Some articles are paywalled. The preview may still contain useful info.
- The scraper will skip articles with no readable content automatically.
