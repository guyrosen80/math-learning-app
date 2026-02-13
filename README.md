# Stock Analysis Web App

A Streamlit-based stock analysis app that fetches market/fundamental data with `yfinance` and generates a professional, investment-style report.

## Features

- Enter a stock ticker symbol in a web form
- Click a button to generate analysis
- View a clean professional report directly in the browser
- Download the generated report as a `.txt` file
- Includes:
  - Current price and daily price change
  - Key statistics (P/E, market cap, EPS, dividend yield)
  - 52-week high/low
  - Volume and average volume
  - Revenue and earnings data
  - Key financial ratios
  - Executive recommendation section

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run the web app

```bash
streamlit run streamlit_app.py
```

Then open the local URL shown in your terminal (usually `http://localhost:8501`).

## Notes

- Data availability depends on Yahoo Finance coverage for the ticker.
- This tool is for informational purposes only and is not financial advice.
