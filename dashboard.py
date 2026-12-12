import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st


API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
st.set_page_config(page_title="Northstar | Portfolio", page_icon="◈", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=DM+Sans:wght@400;500;600;700&display=swap');
.stApp { background: #0b1110; color: #e8eee9; font-family: 'DM Sans', sans-serif; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: #101816; border-right: 1px solid #202b27; }
[data-testid="stMetric"] { background: #111a17; border: 1px solid #25322d; border-radius: 12px; padding: 18px 20px; }
[data-testid="stMetricLabel"] { color: #8e9c94; font-size: 12px; text-transform: uppercase; letter-spacing: .08em; }
[data-testid="stMetricValue"] { color: #f1f5f2; font-family: 'DM Mono', monospace; font-size: 27px; }
.eyebrow { color: #72d7a1; font: 500 11px 'DM Mono', monospace; letter-spacing: .16em; text-transform: uppercase; }
.hero-title { font-size: 34px; font-weight: 600; letter-spacing: -.04em; margin: 3px 0 0; color: #f1f5f2; }
.muted { color: #89978f; font-size: 13px; }
div[data-testid="stDataFrame"] { border: 1px solid #25322d; border-radius: 10px; overflow: hidden; }
div.stButton > button { border: 1px solid #345744; background: #13251b; color: #9ce1b8; border-radius: 8px; }
div.stButton > button:hover { border-color: #72d7a1; color: white; }
</style>
""", unsafe_allow_html=True)


def api_get(path):
    response = requests.get(f"{API_URL}{path}", timeout=12)
    response.raise_for_status()
    return response.json()


st.sidebar.markdown('<p class="eyebrow">◈ NORTHSTAR</p>', unsafe_allow_html=True)
st.sidebar.markdown("### Investment desk")
st.sidebar.caption("Personal portfolio analytics")
st.sidebar.divider()
st.sidebar.markdown("**Data source**")
st.sidebar.caption("Sample prices are simulated. Refresh prices to replace a ticker's sample series with adjusted Yahoo Finance history.")
try:
    assets = api_get("/api/assets")
    symbols = [a["symbol"] for a in assets if not a["benchmark"]]
    selected_symbol = st.sidebar.selectbox("Refresh market data", symbols)
    if st.sidebar.button("↻  Update from Yahoo Finance", use_container_width=True):
        with st.spinner(f"Fetching {selected_symbol} history…"):
            result = requests.post(f"{API_URL}/api/market/refresh/{selected_symbol}", timeout=45)
            if result.ok:
                st.sidebar.success(f"Updated {result.json()['rows_updated']} daily prices")
            else:
                st.sidebar.error(result.json().get("detail", "Market data refresh failed"))
    if st.sidebar.button("↻  Refresh all + SPY", use_container_width=True):
        with st.spinner("Refreshing all holdings and the S&P 500 benchmark…"):
            result = requests.post(f"{API_URL}/api/market/refresh-all", timeout=180)
            if result.ok:
                details = result.json()
                st.sidebar.success(f"Updated {details['updated_assets']} of {details['total_assets']} series")
                failed = [item for item in details["results"] if item["status"] == "failed"]
                for item in failed:
                    st.sidebar.warning(f"{item['symbol']}: {item['error']}")
            else:
                st.sidebar.error(result.json().get("detail", "Market data refresh failed"))
except requests.RequestException:
    st.error(f"Can't reach the portfolio API at {API_URL}. Start the API service, then reload this page.")
    st.stop()

try:
    summary = api_get("/api/portfolio/summary")
    performance = api_get("/api/portfolio/performance")
    benchmark = api_get("/api/portfolio/benchmark")
except requests.RequestException as exc:
    st.error(f"The portfolio API returned an error: {exc}")
    st.stop()

st.markdown('<p class="eyebrow">PORTFOLIO OVERVIEW &nbsp; / &nbsp; US EQUITIES</p>', unsafe_allow_html=True)
st.markdown('<p class="hero-title">Your portfolio, in focus.</p>', unsafe_allow_html=True)
st.markdown(f'<p class="muted">Market data through {summary["as_of"]} &nbsp; · &nbsp; Daily close</p>', unsafe_allow_html=True)
sample_count = sum(asset["freshness"] == "sample" for asset in summary["assets"])
stale_symbols = [asset["symbol"] for asset in summary["assets"] if asset["freshness"] == "stale"]
if benchmark["benchmark_freshness"] == "stale":
    stale_symbols.append("SPY")
if sample_count or benchmark["benchmark_freshness"] == "sample":
    st.info(f"{sample_count} holding(s) and/or the SPY benchmark still use simulated sample prices. Refresh all holdings and SPY for a live comparison.")
elif stale_symbols:
    st.warning(f"Price data may be stale for: {', '.join(stale_symbols)}. Check the last update date in Holdings.")
else:
    st.success("All holding prices are sourced from Yahoo Finance and within the 4-day freshness window.")
st.write("")

volatility = summary["annualized_volatility_pct"]
max_drawdown = summary["max_drawdown_pct"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Portfolio value", f'${summary["market_value"]:,.2f}')
c2.metric("Excess vs. SPY", f'{benchmark["excess_return_pct"]:+.2f}%', "Since common start date")
c3.metric("Beta vs. SPY", f'{benchmark["beta"]:.2f}', "Daily return regression")
c4.metric("Sharpe ratio", f'{benchmark["sharpe_ratio"]:.2f}', "0% risk-free assumption")
c1, c2, c3, _ = st.columns(4)
c1.metric("Return vs. cost", f'{summary["return_pct"]:+.2f}%')
c2.metric("Annualized volatility", f"{volatility:.1f}%", "252-day estimate")
c3.metric("Max drawdown", f"{max_drawdown:.1f}%", "Since sample history began")

st.write("")
left, right = st.columns([1.8, 1], gap="large")
with left:
    st.markdown("#### Portfolio vs. S&P 500")
    st.caption(f'Growth of $10,000 · {benchmark["start_date"]} to {benchmark["end_date"]} · {benchmark["observations"]} common sessions · SPY: {benchmark["benchmark_source"]} ({benchmark["benchmark_freshness"]})')
    frame = pd.DataFrame(benchmark["series"])
    if not frame.empty:
        frame["date"] = pd.to_datetime(frame["date"])
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=frame["date"], y=frame["portfolio"], mode="lines", name="Portfolio",
            line={"color": "#72d7a1", "width": 2.5},
            hovertemplate="%{x|%b %d, %Y}<br>Portfolio $%{y:,.0f}<extra></extra>",
        ))
        fig.add_trace(go.Scatter(
            x=frame["date"], y=frame["benchmark"], mode="lines", name="SPY benchmark",
            line={"color": "#8290ca", "width": 2},
            hovertemplate="%{x|%b %d, %Y}<br>SPY $%{y:,.0f}<extra></extra>",
        ))
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            height=310, margin={"l": 0, "r": 10, "t": 16, "b": 0},
            font={"color": "#94a29a", "family": "DM Sans"},
            xaxis={"showgrid": False, "linecolor": "#25322d", "tickformat": "%b '%y"},
            yaxis={"showgrid": True, "gridcolor": "#1d2924", "tickprefix": "$", "tickformat": ",.0f", "zeroline": False},
            legend={"orientation": "h", "y": 1.12, "x": 0},
            hovermode="x unified",
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("Benchmark comparison will appear when enough common price history is available.")

with right:
    st.markdown("#### Allocation")
    st.caption("Share of current market value")
    allocation = pd.DataFrame(summary["assets"])
    pie = px.pie(allocation, names="symbol", values="market_value", hole=.72,
                 color_discrete_sequence=["#72d7a1", "#65a9a0", "#5883a2", "#9079a8", "#c89b62"])
    pie.update_traces(textposition="outside", textinfo="label+percent", marker={"line": {"color": "#0b1110", "width": 3}})
    pie.update_layout(paper_bgcolor="rgba(0,0,0,0)", showlegend=False, height=310,
                      margin={"l": 25, "r": 25, "t": 15, "b": 5}, font={"color": "#dce5de", "family": "DM Sans"})
    st.plotly_chart(pie, use_container_width=True, config={"displayModeBar": False})

st.write("")
st.markdown("#### Holdings")
st.caption("Unrealized performance against average cost · source and price freshness shown per holding")
holdings = pd.DataFrame(summary["assets"])
holdings["weight"] = holdings["market_value"] / summary["market_value"] * 100
holdings = holdings.rename(columns={
    "symbol": "Ticker", "name": "Company", "sector": "Sector", "shares": "Shares",
    "price": "Last price", "market_value": "Market value", "weight": "Weight",
    "gain_loss": "Unrealized P/L", "return_pct": "Return",
    "source": "Source", "price_date": "Price date", "fetched_at": "Fetched at", "freshness": "Freshness",
})
st.dataframe(
    holdings[["Ticker", "Company", "Sector", "Shares", "Last price", "Market value", "Weight", "Unrealized P/L", "Return", "Source", "Price date", "Fetched at", "Freshness"]],
    hide_index=True, use_container_width=True,
    column_config={
        "Shares": st.column_config.NumberColumn(format="%.2f"),
        "Last price": st.column_config.NumberColumn(format="$%.2f"),
        "Market value": st.column_config.NumberColumn(format="$%.2f"),
        "Weight": st.column_config.NumberColumn(format="%.1f%%"),
        "Unrealized P/L": st.column_config.NumberColumn(format="$%.2f"),
        "Return": st.column_config.NumberColumn(format="%.2f%%"),
    },
)
st.markdown('<p class="muted">For educational purposes only. This dashboard is a software demo, not investment advice. Market data is provided by Yahoo Finance and may be delayed.</p>', unsafe_allow_html=True)
