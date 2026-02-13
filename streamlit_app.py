#!/usr/bin/env python3
"""Streamlit web app for professional stock analysis reports."""

from __future__ import annotations

import streamlit as st

from stock_analysis_app import StockAnalyzer


def main() -> None:
    st.set_page_config(page_title="Stock Analysis App", page_icon="📈", layout="wide")

    st.title("📈 Professional Stock Analysis App")
    st.write(
        "Generate an institutional-style equity report with valuation, financial health, "
        "technical context, and an investment recommendation."
    )

    col1, col2 = st.columns([3, 1])
    with col1:
        ticker = st.text_input("Enter Stock Ticker", value="AAPL", placeholder="e.g., AAPL, MSFT, NVDA")
    with col2:
        st.write("")
        st.write("")
        generate = st.button("Generate Analysis", type="primary", use_container_width=True)

    if generate:
        cleaned_ticker = ticker.strip().upper()
        if not cleaned_ticker:
            st.error("Please enter a valid stock ticker symbol.")
            return

        with st.spinner(f"Fetching data and generating report for {cleaned_ticker}..."):
            try:
                analyzer = StockAnalyzer(cleaned_ticker)
                metrics = analyzer.fetch_metrics()
                report = analyzer.generate_report(metrics)
            except Exception as exc:  # noqa: BLE001 - show user-friendly app error
                st.error(f"Unable to generate report right now: {exc}")
                return

        st.success(f"Analysis generated for {cleaned_ticker}")
        st.subheader("Professional Analysis Report")
        st.code(report, language="text")

        st.download_button(
            label="Download Report (.txt)",
            data=report,
            file_name=f"{cleaned_ticker}_analysis_report.txt",
            mime="text/plain",
        )


if __name__ == "__main__":
    main()
