NL -> DSL -> AST -> Code -> Backtest

Files:
- main.py
- app.py
- dsl_spec.md
- requirements.txt

Install:
pip install -r requirements.txt

Run CLI demo:
python main.py

Run Streamlit UI:
streamlit run app.py

Example input:
Buy when close > sma(close,5) and volume > 900000. Exit when rsi(close,14) < 70.

