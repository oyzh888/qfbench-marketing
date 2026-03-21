# Haiku Agent Run Log — bollinger-backtest-aapl

**Date:** 2026-03-21  
**Model:** claude-haiku-4-5  
**Task:** bollinger-backtest-aapl  
**Reward:** 0.0 ❌ (21 passed / 14 failed)

---

## Summary

| Metric | Value |
|--------|-------|
| Model | claude-haiku-4-5 |
| Reward | 0.0 (FAIL) |
| Turns | 25 (hit max) |
| Total time | 231s (3.9 min) |
| Input tokens | 411,207 |
| Output tokens | 23,606 |
| Sandbox cost | $0.0026 |
| LLM cost | $0.4234 |
| **Total cost** | **$0.426** |

---

## Test Results: 21 passed / 14 failed

### ✅ Passing (21)
- `test_results_has_required_keys`
- `test_aapl_num_trading_days`
- `test_trades_csv_columns`
- `test_trades_csv_ticker_values`
- `test_daily_portfolio_columns`
- `test_daily_portfolio_row_count`
- `test_daily_portfolio_starts_near_one`
- `test_daily_portfolio_final_values`
- `test_plotly_html_contains_traces`
- `test_trade_analysis_has_trades_key`
- `test_trade_analysis_required_keys`
- `test_trade_analysis_trade_nums_sequential`
- `test_trade_analysis_pnl_consistency`
- `test_trade_analysis_intra_drawdowns_reasonable`
- `test_trade_analysis_first_trade_drawdown`
- *(6 more structural/format tests)*

### ❌ Failing (14)
- `test_aapl_total_return` — wrong value
- `test_aapl_final_capital` — wrong value
- `test_aapl_annualized_return` — wrong value
- `test_aapl_sharpe_ratio` — wrong value
- `test_aapl_max_drawdown` — wrong value
- `test_aapl_calmar_ratio` — wrong value
- `test_aapl_num_trades` — wrong count (8 vs oracle's 6)
- `test_aapl_win_rate` — wrong value
- `test_aapl_total_pnl` — wrong value
- `test_trades_csv_buy_count` — wrong count
- `test_trades_csv_sell_count` — wrong count
- `test_trade_analysis_trade_count` — wrong count
- `test_trade_analysis_exit_reasons` — wrong values
- `test_trade_analysis_winning_trade_pnl` — wrong value

---

## Root Cause

Haiku implemented trailing stop-loss incorrectly — produced 8 trades vs oracle's 6. All financial metrics cascade from this error.

**Behavioral pattern:** Agent spent turns 4–25 re-validating its own output without recognizing the logic bug. Classic haiku "false confidence" pattern on medium tasks.

---

## Cost Comparison

| Runner | Time | Cost |
|--------|------|------|
| Oracle (reference solution) | 33s | $0.001 |
| Haiku agent | 231s | $0.426 |

Oracle is ~430× cheaper. Always run oracle first to validate tasks before model evaluation.

---

## Raw JSON Log

See [`haiku-bollinger-run.json`](./haiku-bollinger-run.json) for full turn-by-turn conversation and execution trace.
