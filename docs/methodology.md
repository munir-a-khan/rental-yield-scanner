# How the scanner estimates rental returns

A row asks what one GPU running one algorithm could earn under the conditions visible at a scan. It combines measurements made by different parties. The marketplace quotes the machine, a benchmark supplies its modeled speed, the pool estimates coins per unit of work, and the exchange shows bids that could absorb a sale. Only a completed rental, accepted work, settled payouts, and actual fills could establish realized profit.

## Match work to a payout

**Pearl (PRL).** Komargodski and Weinstein's protocol draws proof-of-work challenges from matrix multiplication. Pearl's INT design applies noise to the matrices and verifies a qualifying part of the resulting computation. Peryn identifies its unit as MAC/s. The adapter divides the quoted PPS+ payout in PRL per PH/s per day by 1,000 to match Pearl benchmarks expressed in TH/s. The pool's rate already incorporates its pool fee and network buffer. The Pearl profiles incorporate miner-fee effects or a conservative planning discount. Current-version benchmarks matter when a change to valid work or miner kernels changes a card's throughput. [Original matrix-multiplication paper](https://arxiv.org/abs/2504.09971) · [Pearl INT whitepaper](https://pearlresearch.ai/research/int-whitepaper) · [Pinned Pearl FP8 proposal](https://github.com/pearl-research-labs/pips/blob/9dacf7fb6c5fdcec95323d45cdd75fe0083499ff/PIPS/pip-0003.md) · [Peryn telemetry](https://app.peryn.ai/api/v1/pool)

**Quantus (QTC).** Quantus miners vary a nonce, hash with Poseidon2, and seek an output below the chain's target. Here the hardware rate measures QPoW trials in GH/s. The adapter requests Kryptex's expected daily yield at one billion hashes per second, reads its current proportional pool commission, and reserves that commission. The calculator's fee treatment is unspecified, so this can understate yield. A separate configurable factor covers the assumed miner fee. QTC here denotes **Quantus**. [Quantus whitepaper](https://www.quantus.com/whitepapers/en-US/whitepaper.pdf) · [Pinned consensus implementation](https://github.com/Quantus-Network/chain/blob/75fe2ccc8a77f93a016259b9e8772cb386cb23ee/qpow-math/src/lib.rs) · [Kryptex yield query](https://pool.kryptex.com/api/v1/daily-revenue/qtc?hashrate=1000000000) · [Pool commission](https://pool.kryptex.com/qtc/api/v1/pool/info)

For either coin, let `h` be the matched benchmark rate, `y` the pool-adjusted daily coins per unit of rate, `u` the productive fraction of paid time, and `m` any separately reserved miner fee. Their product gives estimated daily output.

```text
q = h × y × u × (1 − m)
```

The rationale is that expected coins are proportional to accepted work over a stable measurement interval. In a general chain model, attempts per second × seconds × success probability × miner reward estimates solo output. A probability or difficulty convention from another algorithm cannot simply be transplanted. The scanner uses each pool's normalized quote directly. Use the linked profile attached to a dashboard row to inspect its benchmark and wattage. A host power ceiling permits a profile, but a rented card may still run slower. [Scanner profiles](../economics.py) · [redPeaRL benchmark measurements](https://redpearlminer.com/pearl-hashrate) · [Kryptex GPU benchmarks](https://pool.kryptex.com/en/device/gpu/nvidia/nvidia-geforce-rtx-4090)

Rosenfeld's pool-reward analysis explains why the distinction between a pay-per-share quote and proportional payouts matters. A proportional pool's realized coins depend on blocks found and the miner's share of work in the relevant rounds. Two short runs with the same measured rate can therefore pay differently. The productive fraction accounts for lost productive time but cannot eliminate payout variance. [Analysis of Bitcoin Pooled Mining Reward Systems](https://arxiv.org/abs/1112.4980)

## Sell the quantity and price the rental

At 2:23, Leveraged Gnome looks for about $0.20 per Pearl between estimated mining cost and market price. At 4:17 he checks rented cards against roughly 280 TH/s for a 4090 and 370 TH/s for a 5090. Those were his operating targets. To check his margin on a scanner row, subtract **cost per PRL** from **net sale price per PRL**. The dashboard marks any positive estimated margin and leaves the size of the cushion visible. Quantus uses its own measured GH/s and coin price. [Creator's cost screen](https://www.youtube.com/watch?v=bycNMRw5LLs&t=143s) · [Card performance check](https://www.youtube.com/watch?v=bycNMRw5LLs&t=257s)

Multiply the modeled daily quantity by the rental’s effective hours divided by 24. Fill this session’s output against displayed buy orders, highest bid first. For each level multiply the quantity taken by the bid price. If bids run out before that quantity is filled, the scanner marks the result unknown. Divide sale proceeds after the selling fee by the effective session hours for hourly revenue. The 24-hour column extrapolates that hourly result and assumes the same economics continue. Pearl uses PEARL/USD on Kraken. Quantus uses QTC/USDT on BigONE and assumes USDT/USD parity. The modeled sale happens against one snapshot. It cannot reserve today's bids until mined coins become spendable. Multiple cards sold together could exhaust depth that covers a single GPU. [Kraken depth API](https://docs.kraken.com/api/docs/rest-api/get-order-book/) · [BigONE QTC market](https://big.one/api/v3/asset_pairs/QTC-USDT/depth?limit=50)

```text
transfer cost     = download GB × download tariff + upload GB × upload tariff
total cost/hour   = quoted rental/hour + transfer cost / expected rental hours
net/hour          = revenue/hour − total cost/hour
session coins     = daily coins × effective rental hours / 24
cost/coin         = total cost/hour × effective rental hours / session coins
net sale/coin     = session proceeds after selling fees / session coins
transfer recovery = transfer cost / (revenue/hour − quoted rental/hour)  [hours]
```

Recovery time applies when the denominator is positive. It asks how long that spread would need to persist to pay back the modeled transfer cost. A short-lived spot listing may disappear before startup finishes. An interruptible price is a minimum bid, so a winning bid above the floor directly reduces the projected margin. The rental quote includes the configured disk allocation. Electricity is not charged a second time. Withdrawal, conversion, and account-specific funding costs require separate accounting. [Vast.ai billing](https://docs.vast.ai/guides/reference/billing) · [Creator's rental economics and reconciliation](https://github.com/Gnome101/pearl-cloud-mining-skill/blob/ff9b4c8311d9d4e223fbec569dc747f17a50e536/skills/pearl-cloud-mining/references/economics-and-auditing.md)

**Synthetic example.** A card yielding 3 coins/day produces an estimated 0.75 coins over six hours. If bids can absorb that 0.75 at $1.20 per coin, estimated proceeds are $0.90 for the session, or $0.15/hour before fees. A $0.115/hour rental plus $0.12 in transfers spread across six hours costs $0.135/hour. The estimated spread is $0.015/hour before selling fees. If interrupted after one hour, those same inputs leave $0.15 − $0.115 − $0.12 = −$0.085. A positive hourly estimate depends on how long the job runs.

## When can a short rental turn into cash?

A positive estimate is accrued value. The session column starts one card with zero pool and exchange balances, multiplies daily coins by expected rental hours / 24, and compares that quantity to the default pool threshold. When the host advertises a shorter remaining rental term, the model caps the session there and amortizes transfers over that shorter time. It rounds the potential order down to the exchange quantity precision and values it against the current bids **before** selling fees for the minimum order check. Clearing both size checks leaves maturity, payout batching, and exchange deposit processing outstanding. Existing balances and multiple workers on one payout address can change the outcome.

At the December 4, 2026 check, Peryn listed a 1 PRL payout threshold and a batch every two hours. Its terms specify 100 confirmations for a **block reward**, describe PPS+ credits accruing separately, and permit holds. One paragraph describes daily PPS+ payouts while the payout section refers to the site's current schedule. The scanner shows the schedule from the pool feed. Kraken's PEARL/USD market required at least 3 PRL and $0.50 order value. A six-hour rental therefore needs an estimated 12 PRL/day just to accumulate Kraken's minimum coin quantity from zero. [Peryn live rules](https://app.peryn.ai/api/v1/pool) · [Peryn terms, section 12.4](https://app.peryn.ai/terms?lang=en) · [Kraken pair rules](https://api.kraken.com/0/public/AssetPairs?pair=PEARLUSD)

Kryptex listed a 0.1 QTC minimum and default payout, 100 blocks to maturity, and a nominal 12-second block time. That implies roughly 20 minutes of block maturation, with hourly payouts once the wallet threshold is reached. BigONE's QTC/USDT pair listed a 10 USDT minimum order and three base-quantity decimal places. At an illustrative 50 USDT/QTC bid, a fresh wallet would need 0.2 QTC to meet the venue minimum, twice the pool floor. These observations can change. The dashboard reads pool rules and checks exchange pair metadata hourly when available. [Kryptex pool parameters](https://pool.kryptex.com/qtc/api/v1/pool/info) · [Kryptex Quantus payout schedule](https://pool.kryptex.com/en/articles/how-to-mine-quantus-en) · [BigONE pair rules](https://big.one/api/v3/asset_pairs) · [BigONE minimum order documentation](https://open.big.one/docs/guides/spot/)

## Measure the observed window

The scanner tracks each combination of coin, GPU model, rental type and provider offer ID. Its clock measures elapsed time between the first and last consecutive positive observations. Re-reading an identical rental timestamp adds no sample. Missing inputs, gaps, a changed polling or economic policy, or nonpositive economics can end a window. A missing listing may have fallen out of Vast's grouped or capped search. The scanner cannot determine whether another renter took it. [Window logic](../history.py) · [Vast.ai offer search](https://docs.vast.ai/api-reference/search/search-offers)

Suppose scans at 12:00 and 12:01 are positive, then the listing leaves the results at 12:02. The recorded positive span is 60 seconds. The change occurred at an unknown time if a change happened at all. A listing could also have changed twice between polls. Windows open at shutdown have unobserved endings, and very brief opportunities can escape observation entirely. The distribution of recorded spans therefore cannot establish the probability that an offer will remain available long enough to mine. Turnbull formalizes estimation under interval censoring. The scanner reports direct observations and fits no survival model. [Turnbull's original paper](https://doi.org/10.1111/j.2517-6161.1976.tb01597.x)

For reproducible comparisons, retain the polling interval, model assumptions, quote timestamps, and coverage. The network measurement framework in RFC 2330 distinguishes an individual observation from the sampling process that generated it. Accordingly, the dashboard reports source times and failures. A fresh HTTP response can still carry an old market event, so the adapters check source timestamps or a recent trade/block where available. A stale report remains readable with its observation time. [RFC 2330](https://www.rfc-editor.org/rfc/rfc2330) · [Source validation](../markets.py)

## Read a result

| Dashboard field | Interpretation |
| --- | --- |
| Total cost / h | Provider quote with configured disk, plus estimated transfer charges spread across a rental. An interruptible quote is a bid floor. |
| Revenue / h | Proceeds after fees for this rental’s expected output sold through the current bid book, divided by modeled session hours. |
| Net / h | Estimated revenue minus total cost. Sort by **Closest to break-even** to inspect narrow misses. |
| Cost and net sale price per coin | Total session cost / session coins, compared with sale proceeds after fees / those same coins. |
| Session cash timing | Whether expected output from one rental clears the pool and exchange size thresholds from zero balances. The sources section lists maturity and batch timing. |
| Net / 24 h | Hourly net × 24. This extrapolates the observed margin beyond a shorter session. |
| Positive span | Elapsed time between the first and most recent consecutive positive observations for one offer and coin. One sample spans zero seconds. |
| Unknown | A required market, benchmark, hardware, or freshness check failed. The row gives the reason. |

## Earlier work

Leveraged Gnome's rental-cost calculation inspired the comparison. His companion material explains accepted work, fees, and retrospective accounting. This scanner independently implements public quote collection and candidate-window tracking. [Original video](https://www.youtube.com/watch?v=bycNMRw5LLs&t=139s) · [Creator's economics notes at a pinned revision](https://github.com/Gnome101/pearl-cloud-mining-skill/blob/ff9b4c8311d9d4e223fbec569dc747f17a50e536/skills/pearl-cloud-mining/references/economics-and-auditing.md)

MultiPoolMiner and RainbowMiner benchmark rigs and switch among mining pools or algorithms. This independently written scanner evaluates prospective rental offers and records their observed profitable intervals before any hardware is leased. [MultiPoolMiner source](https://github.com/MultiPoolMiner/MultiPoolMiner/tree/d009ddea0b0a815f5a2fbc3aaf1266cb1bd5fb23) · [RainbowMiner source](https://github.com/RainbowMiner/RainbowMiner/tree/174f6cc6d51d2a49e575bb26da6bdb1f81f2c2e2)
