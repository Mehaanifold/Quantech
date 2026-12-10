# Review of the frozen initial snapshot

This review uses the hashes in data/manifest.json. Run `python scripts/review_data.py` to reproduce the row-level evidence in artifacts/data_quality.json. The reviewed policy lives in config/data_quality.yaml. Raw parquet files and the original availability audit stay intact.

## Gold BeES

The cached price falls from 33.596001 on 18 December 2019 to 0.335500 on 19 December and 0.336500 on 20 December, returning to 33.650002 on 23 December. NSE Clearing confirms a face-value subdivision from INR 100 to INR 1 with an ex-date of 19 December 2019. The provider series appears to apply an additional factor of 100 on two sessions. The corporate-action announcement establishes the split date, but does not independently verify corrected daily adjusted prices. Quarantine the 19 and 20 December prices. Keep the surrounding values and preserve missing returns across the quarantined interval. [NSE Clearing circular](https://nsearchives.nseindia.com/content/circulars/CMPT42889.pdf)

## Liquid BeES

The snapshot contains 474 overlapping six-flat-return flags. The maximal-run review reports each stale stretch once. Only approximately 32.4% of downloaded volume rows are positive. The fund's documentation describes daily distributions reinvested as additional units, so a flat quoted unit price alone cannot establish the investor's return. Exclude this series from research return aggregation until a verified distribution-aware total-return series is available. This leaves the debt/liquid sleeve unresolved. [Fund issuer presentation](https://mf.nipponindiaim.com/FundsAndPerformance/Presentation/NipponIndia-ETF-Liquid-BeES.pdf)

## Infosys and SBI

Retain the 12 April 2013 Infosys decline. Contemporary reporting records a roughly 22% NSE fall following earnings and guidance. Retain the 25 October 2017 SBI rise, which contemporary Reuters reporting connects to the banking recapitalisation announcement. Store both as reviewed events and preserve their actual cached returns. [Infosys event](https://www.business-standard.com/amp/article/markets/infosys-drags-down-market-300-pts-113041200625_1.html), [SBI event](https://in.investing.com/news/stock-market-news/indian-shares-mark-record-close-sbi-drives-gains-513611)

## India VIX and liquidity inputs

All 36 large India VIX changes remain flagged and retained as indicator movements. Individual historical values have not been independently reconciled. VIX is excluded from investable holdings, and index volume cannot establish executable liquidity. Positive share/ETF volume also requires verification of historical split units and compatible trade prices before estimating INR turnover. The quality artifact marks liquidity volume as unverified for every candidate.

## Remaining data work

Availability passes the original eight-year gate, while return-universe approval remains pending. Complete the exchange-calendar cross-check, verify split-compatible turnover and obtain an appropriate debt/liquid total-return source. The report lists exact missing benchmark dates, extra provider dates and maximal stale runs. A zero-price or missing-price gap cannot be converted into a one-session return by dropping the price first.

These are retrospective data-quality decisions. They must be disclosed alongside historical evaluations. A production point-in-time feed needs its own as-known correction policy.
