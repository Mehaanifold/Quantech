# Offline liquidity and direct sector scenario integration

## Context

The dashboard needs executable tools over entered holdings. The verified raw NSE reference files are local, while deployment uses small committed artifacts. Sector simulation also needs an explicit mapping convention for diversified holdings.

## Decision

Export a versioned turnover snapshot after checking official raw-file hashes. Validate its input hashes at runtime and use it for liquidity estimates. Keep unknown coverage and confirmed zero capacity distinct. Share entered INR amounts between liquidity and sector tools.

Define dated whole-share scenario groups in configuration and expose the assignment assumptions. Treat Reliance's oil-and-gas grouping as a simplified scenario proxy. Use the existing direct shock engine, with explicit attribution and incomplete-mapping outcomes.

## Consequences

Both tools run offline and serve typed API contracts. The twenty-session liquidity snapshot has finite coverage. Raw-reference verification belongs to artifact building, while runtime input hashes establish the selected snapshot. Broader history requires a new verified artifact. Sector shocks remain conditional inputs with disclosed mapping assumptions.
