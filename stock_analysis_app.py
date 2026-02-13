#!/usr/bin/env python3
"""Professional stock analysis report generator using yfinance."""

from __future__ import annotations

import argparse
import datetime as dt
from dataclasses import dataclass
from typing import Any

import yfinance as yf


@dataclass
class StockMetrics:
    ticker: str
    company_name: str
    current_price: float | None
    price_change: float | None
    price_change_pct: float | None
    pe_ratio: float | None
    market_cap: float | None
    eps: float | None
    dividend_yield: float | None
    week_52_high: float | None
    week_52_low: float | None
    volume: float | None
    avg_volume: float | None
    total_revenue: float | None
    net_income: float | None
    debt_to_equity: float | None
    current_ratio: float | None
    quick_ratio: float | None
    gross_margins: float | None
    operating_margins: float | None
    return_on_equity: float | None
    return_on_assets: float | None


class StockAnalyzer:
    def __init__(self, ticker_symbol: str) -> None:
        self.ticker_symbol = ticker_symbol.upper().strip()
        self.ticker = yf.Ticker(self.ticker_symbol)

    def _safe_float(self, value: Any) -> float | None:
        try:
            if value is None:
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

    def _extract_statement_value(self, statement: Any, row_name: str) -> float | None:
        if statement is None or statement.empty or row_name not in statement.index:
            return None
        series = statement.loc[row_name]
        if series.empty:
            return None
        return self._safe_float(series.iloc[0])

    def fetch_metrics(self) -> StockMetrics:
        info = self.ticker.info or {}
        fast_info = getattr(self.ticker, "fast_info", {}) or {}
        income_stmt = getattr(self.ticker, "income_stmt", None)

        current_price = self._safe_float(
            info.get("currentPrice")
            or fast_info.get("lastPrice")
            or fast_info.get("regularMarketPrice")
        )
        previous_close = self._safe_float(
            info.get("previousClose") or fast_info.get("previousClose")
        )

        price_change = None
        price_change_pct = None
        if current_price is not None and previous_close not in (None, 0):
            price_change = current_price - previous_close
            price_change_pct = (price_change / previous_close) * 100

        return StockMetrics(
            ticker=self.ticker_symbol,
            company_name=info.get("longName") or info.get("shortName") or self.ticker_symbol,
            current_price=current_price,
            price_change=price_change,
            price_change_pct=price_change_pct,
            pe_ratio=self._safe_float(info.get("trailingPE") or info.get("forwardPE")),
            market_cap=self._safe_float(info.get("marketCap") or fast_info.get("marketCap")),
            eps=self._safe_float(info.get("trailingEps") or info.get("forwardEps")),
            dividend_yield=self._safe_float(info.get("dividendYield")),
            week_52_high=self._safe_float(info.get("fiftyTwoWeekHigh") or fast_info.get("yearHigh")),
            week_52_low=self._safe_float(info.get("fiftyTwoWeekLow") or fast_info.get("yearLow")),
            volume=self._safe_float(info.get("volume") or fast_info.get("lastVolume")),
            avg_volume=self._safe_float(info.get("averageVolume") or info.get("tenDayAverageVolume")),
            total_revenue=self._extract_statement_value(income_stmt, "Total Revenue"),
            net_income=self._extract_statement_value(income_stmt, "Net Income"),
            debt_to_equity=self._safe_float(info.get("debtToEquity")),
            current_ratio=self._safe_float(info.get("currentRatio")),
            quick_ratio=self._safe_float(info.get("quickRatio")),
            gross_margins=self._safe_float(info.get("grossMargins")),
            operating_margins=self._safe_float(info.get("operatingMargins")),
            return_on_equity=self._safe_float(info.get("returnOnEquity")),
            return_on_assets=self._safe_float(info.get("returnOnAssets")),
        )

    def _fmt_currency(self, value: float | None) -> str:
        return "N/A" if value is None else f"${value:,.2f}"

    def _fmt_large_currency(self, value: float | None) -> str:
        if value is None:
            return "N/A"
        abs_v = abs(value)
        if abs_v >= 1_000_000_000_000:
            return f"${value / 1_000_000_000_000:.2f}T"
        if abs_v >= 1_000_000_000:
            return f"${value / 1_000_000_000:.2f}B"
        if abs_v >= 1_000_000:
            return f"${value / 1_000_000:.2f}M"
        return f"${value:,.0f}"

    def _fmt_ratio(self, value: float | None, multiplier: float = 1.0) -> str:
        return "N/A" if value is None else f"{value * multiplier:.2f}"

    def _fmt_percent(self, value: float | None) -> str:
        return "N/A" if value is None else f"{value * 100:.2f}%"

    def _valuation_commentary(self, metrics: StockMetrics) -> str:
        comments = []
        if metrics.pe_ratio is not None:
            if metrics.pe_ratio < 15:
                comments.append("P/E suggests potentially attractive valuation relative to earnings.")
            elif metrics.pe_ratio <= 30:
                comments.append("P/E appears in a moderate range for established equities.")
            else:
                comments.append("Elevated P/E indicates growth expectations are priced in.")
        if metrics.market_cap is not None:
            comments.append(f"Market capitalization indicates scale at {self._fmt_large_currency(metrics.market_cap)}.")
        return " ".join(comments) if comments else "Insufficient valuation data for a full assessment."

    def _health_commentary(self, metrics: StockMetrics) -> str:
        comments = []
        if metrics.current_ratio is not None:
            comments.append(
                "Liquidity is strong." if metrics.current_ratio >= 1.5 else "Liquidity should be monitored closely."
            )
        if metrics.debt_to_equity is not None:
            comments.append(
                "Leverage appears conservative." if metrics.debt_to_equity < 100 else "Leverage appears elevated."
            )
        if metrics.operating_margins is not None:
            comments.append(
                "Operating efficiency is healthy."
                if metrics.operating_margins > 0.15
                else "Operating margin profile is modest."
            )
        return " ".join(comments) if comments else "Insufficient balance-sheet and profitability data."

    def _technical_commentary(self, metrics: StockMetrics) -> str:
        if None in (metrics.current_price, metrics.week_52_low, metrics.week_52_high):
            return "Technical range analysis unavailable due to missing price-range data."

        assert metrics.current_price is not None
        assert metrics.week_52_low is not None
        assert metrics.week_52_high is not None

        range_span = metrics.week_52_high - metrics.week_52_low
        if range_span <= 0:
            return "Unable to interpret 52-week range positioning."

        position = (metrics.current_price - metrics.week_52_low) / range_span
        if position > 0.75:
            return "Price is trading near the upper end of its 52-week range, indicating positive momentum."
        if position < 0.25:
            return "Price is near the lower end of its 52-week range, suggesting weak recent momentum."
        return "Price is in the middle of its 52-week range, indicating neutral technical positioning."

    def _recommendation(self, metrics: StockMetrics) -> str:
        score = 0
        if metrics.pe_ratio is not None:
            score += 1 if metrics.pe_ratio < 25 else -1
        if metrics.operating_margins is not None:
            score += 1 if metrics.operating_margins > 0.15 else -1
        if metrics.debt_to_equity is not None:
            score += 1 if metrics.debt_to_equity < 100 else -1
        if metrics.return_on_equity is not None:
            score += 1 if metrics.return_on_equity > 0.12 else -1

        if score >= 2:
            return "BUY (Fundamentals and quality metrics are generally favorable.)"
        if score <= -2:
            return "SELL (Risk/reward profile appears unfavorable at current metrics.)"
        return "HOLD (Mixed indicators suggest a neutral stance pending further catalysts.)"

    def generate_report(self, metrics: StockMetrics) -> str:
        date_stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "=" * 86,
            f"PROFESSIONAL EQUITY ANALYSIS REPORT | {metrics.company_name} ({metrics.ticker})",
            f"Generated: {date_stamp}",
            "=" * 86,
            "",
            "EXECUTIVE SUMMARY",
            "-" * 86,
            f"Current Price:          {self._fmt_currency(metrics.current_price)}",
            f"Daily Change:           {self._fmt_currency(metrics.price_change)} ({self._fmt_ratio(metrics.price_change_pct, 1)}%)"
            if metrics.price_change_pct is not None
            else f"Daily Change:           {self._fmt_currency(metrics.price_change)} (N/A)",
            f"Market Capitalization:  {self._fmt_large_currency(metrics.market_cap)}",
            f"52-Week Range:          {self._fmt_currency(metrics.week_52_low)} - {self._fmt_currency(metrics.week_52_high)}",
            "",
            "VALUATION ANALYSIS",
            "-" * 86,
            f"P/E Ratio:              {self._fmt_ratio(metrics.pe_ratio)}",
            f"EPS:                    {self._fmt_currency(metrics.eps)}",
            f"Dividend Yield:         {self._fmt_percent(metrics.dividend_yield)}",
            self._valuation_commentary(metrics),
            "",
            "FINANCIAL HEALTH ASSESSMENT",
            "-" * 86,
            f"Total Revenue:          {self._fmt_large_currency(metrics.total_revenue)}",
            f"Net Income:             {self._fmt_large_currency(metrics.net_income)}",
            f"Debt-to-Equity:         {self._fmt_ratio(metrics.debt_to_equity)}",
            f"Current Ratio:          {self._fmt_ratio(metrics.current_ratio)}",
            f"Quick Ratio:            {self._fmt_ratio(metrics.quick_ratio)}",
            f"Gross Margin:           {self._fmt_percent(metrics.gross_margins)}",
            f"Operating Margin:       {self._fmt_percent(metrics.operating_margins)}",
            f"ROE:                    {self._fmt_percent(metrics.return_on_equity)}",
            f"ROA:                    {self._fmt_percent(metrics.return_on_assets)}",
            self._health_commentary(metrics),
            "",
            "TECHNICAL INDICATORS",
            "-" * 86,
            f"Volume (Current):       {self._fmt_large_currency(metrics.volume)}",
            f"Volume (Average):       {self._fmt_large_currency(metrics.avg_volume)}",
            self._technical_commentary(metrics),
            "",
            "INVESTMENT RECOMMENDATION",
            "-" * 86,
            self._recommendation(metrics),
            "",
            "Disclaimer: This automated report is for informational purposes only and is not",
            "financial advice. Validate assumptions and perform independent due diligence.",
            "=" * 86,
        ]
        return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a professional stock analysis report.")
    parser.add_argument("ticker", help="Stock ticker symbol (e.g., AAPL, MSFT)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    analyzer = StockAnalyzer(args.ticker)
    metrics = analyzer.fetch_metrics()
    print(analyzer.generate_report(metrics))


if __name__ == "__main__":
    main()
