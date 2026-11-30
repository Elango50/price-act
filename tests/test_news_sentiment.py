from __future__ import annotations

from datetime import datetime
from urllib.parse import parse_qs, urlparse

from news_sentiment import (
    NSE_TZ,
    NewsItem,
    google_news_search_url,
    parse_google_news_feed,
    parse_yahoo_news,
    sentiment_for_symbol,
    sentiment_score,
)


def test_vader_sentiment_and_negation():
    assert sentiment_score("Reliance reports strong growth and profit") > 0
    assert sentiment_score("HDFC Bank reports losses and downgrade") < 0
    assert sentiment_score("Results were not strong") < 0
    assert sentiment_score("Quarterly financial update") == 0


def test_dynamic_search_uses_company_name():
    query = parse_qs(urlparse(google_news_search_url("RELIANCE.NS")).query)
    assert query["q"] == ['"reliance industries" stock shares India when:7d']
    assert query["ceid"] == ["IN:en"]


def test_google_news_items_match_company_alias_and_include_headline_evidence():
    payload = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel><title>Google News</title>
      <item>
        <title>Reliance Industries shares rally on strong results</title>
        <description>Profit beats estimates.</description>
        <link>https://example.com/reliance</link>
        <pubDate>Mon, 30 Nov 2026 10:00:00 +0530</pubDate>
        <source>Economic Times</source>
      </item>
    </channel></rss>"""
    items = parse_google_news_feed(payload)
    result = sentiment_for_symbol("RELIANCE", items)
    assert result["news_sentiment"] == "Positive"
    assert result["news_count"] == 1
    assert result["news_articles"][0]["link"] == "https://example.com/reliance"
    assert result["news_articles"][0]["source"] == "Economic Times"
    assert items[0].published is not None
    assert items[0].published.tzinfo == NSE_TZ


def test_yahoo_finance_nested_news_payload():
    items = parse_yahoo_news([{
        "content": {
            "title": "Reliance Industries shares gain",
            "summary": "Strong results.",
            "provider": {"displayName": "Yahoo Finance"},
            "canonicalUrl": {"url": "https://finance.yahoo.com/article"},
            "pubDate": "2026-11-30T10:00:00Z",
        }
    }])
    assert len(items) == 1
    assert items[0].source == "Yahoo Finance"
    assert items[0].link == "https://finance.yahoo.com/article"
    assert items[0].published is not None
    assert items[0].published.tzinfo == NSE_TZ


def test_nonmatching_symbol_has_no_news_not_neutral():
    item = NewsItem(
        title="Reliance shares rally",
        description="Strong results",
        link="https://example.com",
        source="Test feed",
        published=datetime(2026, 11, 30, 10, 0, tzinfo=NSE_TZ),
    )
    result = sentiment_for_symbol("TCS", [item])
    assert result["news_sentiment"] == "No matching news"
    assert result["news_score"] is None
    assert result["news_count"] == 0
