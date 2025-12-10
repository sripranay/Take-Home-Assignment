# app.py
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from main import pipeline

st.set_page_config(page_title="NL → Trading Strategy Engine", layout="wide")
st.title("Natural Language → Trading Strategy Engine")

st.markdown(
    "Type a trading rule in English, upload an OHLCV CSV (optional), then press Generate. "
    "If no CSV is uploaded, demo (synthetic) data will be used."
)

col1, col2 = st.columns([2,1])

with col1:
    user = st.text_area(
        "Enter trading rule in English:",
        height=140,
        value="Buy when close > sma(close,5) and volume > 900000. Exit when rsi(close,14) < 70."
    )

with col2:
    st.markdown("**Data (optional)**")
    uploaded = st.file_uploader("Upload OHLCV CSV (cols: date,open,high,low,close,volume)", type=["csv"])
    st.markdown("---")
    st.write("Quick examples:")
    st.write("- `Buy when close > sma(close,20). Exit when rsi(close,14) < 30.`")
    st.write("- `Buy when volume > 1000000 and close > sma(close,10). Exit when close < sma(close,5).`")

if st.button("Generate"):
    # Load data (CSV or synthetic)
    if uploaded is not None:
        try:
            df = pd.read_csv(uploaded)
            if 'date' in df.columns:
                df['date'] = pd.to_datetime(df['date'])
                df = df.set_index('date')
            required = {'open','high','low','close','volume'}
            if not required.issubset(set(df.columns)):
                st.error("CSV must contain columns: date, open, high, low, close, volume")
                st.stop()
        except Exception as e:
            st.error(f"Error reading CSV: {e}")
            st.stop()
        # pass df to pipeline by temporarily replacing sample_data inside main pipeline:
        # Our pipeline uses sample_data() internally; simpler approach: run pipeline to get dsl/code then execute generated code on uploaded df.
        out = pipeline(user)
        dsl = out["dsl"]
        ast = out["ast"]
        code = out["code"]
        # run generated code on uploaded df
        local = {"df": df.copy(), "pd": pd, "np": np}
        local["signals"] = pd.DataFrame(index=df.index)
        try:
            exec(code, {}, local)
            signals = local["signals"].fillna(False).astype(bool)
        except Exception as e:
            st.error(f"Failed to run generated code on uploaded CSV: {e}")
            st.code(code)
            st.stop()
        result = out["result"]
        # recompute backtest using local signals and df
        from main import backtest
        result = backtest(df, signals)
    else:
        # use pipeline full flow with synthetic data (pipeline returns df + signals)
        out = pipeline(user)
        dsl = out["dsl"]
        ast = out["ast"]
        code = out["code"]
        result = out["result"]
        df = out["df"]
        signals = out["signals"]

    # Show parsed JSON, DSL, AST, code, result
    st.subheader("NL → JSON (parsed rules)")
    st.json(out.get("json", {}))

    st.subheader("Generated DSL")
    st.code(dsl if dsl else "No DSL generated")

    st.subheader("Parsed AST")
    st.json(ast)

    st.subheader("Generated Python Code")
    st.code(code if code else "No code generated")

    st.subheader("Backtest Result")
    st.write(result)

    # If trades exist show log
    if result.get("n_trades", 0) > 0:
        st.subheader("Entry / Exit Log")
        for t in result["trades"]:
            st.write(
                f"- Enter: {t['entry_date']} @ {t['entry_price']:.2f}  —  "
                f"Exit: {t['exit_date']} @ {t['exit_price']:.2f}  —  PnL: {t['pnl']:.4f}"
            )

    # Charts
    st.subheader("Charts")
    # Price chart with buy/sell markers
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df.index, y=df['close'], mode='lines', name='Close'))
    # plot sma columns if present
    sma_cols = [c for c in df.columns if c.startswith('sma_')]
    for c in sma_cols:
        fig.add_trace(go.Scatter(x=df.index, y=df[c], mode='lines', name=c))
    # buy markers
    if 'entry' in signals.columns:
        buys = df[signals['entry']]
        sells = df[signals['exit']]
        if not buys.empty:
            fig.add_trace(go.Scatter(x=buys.index, y=buys['close'], mode='markers', marker_symbol='triangle-up', marker_color='green', marker_size=10, name='Buy'))
        if not sells.empty:
            fig.add_trace(go.Scatter(x=sells.index, y=sells['close'], mode='markers', marker_symbol='triangle-down', marker_color='red', marker_size=10, name='Sell'))

    fig.update_layout(height=450, margin=dict(l=20,r=20,t=30,b=20))
    st.plotly_chart(fig, use_container_width=True)

    # Equity curve (simple)
    eq = 1.0
    eq_list = []
    for tr in result.get("trades", []):
        eq += tr["pnl"]
        eq_list.append(eq)
    if eq_list:
        eq_x = [t["exit_date"] for t in result["trades"]]
        fig2 = go.Figure()
        fig2.add_trace(go.Scatter(x=eq_x, y=eq_list, mode='lines+markers', name='Equity'))
        fig2.update_layout(height=300, margin=dict(l=20,r=20,t=30,b=20))
        st.plotly_chart(fig2, use_container_width=True)

st.markdown("---")
st.caption("Tip: upload a real OHLCV CSV (date,open,high,low,close,volume) to test real data.")
