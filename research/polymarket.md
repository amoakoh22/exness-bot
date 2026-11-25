# How bots make money on Polymarket (researched 4 Nov 2026)

## 1. YES/NO + cross-market arbitrage
- IMDEA/arXiv study, Apr 2024–Apr 2025, 86M trades: ~$40M realized arbitrage profit; top wallet ~$2.01M; top 3 wallets $4.2M over 10,200+ bets. Most arbs 1–5%, rare outliers (one ~$59k).
  https://arxiv.org/pdf/2508.03474 · https://www.dlnews.com/articles/markets/polymarket-users-lost-millions-of-dollars-to-bot-like-bettors-over-the-past-year/ · https://decrypt.co/339958/40-million-free-money-glitch-crypto-prediction-markets
- Reality: profits are concentrated in a few fast, well-capitalized bots. Gaps close in seconds; taker fees now apply in most categories (fee = C × rate × p(1−p), rate 0.04–0.07; geopolitics fee-free) and eat 1–3% margins. https://docs.polymarket.com/trading/fees
- Risk: leg risk (one side fills, other doesn't), resolution/rule disputes in combinatorial arbs.

## 2. Market making / liquidity rewards
- CLOB LPs earn spread (~3¢ avg observed) + rewards for two-sided quotes near midpoint; far more profitable than old AMM. https://www.cs.cit.tum.de/fileadmin/w00cfj/sebis/_my_direct_uploads/20250903_Parshant_MA_Thesis.pdf
- Makers pay 0 fees and get 15–25% maker rebates from taker fees (docs above).
- Retail/simple scripts: "marginal at best"; one adverse-selection event wipes weeks of spread. https://tierzero.dev/blog/is-polymarket-market-making-worth-it-profitability-analysis
- Capital: rewards have minimum order sizes; realistically $500–$5k+ to be meaningful. On $10–20 rewards are pennies.

## 3. News / latency trading
- Bots exploited lag between Binance spot and 15-min crypto up/down markets near 50¢. Polymarket added dynamic taker fees (~3.15% at 50¢) in Jan 2026 specifically to kill this. https://www.financemagnates.com/cryptocurrency/polymarket-introduces-dynamic-fees-to-curb-latency-arbitrage-in-short-term-crypto-markets/ · https://www.theblock.co/news/business/2026-01-06-polymarket-adds-taker-fees-to-15-minute-crypto-markets-to-fund-liquidity-rebates-384461
- Needs low latency (co-location in eu-west-2 requires KYC/KYB). Not viable from our box.

## 4. Near-resolution "bonding" (buy 95–99¢, hold to $1)
- Example wallet BoneOhio: +$317k since late March, mostly buying 5-min crypto outcomes <30s before expiry; median trade ~$28. https://gammaswap.com/blog/bondingstrat-pms
- Fees near extremes are tiny (p(1−p) small). Edge comes from a volatility (z-score) model of fair value. Risk: rare reversal loses ~95–99% of stake, wiping 20–50 wins; disputed resolutions (UMA) on event markets.
- Most plausible small-capital bot strategy, but still needs a tested model and fast execution; survivorship bias in cited winners.

## Realistic expectations for us
- $10–$100: arb/MM essentially unviable (fees, min sizes, competition). Bonding is testable at small size; expect break-even-to-small-gains, with tail-loss risk.
- No source shows retail bots reliably turning small stakes into large overnight returns; public winners are survivors.

## Ghana access
- Ghana is NOT on Polymarket's blocked/close-only list. https://help.polymarket.com/en/articles/13364163-geographic-restrictions · https://docs.polymarket.com/api-reference/geoblock (check GET https://polymarket.com/api/geoblock from the trading IP)
- VPNs to bypass blocks are prohibited — relevant because our box's egress IP may not be in Ghana; must check geoblock from the box before trading.
- KYC: none for standard international accounts (email or wallet); extra info requested from top-volume traders. https://polymarket.com/transparency · https://www.datawallet.com/crypto/polymarket-restricted-countries
- Funding: USDC on Polygon; Ghana on-ramp e.g. Yellow Card via MoMo. Legal status: grey area — Gaming Act 2006 doesn't cover crypto prediction markets; VASP Act (late 2025) regulates providers; no known enforcement vs users (secondary source). https://startpolymarket.com/countries/ghana/
- Bot access: CLOB API needs a wallet private key / API creds — a key with funds; no "trade-only, no-withdrawal" restriction like exchange keys, so only fund it with money you can lose.
