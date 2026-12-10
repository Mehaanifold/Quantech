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

## Subsequent official-source verification

The initial quarantine described above has been superseded by official daily-file reconciliation. The explicit reference refresh downloaded 39 of 58 requested NSE files, including all four split-window files and all twenty recent files. NSE's 19 and 20 December 2019 EQ closes are 33.55 and 33.65. Research prices now use those two reviewed overrides. The original raw snapshot stays intact. The policy hash changes with the correction.

The recent twenty-session window ending 8 December 2026 provides official INR turnover for all twelve candidate holdings. The provider's recent volumes match the official quantity fields. Several older provider quantities differ around corporate actions, so use the exchange's traded value directly. Sec-bhavdata TURNOVER_LACS is converted to INR by multiplying by 100,000. The older bhavcopy TOTTRDVAL is already in INR. The loader verifies source hashes and rejects requests beyond the verified window.

NSE's 2026 circular, the 15 January election amendment and the Budget Sunday announcement define the current-year reference. The downloaded benchmark omits 1 February and 8 November, despite official daily files being available for both special sessions. The risk report includes missing reference dates before calculating returns. It also removes provider bars on known 2026 closed dates. Missing sessions split the analysis windows.

For earlier years, exchange_calendars XBOM supplies a secondary BSE calendar. It differs from the benchmark on 24 missing and seven extra sessions. Successful NSE archive responses establish additional historical sessions. Eighteen requested older archive files returned HTTP 403 and one failed date validation. Those responses cannot resolve whether the corresponding benchmark discrepancy is a missing bar or a calendar difference.

The completed validation run checks snapshot hashes, date ordering and duplication, OHLC relationships, nonfinite/nonpositive prices, negative/nonfinite/fractional volumes, zero-volume sessions, expected session coverage and corporate-action suspects. Both ETFs have twelve raw price-row flags requiring separate interpretation. Raw flags remain visible even where reviewed research corrections apply.

The complete return universe still awaits a verified debt/liquid total-return series and adjudication of the inaccessible historical calendar evidence. The API and dashboard expose these findings. The current report supports descriptive research over complete windows.

Current reference sources are the [NSE 2026 calendar](https://nsearchives.nseindia.com/content/circulars/CMTR71775.pdf), [election amendment](https://archives.nseindia.com/content/circulars/CMTR72260.pdf), [Budget session announcement](https://ddnews.gov.in/en/bse-nse-to-conduct-regular-trading-session-on-budget-day/) and the per-session archive URLs in data/reference_manifest.json.
