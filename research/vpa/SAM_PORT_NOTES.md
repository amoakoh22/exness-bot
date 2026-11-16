# Port of Samuel's VPA_Agent_Micro rules into /workspace/vpa.py (2026-11-10)
Source: /workspace/books/vpa_agent_micro (VPASkills.md code blocks, AlphaSyndicateSkills.md). His vpa_brain.py is an LLM vision prompt, not coded rules.
Backups: vpa.py.bak_samvpa, learn.py.bak_samvpa (learn.py unchanged). Backtest: research/vpa/backtest_sam.py -> backtest_sam_out.txt (all 10 on),
backtest_sam_variants.txt (R / gate grid), backtest_sam_final.txt (final config).
Ported: star, climax1, trap, weak, exhaust, stopseq, effort2, toptop, brk_test, vcp; Weinstein/4H-trend gate on no_demand.
Parked (DISABLED set in vpa.py): climax1, stopseq, weak (worse than ours), trap, toptop, star (noisy, dilute portfolio).
