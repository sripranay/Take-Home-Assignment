DSL Specification

Sections:
ENTRY: <rule1> AND <rule2> ...
EXIT: <rule1> AND <rule2> ...

Comparisons supported: >, <, >=, <=, ==

Boolean: AND, OR (space-separated tokens)

Indicator syntax:
sma(series,N)
rsi(series,N)

Examples:
ENTRY: close > sma(close,20) AND volume > 1000000
EXIT: rsi(close,14) < 30

Assumptions:
- Simple English patterns are parsed to JSON.
- DSL generator normalizes spacing so tokens are recognized.
- Parser supports indicators, numeric literals, and series columns.

