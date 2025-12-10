import re
import pandas as pd
import numpy as np

def parse_nl_to_json(nl_text):
    text = nl_text.strip().lower()
    patterns = [
        (r'close\s*>\s*sma\s*\(\s*close\s*,\s*(\d+)\s*\)', lambda m: {"left":"close","operator":">","right":f"sma(close,{int(m.group(1))})"}),
        (r'close\s*>\s*(\d+)', lambda m: {"left":"close","operator":">","right":int(m.group(1))}),
        (r'close(?: price)?s? above the (\d+)-day moving average', lambda m: {"left":"close","operator":">","right":f"sma(close,{int(m.group(1))})"}),
        (r'price closes above the (\d+)-day moving average', lambda m: {"left":"close","operator":">","right":f"sma(close,{int(m.group(1))})"}),
        (r'volume is above ([\d,\.]+m)', lambda m: {"left":"volume","operator":">","right":int(float(m.group(1).replace('m','').replace(',',''))*1_000_000)}),
        (r'volume is above ([\d,]+)', lambda m: {"left":"volume","operator":">","right":int(m.group(1).replace(',',''))}),
        (r'rsi\s*\(\s*close\s*,\s*(\d+)\s*\)\s*<\s*(\d+)', lambda m: {"left":f"rsi(close,{int(m.group(1))})","operator":"<","right":int(m.group(2))}),
        (r'rsi\((\d+)\)\s*is below\s*(\d+)', lambda m: {"left":f"rsi(close,{int(m.group(1))})","operator":"<","right":int(m.group(2))})
    ]
    entry = []
    exit = []
    sentences = re.split(r'[;\n\.]\s*', nl_text.strip())
    for s in sentences:
        if not s or s.strip() == '':
            continue
        lowered = s.lower()
        matched = False
        for patt, fn in patterns:
            m = re.search(patt, lowered)
            if m:
                rule = fn(m)
                if lowered.strip().startswith('exit') or 'exit' in lowered or 'sell' in lowered:
                    exit.append(rule)
                else:
                    entry.append(rule)
                matched = True
                break
        if not matched:
            if 'buy' in lowered or 'enter' in lowered:
                m = re.search(r'volume.*?([><]=?)\s*([\d,]+)', lowered)
                if m:
                    op = m.group(1)
                    val = int(m.group(2).replace(',',''))
                    entry.append({"left":"volume","operator":op,"right":val})
    return {"entry": entry, "exit": exit}

tok_spec = [
    ('NUMBER',   r'\d+(\.\d+)?'),
    ('ID',       r'[A-Za-z_][A-Za-z0-9_]*'),
    ('COMMA',    r','),
    ('LPAREN',   r'\('),
    ('RPAREN',   r'\)'),
    ('GE',       r'>='),
    ('LE',       r'<='),
    ('GT',       r'>'),
    ('LT',       r'<'),
    ('EQ',       r'=='),
    ('AND',      r'AND'),
    ('OR',       r'OR'),
    ('WS',       r'\s+'),
    ('COLON',    r':')
]

def tokenize(text):
    regex = '|'.join('(?P<%s>%s)' % pair for pair in tok_spec)
    for m in re.finditer(regex, text):
        kind = m.lastgroup
        val = m.group()
        if kind == 'WS':
            continue
        yield (kind, val)

class Parser:
    def __init__(self, text):
        self.tokens = list(tokenize(text))
        self.pos = 0
    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else ('EOF','')
    def next(self):
        t = self.peek()
        self.pos += 1
        return t
    def parse(self):
        result = {"entry": [], "exit": []}
        while self.peek()[0] != 'EOF':
            kind, val = self.peek()
            if kind == 'ID' and val.upper() == 'ENTRY':
                self.next()
                if self.peek()[0] == 'COLON':
                    self.next()
                result['entry'].append(self.parse_expression_line())
            elif kind == 'ID' and val.upper() == 'EXIT':
                self.next()
                if self.peek()[0] == 'COLON':
                    self.next()
                result['exit'].append(self.parse_expression_line())
            else:
                self.next()
        return result
    def parse_expression_line(self):
        tokens = []
        while True:
            p = self.peek()
            if p[0] == 'EOF' or (p[0] == 'ID' and p[1].upper() in ('ENTRY','EXIT')):
                break
            tokens.append(self.next())
        text = ' '.join(t[1] for t in tokens).strip()
        if not text:
            return {"type":"unknown","text":""}
        return self.parse_boolean(text)
    def parse_boolean(self, text):
        parts = re.split(r'\s+AND\s+|\s+OR\s+', text)
        ops = re.findall(r'\s+(AND|OR)\s+', text)
        nodes = [self.parse_comp(p.strip()) for p in parts]
        if not ops:
            return nodes[0]
        node = nodes[0]
        for op, right in zip(ops, nodes[1:]):
            node = {"type":"logical","op":op,"left":node,"right":right}
        return node
    def parse_comp(self, text):
        m = re.search(r'(.+?)(>=|<=|==|>|<)(.+)', text)
        if m:
            left = self.parse_token(m.group(1).strip())
            right = self.parse_token(m.group(3).strip())
            return {"type":"compare","op":m.group(2),"left":left,"right":right}
        return {"type":"unknown","text":text}
    def parse_token(self, t):
        t = t.strip()
        t = t.replace(' ', '')
        if re.match(r'[A-Za-z_]+\([^\)]*\)', t):
            name = t.split('(')[0].lower()
            inside = t[len(name)+1:-1]
            params = [p.strip() for p in inside.split(',') if p.strip()!='']
            params_conv = []
            for p in params:
                if re.match(r'^\d+$', p):
                    params_conv.append(int(p))
                else:
                    params_conv.append(p)
            return {"type":"indicator","name":name,"params":params_conv}
        if re.match(r'^\d+(\.\d+)?$', t):
            return {"type":"number","value":float(t)}
        return {"type":"series","value":t}

def generate_dsl_from_json(js):
    def clean_token(x):
        s = str(x)
        s = s.replace(" ", "")
        return s
    lines = []
    if js.get("entry"):
        entry_parts = []
        for r in js["entry"]:
            left = clean_token(r["left"])
            right = clean_token(r["right"])
            op = r["operator"]
            entry_parts.append(f"{left} {op} {right}")
        lines.append("ENTRY: " + " AND ".join(entry_parts))
    if js.get("exit"):
        exit_parts = []
        for r in js["exit"]:
            left = clean_token(r["left"])
            right = clean_token(r["right"])
            op = r["operator"]
            exit_parts.append(f"{left} {op} {right}")
        lines.append("EXIT: " + " AND ".join(exit_parts))
    return "\n".join(lines)

def find_indicators_in_node(node, out):
    if isinstance(node, dict):
        t = node.get('type')
        if t == 'indicator':
            name = node.get('name')
            params = node.get('params', [])
            if params:
                out.add((name, params[-1]))
            else:
                out.add((name, None))
        for k, v in node.items():
            if isinstance(v, dict):
                find_indicators_in_node(v, out)
            if isinstance(v, list):
                for a in v:
                    find_indicators_in_node(a, out)

def node_to_expr(node):
    t = node.get('type')
    if t == 'compare':
        left = node_to_expr(node['left'])
        right = node_to_expr(node['right'])
        return f"({left} {node['op']} {right})"
    if t == 'series':
        return f"df['{node['value']}']"
    if t == 'number':
        return str(node['value'])
    if t == 'indicator':
        name = node['name']
        w = node['params'][-1] if node.get('params') else None
        if name == 'sma':
            return f"df['sma_{w}']"
        if name == 'rsi':
            return f"df['rsi_{w}']"
    if t == 'logical':
        left = node_to_expr(node['left'])
        right = node_to_expr(node['right'])
        op = '&' if node['op'] == 'AND' else '|'
        return f"({left}) {op} ({right})"
    return "False"

def ast_to_code(ast):
    indicators = set()
    find_indicators_in_node(ast, indicators)
    lines = []
    for name, w in sorted(indicators):
        if name == 'sma' and isinstance(w, int):
            lines.append(f"df['sma_{w}'] = df['close'].rolling({w}).mean()")
        if name == 'rsi' and isinstance(w, int):
            lines.append("delta = df['close'].diff()")
            lines.append("up = delta.clip(lower=0)")
            lines.append("down = -delta.clip(upper=0)")
            lines.append(f"ema_up = up.ewm(alpha=1/{w}, adjust=False).mean()")
            lines.append(f"ema_down = down.ewm(alpha=1/{w}, adjust=False).mean()")
            lines.append("rs = ema_up / ema_down")
            lines.append(f"df['rsi_{w}'] = 100 - (100 / (1 + rs))")
    entry_exprs = [node_to_expr(e) for e in ast.get('entry', [])]
    exit_exprs = [node_to_expr(e) for e in ast.get('exit', [])]
    if entry_exprs:
        lines.append("signals['entry'] = " + " | ".join(entry_exprs))
    else:
        lines.append("signals['entry'] = False")
    if exit_exprs:
        lines.append("signals['exit'] = " + " | ".join(exit_exprs))
    else:
        lines.append("signals['exit'] = False")
    return "\n".join(lines)

def run_generated_code(df, code):
    local = {"df": df.copy(), "pd": pd, "np": np}
    local["signals"] = pd.DataFrame(index=df.index)
    exec(code, {}, local)
    signals = local["signals"].fillna(False)
    signals = signals.astype(bool)
    if 'entry' not in signals.columns:
        signals['entry'] = False
    if 'exit' not in signals.columns:
        signals['exit'] = False
    return signals

def sample_data():
    np.random.seed(42)
    dates = pd.date_range(start="2023-01-01", periods=60, freq='D')
    close = np.cumsum(np.random.normal(0.5, 1.5, size=len(dates))) + 100
    high = close + np.random.uniform(0.5, 2.0, size=len(dates))
    low = close - np.random.uniform(0.5, 2.0, size=len(dates))
    openp = close + np.random.uniform(-1, 1, size=len(dates))
    volume = np.random.randint(800000, 1500000, size=len(dates))
    df = pd.DataFrame({"open": openp, "high": high, "low": low, "close": close, "volume": volume}, index=dates)
    return df

def backtest(df, signals):
    trades = []
    position = None
    entry_price = None
    entry_index = None
    equity = 0.0
    peak = 0.0
    drawdowns = []
    for i in df.index:
        try:
            ent = bool(signals.loc[i, 'entry'])
        except:
            ent = False
        try:
            ex = bool(signals.loc[i, 'exit'])
        except:
            ex = False
        if position is None and ent:
            position = 'long'
            entry_price = float(df.loc[i, 'close'])
            entry_index = i
        elif position is not None and ex:
            exit_price = float(df.loc[i, 'close'])
            pnl = (exit_price - entry_price) / entry_price
            trades.append({"entry_date": str(entry_index.date()), "exit_date": str(i.date()),
                           "entry_price": entry_price, "exit_price": exit_price, "pnl": pnl})
            equity += pnl
            if equity > peak:
                peak = equity
            dd = (equity - peak) / (peak if peak != 0 else 1)
            drawdowns.append(dd)
            position = None
            entry_price = None
            entry_index = None
    total_return = equity * 100
    max_drawdown = (min(drawdowns) * 100) if drawdowns else 0.0
    return {"trades": trades, "total_return": total_return, "max_drawdown": max_drawdown, "n_trades": len(trades)}

def pipeline(nl_input):
    js = parse_nl_to_json(nl_input)
    dsl = generate_dsl_from_json(js)
    ast = Parser(dsl).parse()
    code = ast_to_code(ast)
    df = sample_data()
    signals = run_generated_code(df, code)
    result = backtest(df, signals)
    return {"json": js, "dsl": dsl, "ast": ast, "code": code, "result": result, "signals": signals, "df": df}

if __name__ == "__main__":
    text = "Buy when close > sma(close,5) and volume > 900000. Exit when rsi(close,14) < 70."
    out = pipeline(text)
    print("JSON:")
    print(out["json"])
    print()
    print("DSL:")
    print(out["dsl"])
    print()
    print("AST:")
    print(out["ast"])
    print()
    print("Code:")
    print(out["code"])
    print()
    print("Result:")
    print(out["result"])
    print()
    sig = out["signals"]
    print("Signals summary (entry, exit):")
    print(sig[['entry','exit']].sum())
    print()
    df = out["df"].copy()
    df = df.join(sig[['entry','exit']])
    cols = ['close'] + [c for c in df.columns if c.startswith('sma_')] + ['volume']
    print(df[cols + ['entry','exit']].tail(10))
