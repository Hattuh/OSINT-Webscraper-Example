#!/usr/bin/env python3
"""
Yahoo Finance News Scraper with AI Summarization
-------------------------------------------------
Uses yfinance for article discovery, BeautifulSoup for content
extraction, and Claude AI for financial summarization.

Usage:
    python scraper.py                          # Interactive mode
    python scraper.py -k "AAPL, Tesla"         # Quick keyword mode
    python scraper.py -k "NVDA" --summarize    # With AI summary
    python scraper.py --help                   # Show all options
"""

import argparse
import csv
import os
import sys
import time
import re
from datetime import datetime
from typing import Optional

import requests
from bs4 import BeautifulSoup
import yfinance as yf

# ── Optional: Anthropic for AI summarization ──────────────────────────────────
try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

# ── Constants ─────────────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    )
}

CLAUDE_MODEL = "claude-sonnet-4-6"

BANNER = r"""
     Yahoo Finance News Scraper  |  Powered by Python + yahoofinance + Claude AI
"""


# ─────────────────────────────────────────────────────────────────────────────
#  STEP 1 — Keyword Input
# ─────────────────────────────────────────────────────────────────────────────

def get_keywords_interactive() -> list[str]:
    """Prompt the user for keywords when none are provided via CLI."""
    print("\nTip: You can enter ticker symbols (AAPL), company names (Tesla),")
    print("     or any topic (AI stocks, interest rates, crypto)\n")
    raw = input("Enter keywords / tickers (comma-separated): ").strip()
    return [k.strip() for k in raw.split(",") if k.strip()]


# ─────────────────────────────────────────────────────────────────────────────
#  STEP 2 — Article Discovery via yfinance
# ─────────────────────────────────────────────────────────────────────────────

def discover_articles(keywords: list[str], max_per_keyword: int = 10) -> list[dict]:
    """
    Use yfinance Search + Ticker.news to discover relevant articles.
    Falls back gracefully if either method fails.
    Returns a de-duplicated list of article metadata dicts.
    """
    all_articles: list[dict] = []
    seen_urls: set[str] = set()

    for keyword in keywords:
        print(f"  Searching: '{keyword}'", end=" ... ", flush=True)
        found = 0

        # ── Method A: yf.Search (works great for company names / topics) ──
        try:
            results = yf.Search(keyword, news_count=max_per_keyword)
            for item in results.news or []:
                url = item.get("link", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_articles.append(_normalize_news_item(item, keyword))
                    found += 1
        except Exception:
            pass  # Silently try Method B

        # ── Method B: Ticker.news (works great for ticker symbols) ──
        if found == 0:
            try:
                ticker = yf.Ticker(keyword.upper())
                for item in (ticker.news or [])[:max_per_keyword]:
                    url = item.get("link", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        all_articles.append(_normalize_news_item(item, keyword))
                        found += 1
            except Exception:
                pass

        status = f"{found} articles" if found else "nothing found (try a ticker symbol)"
        print(status)

    return all_articles


def _normalize_news_item(item: dict, keyword: str) -> dict:
    """Convert a raw yfinance news dict to a clean internal format."""
    publish_ts = item.get("providerPublishTime") or item.get("publish_time", 0)
    try:
        publish_date = datetime.fromtimestamp(int(publish_ts)).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        publish_date = ""

    return {
        "keyword":      keyword,
        "title":        item.get("title", "Untitled"),
        "url":          item.get("link", ""),
        "publisher":    item.get("publisher", "Unknown"),
        "publish_date": publish_date,
    }


# ─────────────────────────────────────────────────────────────────────────────
#  STEP 3 — Article Content Extraction via BeautifulSoup
# ─────────────────────────────────────────────────────────────────────────────

def extract_article_content(
    item: dict,
    keywords: list[str],
    require_keyword_match: bool = False,
) -> Optional[dict]:
    """
    Fetch and parse an article URL. Returns a result dict or None on failure.

    Args:
        item:                 Metadata dict from discover_articles()
        keywords:             User-supplied keyword list for match detection
        require_keyword_match: If True, skip articles with zero keyword matches
    """
    url = item["url"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=12)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"     ✗ Request failed — {e}")
        return None

    soup = BeautifulSoup(resp.text, "html.parser")

    # ── Title ──────────────────────────────────────────────────────────────
    title_tag = soup.find("h1") or soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else item["title"]

    # ── Publish date (prefer metadata over yfinance timestamp) ────────────
    time_tag = soup.find("time")
    publish_date = (
        time_tag.get("datetime", item["publish_date"])
        if time_tag
        else item["publish_date"]
    )

    # ── Body text ──────────────────────────────────────────────────────────
    # Strip noise: scripts, styles, navbars, footers
    for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
        tag.decompose()

    # Prefer <article> container; fall back to all <p> tags
    container = soup.find("article") or soup
    paragraphs = [
        p.get_text(strip=True)
        for p in container.find_all("p")
        if len(p.get_text(strip=True)) > 40  # skip tiny fragments
    ]
    full_text = " ".join(paragraphs)

    if not full_text:
        print("     ✗ No readable content found")
        return None

    # ── Keyword matching ───────────────────────────────────────────────────
    combined_lower = (title + " " + full_text).lower()
    matched = [kw for kw in keywords if kw.lower() in combined_lower]

    if require_keyword_match and not matched:
        return None

    return {
        "Title":            title,
        "URL":              url,
        "Publisher":        item["publisher"],
        "Publish Date":     publish_date,
        "Searched Keyword": item["keyword"],
        "Matched Keywords": ", ".join(matched) if matched else "yfinance-match",
        "Preview":          full_text[:400].replace("\n", " "),
        # Keep full text in memory for AI summary (not saved to CSV)
        "_full_text":       full_text[:3000],
    }


# ─────────────────────────────────────────────────────────────────────────────
#  STEP 4 — CSV Output
# ─────────────────────────────────────────────────────────────────────────────

CSV_FIELDS = [
    "Title", "URL", "Publisher", "Publish Date",
    "Searched Keyword", "Matched Keywords", "Preview"
]

def save_to_csv(articles: list[dict], filepath: str) -> None:
    """Write articles to a CSV file (private _keys are excluded)."""
    if not articles:
        print("  No articles to save.")
        return

    with open(filepath, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(articles)

    print(f"  Saved {len(articles)} articles → {filepath}")


# ─────────────────────────────────────────────────────────────────────────────
#  STEP 5 — AI Summarization via Claude
# ─────────────────────────────────────────────────────────────────────────────

def summarize_with_claude(articles: list[dict], api_key: str) -> str:
    """
    Send all article texts to Claude and receive a structured financial summary.
    """
    if not articles:
        return "No articles available to summarize."

    client = anthropic.Anthropic(api_key=api_key)

    # Build numbered article context
    context_blocks = []
    for i, art in enumerate(articles, 1):
        text = art.get("_full_text") or art.get("Preview", "")
        context_blocks.append(
            f"[{i}] {art['Title']}\n"
            f"    Source: {art['Publisher']} | {art['Publish Date']}\n"
            f"    Keywords matched: {art['Matched Keywords']}\n"
            f"    Content: {text}\n"
        )

    news_block = "\n".join(context_blocks)

    prompt = f"""You are a concise financial news analyst. You have been given {len(articles)} articles \
scraped from Yahoo Finance. Analyze them and produce the following structured report: (This is to be outputted in a CLI, do not use complex punctuation like m-dashes, emojis, etc.)

## ARTICLES
{news_block}

## REPORT FORMAT (use exactly these sections)

### 1. Overall Summary
A 2–3 paragraph overview of the major themes and market-moving information found across all articles.

### 2. Key Takeaways for Investors
- Bullet-point the most actionable insights (max 6 bullets)

### 3. Notable Risks & Opportunities
Briefly describe any risks or opportunities that appear across the articles.

### 4. Market Sentiment
State overall sentiment as one of: Bullish / Bearish / Mixed / Neutral
Then give a 1–2 sentence justification based strictly on the article content.

Keep the analysis factual and grounded only in the provided articles. \
Do not speculate beyond what the articles say."""

    print("  Calling Claude API...", end=" ", flush=True)
    try:
        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1500,
            messages=[{"role": "user", "content": prompt}],
        )
        print("done.")
        return message.content[0].text
    except Exception as e:
        print(f"failed.\n  Claude API error: {e}")
        return f"Summary generation failed: {e}"


def save_summary(summary: str, filepath: str) -> None:
    """Save the AI summary to a plain-text file."""
    with open(filepath, "w", encoding="utf-8") as fh:
        fh.write("=" * 65 + "\n")
        fh.write("  AI FINANCIAL NEWS SUMMARY\n")
        fh.write(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        fh.write("=" * 65 + "\n\n")
        fh.write(summary)
    print(f"  Summary saved → {filepath}")


# ─────────────────────────────────────────────────────────────────────────────
#  CLI Entry Point
# ─────────────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scraper",
        description="Yahoo Finance News Scraper with Claude AI Summarization",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python scraper.py
  python scraper.py -k "AAPL, NVDA, Tesla"
  python scraper.py -k "interest rates, crypto" --summarize
  python scraper.py -k "MSFT" -o msft_news.csv --summarize --api-key sk-ant-...
  python scraper.py -k "AI stocks" --max 30 --delay 2 --strict
        """,
    )

    parser.add_argument(
        "-k", "--keywords",
        metavar="KEYWORDS",
        help="Comma-separated keywords or ticker symbols (e.g. 'AAPL, Tesla, crypto')",
    )
    parser.add_argument(
        "-o", "--output",
        metavar="FILE",
        default="articles.csv",
        help="Output CSV filename (default: articles.csv)",
    )
    parser.add_argument(
        "-s", "--summarize",
        action="store_true",
        help="Generate an AI summary of collected articles using Claude",
    )
    parser.add_argument(
        "--api-key",
        metavar="KEY",
        help="Anthropic API key. Falls back to ANTHROPIC_API_KEY env variable.",
    )
    parser.add_argument(
        "--max",
        dest="max_articles",
        type=int,
        default=20,
        metavar="N",
        help="Max articles to process total (default: 20)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        metavar="SECS",
        help="Seconds to wait between article requests (default: 1.5)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Only keep articles where keywords are found in the article body",
    )
    return parser


def main() -> None:
    print(BANNER)

    parser = build_parser()
    args = parser.parse_args()

    # ── Keywords ──────────────────────────────────────────────────────────
    if args.keywords:
        keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
        print(f"Keywords : {keywords}")
    else:
        keywords = get_keywords_interactive()

    if not keywords:
        print("No keywords provided. Exiting.")
        sys.exit(1)

    # Derive output filenames from the -o flag
    base_name = os.path.splitext(args.output)[0]
    csv_path     = args.output
    summary_path = base_name + "_summary.txt"

    # ── Step 1: Discover ──────────────────────────────────────────────────
    print("\n[1/3] Discovering articles via yfinance...\n")
    discovered = discover_articles(keywords, max_per_keyword=10)
    print(f"\n  {len(discovered)} unique articles discovered.")

    if not discovered:
        print("\nNo articles found. Try different keywords or valid ticker symbols.")
        sys.exit(0)

    # Cap total articles
    discovered = discovered[: args.max_articles]

    # ── Step 2: Extract content ───────────────────────────────────────────
    print(f"\n[2/3] Extracting content from {len(discovered)} articles...\n")
    articles: list[dict] = []

    for i, item in enumerate(discovered, 1):
        short_title = (item["title"][:65] + "…") if len(item["title"]) > 65 else item["title"]
        print(f"  [{i:02}/{len(discovered):02}] {short_title}")

        result = extract_article_content(
            item,
            keywords,
            require_keyword_match=args.strict,
        )

        if result:
            match_info = result["Matched Keywords"]
            print(f"     ✓ Keywords: {match_info}")
            articles.append(result)
        else:
            print("     ✗ Skipped (no content or keyword match)")

        time.sleep(args.delay)

    # ── Step 3: Save CSV ──────────────────────────────────────────────────
    print(f"\n[3/3] Saving results...\n")
    save_to_csv(articles, csv_path)

    if not articles:
        print("\nNo articles were collected. Try broader keywords.")
        sys.exit(0)

    # ── Optional: AI Summary ──────────────────────────────────────────────
    run_summary = args.summarize
    if not args.keywords and not args.summarize:
        ans = input("\nGenerate AI summary? (y/n): ").strip().lower()
        run_summary = ans == "y"

    if run_summary:
        print("\n[AI] Generating financial summary...\n")

        if not ANTHROPIC_AVAILABLE:
            print("  ✗ 'anthropic' package not installed.")
            print("    Fix: pip install anthropic")
        else:
            api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY", "") or "INSERT KEY HERE"
            if not api_key:
                print("  ✗ No API key found.")
                print("    Options:")
                print("    1. Set environment variable: set ANTHROPIC_API_KEY=sk-ant-...")
                print("    2. Pass flag: python scraper.py --api-key sk-ant-...")
                print("    Get a key at: https://console.anthropic.com")
            else:
                summary = summarize_with_claude(articles, api_key)
                save_summary(summary, summary_path)
                print("\n" + "─" * 65)
                preview = summary[:600] + "\n…(see full summary in file)" if len(summary) > 600 else summary
                print(preview)
                print("─" * 65)

    print("\n✓ Done!\n")


if __name__ == "__main__":
    main()
