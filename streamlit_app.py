# streamlit_app.py
from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.express as px

# ---------- Page setup (compact, wide) ----------
st.set_page_config(
    page_title="Lebanon Tourism 2023",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------- Data loading ----------
@st.cache_data
def load_data(local_candidate: Path | None) -> pd.DataFrame:
    """Load CSV/Excel from local file (if present) or via uploader."""
    def read_any(path_or_buf):
        # infer extension
        name = str(getattr(path_or_buf, "name", "")) if not isinstance(path_or_buf, Path) else path_or_buf.name
        suf = name.lower()
        if suf.endswith(".csv") or suf.endswith(".txt"):
            return pd.read_csv(path_or_buf)
        if suf.endswith(".xlsx") or suf.endswith(".xls"):
            return pd.read_excel(path_or_buf)
        # fallback
        try:
            return pd.read_csv(path_or_buf)
        except Exception:
            return pd.read_excel(path_or_buf)

    if local_candidate and local_candidate.exists():
        df = read_any(local_candidate)
    else:
        up = st.file_uploader("Upload dataset (CSV or Excel)", type=["csv", "txt", "xlsx", "xls"])
        if up is None:
            st.stop()
        df = read_any(up)

    # Region cleanup
    if "Region" in df.columns:
        df["Region_clean"] = df["Region"].astype(str)
    elif "Governorate" in df.columns:
        df["Region_clean"] = df["Governorate"].astype(str)
    else:
        if "refArea" in df.columns:
            df["Region_clean"] = (
                df["refArea"].astype(str)
                .str.split("/").str[-1]
                .str.replace("_", " ", regex=False)
                .str.replace(" Governorate", "", regex=False)
                .str.replace(" District Lebanon", "", regex=False)
                .str.replace(" District", "", regex=False)
                .str.strip()
            )
        else:
            df["Region_clean"] = "Unknown"

    # Friendly metric names (when present)
    rename = {
        "Total number of hotels": "Hotels",
        "Total number of cafes": "Cafes",
        "Total number of restaurants": "Restaurants",
        "Tourism Index": "Tourism Index",
    }
    for old, new in rename.items():
        if old in df.columns:
            df.rename(columns={old: new}, inplace=True)

    # Ensure numeric
    for c in ["Hotels", "Cafes", "Restaurants", "Tourism Index"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # Text fixes
    df["Region_clean"] = df["Region_clean"].replace({
        "ZahlÃ©": "Zahlé",
        "MiniyehâDanniyyeh": "Miniyeh-Danniyeh",
        "Tripoli, Lebanon": "Tripoli",
    }).str.strip()

    return df

# Auto-detect local dataset (any extension) in the app folder
FOLDER = Path(__file__).parent
cands = list(FOLDER.glob("Lebanon Tourism 2023.*"))
DATA_PATH = cands[0] if cands else None
df = load_data(DATA_PATH)

# ---------- Compact CSS to avoid scrolling ----------
st.markdown("""
<style>
div.block-container {padding-top: 0.6rem; padding-bottom: 0.4rem;}
h1 {font-size: 1.9rem; margin: 0.2rem 0 0.4rem;}
h3 {margin: 0.2rem 0 0.3rem;}
.stPlotlyChart {margin-bottom: 0.25rem;}
/* slimmer sidebar widgets */
section[data-testid="stSidebar"] .stSlider {margin-top: 0.25rem; margin-bottom: 0.25rem;}
section[data-testid="stSidebar"] .stMultiSelect {margin-bottom: 0.25rem;}
</style>
""", unsafe_allow_html=True)

# ---------- Sidebar controls ----------
with st.sidebar:
    st.header("Controls")
    regions = sorted(df["Region_clean"].dropna().unique().tolist())
    default_regions = regions if len(regions) <= 12 else regions[:8]
    selected_regions = st.multiselect("Region filter", regions, default=default_regions)

    metric_options = [c for c in ["Hotels", "Cafes", "Restaurants"] if c in df.columns]
    metric = st.selectbox("Metric for bar chart", metric_options, index=0)

    min_idx = None
    if "Tourism Index" in df.columns:
        min_idx = st.slider("Min Tourism Index", 0, 10, 0, step=1)

    top_n = st.slider("Top N regions (bar)", 5, min(20, len(regions)), 8)
    trendline_on = st.checkbox("Show trendline on scatter", value=True)

# ---------- Filtered data ----------
flt = df[df["Region_clean"].isin(selected_regions)].copy()
if min_idx is not None and "Tourism Index" in flt.columns:
    flt = flt[flt["Tourism Index"] >= min_idx]

# ---------- Title & KPI row (tight) ----------
st.title("Lebanon Tourism (2023) — Interactive Visualizations")
c1, c2, c3, c4 = st.columns(4)
ssum = lambda col: int(flt[col].sum()) if col in flt.columns else 0
c1.metric("Hotels (sum)", ssum("Hotels"))
c2.metric("Cafes (sum)", ssum("Cafes"))
c3.metric("Restaurants (sum)", ssum("Restaurants"))
c4.metric("Median Tourism Index", round(float(flt["Tourism Index"].median()), 2) if "Tourism Index" in flt.columns else "—")

# ---------- Context & Insights (same page, compact) ----------
left, right = st.columns([1, 1], gap="small")
with left:
    st.markdown(
        "##### Context\n"
        "- **Left chart:** ranking bar of the selected **metric** by region (Top-N).\n"
        "- **Right chart:** **Hotels vs. Restaurants** with optional trendline.\n"
        "Use the sidebar to filter regions, set a Tourism Index threshold, choose the metric, and adjust Top-N."
    )

# Build aggregation for bar & compute insights once
if metric in flt.columns and not flt.empty:
    agg = (
        flt.groupby("Region_clean", as_index=False)[metric]
        .sum()
        .sort_values(metric, ascending=False)
        .head(top_n)
    )
else:
    agg = pd.DataFrame(columns=["Region_clean", metric])

insights = []
try:
    if not agg.empty:
        top_row = agg.iloc[0]
        insights.append(f"**Top region by {metric}:** {top_row['Region_clean']} ({int(top_row[metric])}).")
    if all(c in flt.columns for c in ["Hotels", "Restaurants"]) and flt[["Hotels","Restaurants"]].dropna().shape[0] >= 2:
        corr = flt[["Hotels","Restaurants"]].corr(numeric_only=True).iloc[0,1]
        insights.append(f"**Hotels–Restaurants correlation (filtered):** {corr:.2f}.")
    if "Tourism Index" in flt.columns and not flt['Tourism Index'].dropna().empty:
        insights.append(f"**Median Tourism Index (filtered):** {flt['Tourism Index'].median():.1f}.")
except Exception:
    pass

with right:
    st.markdown("##### Quick insights")
    if insights:
        st.markdown("\n".join(f"- {line}" for line in insights))
    else:
        st.caption("No insights for the current filter.")

# ---------- Charts (short heights to fit one screen) ----------
CHART_H = 250  # tune down if you still see scroll (e.g., 230)

# Bar
fig_bar = px.bar(
    agg, x="Region_clean", y=metric, text=metric,
    title=f"{metric} by Region (Top {len(agg) if len(agg) else top_n})",
    labels={"Region_clean": "Region", metric: metric},
)
fig_bar.update_traces(textposition="outside", cliponaxis=False)
fig_bar.update_layout(height=CHART_H, margin=dict(t=35, b=35, l=40, r=8), xaxis_tickangle=-25)

# Scatter
scatter_ready = all(c in flt.columns for c in ["Hotels", "Restaurants"]) and not flt.empty
if scatter_ready:
    tl = "ols" if trendline_on else None
    fig_scatter = px.scatter(
        flt.dropna(subset=["Hotels", "Restaurants"]),
        x="Restaurants", y="Hotels",
        color="Region_clean",
        hover_data=[c for c in ["Town"] if c in flt.columns],
        trendline=tl,
        title="Hotels vs Restaurants (filtered)",
    )
    fig_scatter.update_traces(marker=dict(size=7, opacity=0.75))
    fig_scatter.update_layout(
        height=CHART_H,
        margin=dict(t=35, b=35, l=40, r=0),
        legend=dict(x=1.02, y=1, orientation="v"),
    )

# Two-column chart layout; disable modebar to save visual clutter
colA, colB = st.columns(2, gap="small")
with colA:
    st.plotly_chart(fig_bar, use_container_width=True, config={"displayModeBar": False})
with colB:
    if scatter_ready:
        st.plotly_chart(fig_scatter, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("Scatter needs both **Hotels** and **Restaurants** in the data.")

# Keep extra plots hidden to avoid scrolling
with st.expander("Distribution (optional)"):
    if "Tourism Index" in flt.columns and not flt["Tourism Index"].dropna().empty:
        st.plotly_chart(
            px.histogram(flt, x="Tourism Index", nbins=11, title="Tourism Index Distribution (filtered)")
            .update_layout(height=CHART_H),
            use_container_width=True,
            config={"displayModeBar": False},
        )
