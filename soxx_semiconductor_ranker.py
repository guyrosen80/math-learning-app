#!/usr/bin/env python3
"""Rank SOXX ETF constituents using semiconductor-focused fundamental metrics."""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from typing import Any

import pandas as pd
import yfinance as yf


@dataclass
class MetricDefinition:
    key: str
    pillar: str
    higher_is_better: bool
    weight: float


METRICS: list[MetricDefinition] = [
    # Valuation
    MetricDefinition("forwardPE", "valuation", False, 1.0),
    MetricDefinition("trailingPE", "valuation", False, 0.7),
    MetricDefinition("priceToSalesTrailing12Months", "valuation", False, 0.8),
    MetricDefinition("enterpriseToEbitda", "valuation", False, 0.8),
    # Profitability / quality
    MetricDefinition("grossMargins", "profitability", True, 1.0),
    MetricDefinition("operatingMargins", "profitability", True, 1.0),
    MetricDefinition("profitMargins", "profitability", True, 1.0),
    MetricDefinition("returnOnEquity", "profitability", True, 1.0),
    MetricDefinition("returnOnAssets", "profitability", True, 0.8),
    # Growth
    MetricDefinition("revenueGrowth", "growth", True, 1.0),
    MetricDefinition("earningsQuarterlyGrowth", "growth", True, 0.9),
    # Balance sheet resilience
    MetricDefinition("debtToEquity", "balance_sheet", False, 1.0),
    MetricDefinition("currentRatio", "balance_sheet", True, 0.7),
    MetricDefinition("freeCashflow", "balance_sheet", True, 0.8),
    # Market behavior
    MetricDefinition("beta", "risk_momentum", False, 0.7),
    MetricDefinition("oneYearReturn", "risk_momentum", True, 1.0),
]

PILLAR_WEIGHTS: dict[str, float] = {
    "valuation": 0.25,
    "profitability": 0.30,
    "growth": 0.20,
    "balance_sheet": 0.15,
    "risk_momentum": 0.10,
}


class SoxxSemiconductorRanker:
    """Fetch SOXX constituents, evaluate semiconductor metrics, and rank holdings."""

    def _safe_float(self, value: Any) -> float | None:
        try:
            if value is None:
                return None
            out = float(value)
            if math.isnan(out) or math.isinf(out):
                return None
            return out
        except (TypeError, ValueError):
            return None

    def _extract_holdings(self) -> pd.DataFrame:
        soxx = yf.Ticker("SOXX")
        funds_data = getattr(soxx, "funds_data", None)
        if funds_data is None:
            raise RuntimeError("Could not load SOXX fund data from yfinance.")

        for candidate_name in ("equity_holdings", "top_holdings"):
            try:
                holdings = getattr(funds_data, candidate_name, None)
            except Exception:
                continue
            if isinstance(holdings, pd.DataFrame) and not holdings.empty:
                normalized = holdings.copy()
                normalized.columns = [str(c).strip() for c in normalized.columns]

                if "symbol" in [c.lower() for c in normalized.columns]:
                    symbol_col = next(c for c in normalized.columns if c.lower() == "symbol")
                    normalized["ticker"] = normalized[symbol_col].astype(str).str.upper().str.strip()
                else:
                    normalized["ticker"] = normalized.index.astype(str).str.upper().str.strip()

                pct_col = next(
                    (c for c in normalized.columns if "percent" in c.lower() or "weight" in c.lower()),
                    None,
                )
                normalized["weight"] = (
                    normalized[pct_col].map(self._safe_float) if pct_col is not None else None
                )
                return normalized[["ticker", "weight"]].dropna(subset=["ticker"])

        raise RuntimeError(
            "SOXX holdings could not be retrieved. Yahoo may be blocked or temporarily unavailable."
        )

    def _collect_single_ticker(self, ticker_symbol: str) -> dict[str, Any]:
        ticker = yf.Ticker(ticker_symbol)
        info = ticker.info or {}
        fast_info = getattr(ticker, "fast_info", {}) or {}

        record: dict[str, Any] = {
            "ticker": ticker_symbol,
            "company": info.get("longName") or info.get("shortName") or ticker_symbol,
            "marketCap": self._safe_float(info.get("marketCap") or fast_info.get("marketCap")),
        }

        for metric in METRICS:
            if metric.key == "oneYearReturn":
                continue
            record[metric.key] = self._safe_float(info.get(metric.key))

        try:
            history = ticker.history(period="1y", interval="1d", auto_adjust=True)
            if history.empty:
                record["oneYearReturn"] = None
            else:
                first_close = self._safe_float(history["Close"].iloc[0])
                last_close = self._safe_float(history["Close"].iloc[-1])
                if first_close in (None, 0) or last_close is None:
                    record["oneYearReturn"] = None
                else:
                    record["oneYearReturn"] = (last_close / first_close) - 1
        except Exception:
            record["oneYearReturn"] = None

        return record

    def collect_constituent_metrics(self) -> pd.DataFrame:
        holdings = self._extract_holdings()
        rows: list[dict[str, Any]] = []
        for ticker_symbol in holdings["ticker"].tolist():
            try:
                rows.append(self._collect_single_ticker(ticker_symbol))
            except Exception:
                rows.append({"ticker": ticker_symbol, "company": ticker_symbol, "marketCap": None})

        df = pd.DataFrame(rows)
        return holdings.merge(df, on="ticker", how="left")

    def _score_metric(self, series: pd.Series, higher_is_better: bool) -> pd.Series:
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.notna().sum() < 2:
            return pd.Series([50.0 if pd.notna(v) else None for v in numeric], index=series.index)

        ranked = numeric.rank(method="average", pct=True)
        if higher_is_better:
            score = ranked * 100
        else:
            score = (1 - ranked) * 100
        return score.where(numeric.notna(), None)

    def score_and_rank(self, df: pd.DataFrame) -> pd.DataFrame:
        scored = df.copy()

        metric_to_pillar = {m.key: m.pillar for m in METRICS}
        metric_weights = {m.key: m.weight for m in METRICS}

        for metric in metric_to_pillar:
            mdef = next(m for m in METRICS if m.key == metric)
            scored[f"score_{metric}"] = self._score_metric(scored[metric], mdef.higher_is_better)

        for pillar, pillar_weight in PILLAR_WEIGHTS.items():
            pillar_metrics = [m.key for m in METRICS if m.pillar == pillar]

            def _pillar_row(row: pd.Series) -> float | None:
                valid: list[tuple[float, float]] = []
                for key in pillar_metrics:
                    v = row.get(f"score_{key}")
                    if pd.notna(v):
                        valid.append((float(v), metric_weights[key]))
                if not valid:
                    return None
                numerator = sum(value * weight for value, weight in valid)
                denominator = sum(weight for _, weight in valid)
                return numerator / denominator

            scored[f"pillar_{pillar}"] = scored.apply(_pillar_row, axis=1)
            scored[f"pillar_weight_{pillar}"] = pillar_weight

        def _composite_row(row: pd.Series) -> float | None:
            valid: list[tuple[float, float]] = []
            for pillar, pillar_weight in PILLAR_WEIGHTS.items():
                value = row.get(f"pillar_{pillar}")
                if pd.notna(value):
                    valid.append((float(value), pillar_weight))
            if not valid:
                return None
            numerator = sum(value * weight for value, weight in valid)
            denominator = sum(weight for _, weight in valid)
            return numerator / denominator

        scored["composite_score"] = scored.apply(_composite_row, axis=1)
        scored = scored.sort_values(by=["composite_score", "marketCap"], ascending=[False, False])
        scored["rank"] = range(1, len(scored) + 1)

        return scored


def _format_percent(value: Any) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return f"{float(value) * 100:.2f}%"


def _format_num(value: Any, decimals: int = 2) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return f"{float(value):.{decimals}f}"


def _display_table(df: pd.DataFrame, top_n: int) -> pd.DataFrame:
    table = df.head(top_n).copy()
    for col in ["composite_score", "pillar_valuation", "pillar_profitability", "pillar_growth", "pillar_balance_sheet", "pillar_risk_momentum"]:
        if col in table.columns:
            table[col] = table[col].map(lambda x: _format_num(x, 2))

    pct_cols = ["weight", "grossMargins", "operatingMargins", "profitMargins", "returnOnEquity", "returnOnAssets", "revenueGrowth", "earningsQuarterlyGrowth", "oneYearReturn"]
    for col in pct_cols:
        if col in table.columns:
            table[col] = table[col].map(_format_percent)

    keep_cols = [
        "rank",
        "ticker",
        "company",
        "weight",
        "composite_score",
        "pillar_valuation",
        "pillar_profitability",
        "pillar_growth",
        "pillar_balance_sheet",
        "pillar_risk_momentum",
        "marketCap",
        "forwardPE",
        "trailingPE",
        "priceToSalesTrailing12Months",
        "enterpriseToEbitda",
        "debtToEquity",
        "currentRatio",
        "oneYearReturn",
    ]
    keep_cols = [c for c in keep_cols if c in table.columns]
    return table[keep_cols]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Break down SOXX ETF constituents, score semiconductor-relevant metrics, and rank holdings."
        )
    )
    parser.add_argument("--top", type=int, default=30, help="Number of ranked constituents to print")
    parser.add_argument("--csv", type=str, default="", help="Optional output path for full ranked dataset")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ranker = SoxxSemiconductorRanker()
    try:
        raw_df = ranker.collect_constituent_metrics()
    except Exception as exc:
        raise SystemExit(f"Unable to retrieve SOXX constituent data: {exc}") from exc

    ranked_df = ranker.score_and_rank(raw_df)

    display_df = _display_table(ranked_df, args.top)
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(display_df.to_string(index=False))

    if args.csv:
        ranked_df.to_csv(args.csv, index=False)
        print(f"\nSaved full ranking data to: {args.csv}")


if __name__ == "__main__":
    main()
