# Southwest Airlines — Dec 2022 Operations Case (FDE Demo)

This folder is an inspectable, self-contained **Forward Deployed Engineer (FDE)** workspace built **100% organically by the FDE framework** from **real, unedited public-domain transcripts** and **official federal operational data** — with zero synthetic interviews and zero private client data.

## What this demo represents

In late December 2022, Winter Storm Elliott hit Denver (`DEN`) and Chicago Midway (`MDW`), triggering a 10-day operational collapse at Southwest Airlines (`16,701` cancelled flights, `~2 million` disrupted passengers, `~$820M` pre-tax financial impact).

On **February 9, 2023**, the U.S. Senate Committee on Commerce, Science, and Transportation held hearing **`S. Hrg. 118-487`** (*"Strengthening Airline Operations and Consumer Protections"*), putting executive leadership, frontline union pilots, and passenger advocates under oath in the same room. That verbatim Congressional Record reads like a classic multi-stakeholder FDE discovery engagement — complete with conflicting executive vs. frontline narratives, legacy software silos (`The Baker` vs. `SkySolver`), retired manual workarounds, and concrete operational claims that can be independently audited against federal data.

### Scope of the model
Like a real FDE engagement after initial discovery waves, this Relate graph models **only what the sources actually support**:
- **Covered (operational core):** Schedule Planning & Point-to-Point Network → Winter Hub Ramp & De-icing Ops → Flight Dispatch & Irregular Ops Recovery (`The Baker`) → Crew Scheduling & Reassignment (`SkySolver`, phone system, hotel system) → Flight Execution & Crew Duty → Customer Rebooking, Baggage & Refunds.
- **Explicitly flagged as open gaps (`22` gaps, `To ask`):** Departments nobody interviewed yet (e.g., `Technology / IT` flagged with a `WIDEN` gap), second-hand executive owners (`VP of Ground Operations`, `VP of Flight Operations`, `VP of Call Centers` marked `first_hand: false` / `review: proposed`), and per-flight dollar unit costs (`$45k–$50k`) kept as our own `estimate`, `unverified` pending SEC 10-K / Finance audit.

## Real Public Sources Inside `graph/`

1. **Verbatim Public-Domain Transcripts** ([`govinfo.gov/content/pkg/CHRG-118shrg57391`](https://www.govinfo.gov/content/pkg/CHRG-118shrg57391/html/CHRG-118shrg57391.htm), U.S. Senate Hearing `S. Hrg. 118-487`, Feb 9, 2023):
   - **Wave 1:** Captain Casey Murray (President, SWAPA Pilots Union — frontline operations) + Andrew Watterson (COO, Southwest Airlines — executive operations + written Senate Appendix responses).
   - **Wave 2A:** Paul Hudson (President, Flyers' Rights — passenger impact) + live Senate cross-examination Q&A between Senators, COO Andrew Watterson, and Captain Casey Murray.
2. **Independent Federal Data Verification** ([U.S. DOT Bureau of Transportation Statistics](https://www.transtats.bts.gov/), Dec 20–31, 2022 On-Time Reporting Carrier Performance):
   - [`evidence/samples/bts_southwest_dec2022_daily_origin.csv`](evidence/samples/bts_southwest_dec2022_daily_origin.csv) — `1,284` daily-by-origin rows covering all `45,362` scheduled Southwest (`WN`) flights in Dec 20–31, 2022.
   - [`evidence/samples/bts_dec2022_carrier_comparison.csv`](evidence/samples/bts_dec2022_carrier_comparison.csv) — `48` rows comparing `WN` (`36.82%` cancelled) against `UA` (`5.60%`), `DL` (`6.51%`), and `AA` (`3.04%`) during the exact same storm.

## Key Verified Findings in Relate (`57` nodes, `211` edges)

- **Carrier failure vs. weather excuse (`data`-confirmed):** Out of **`16,701`** cancelled Southwest flights, **`14,424` (`86.4%`)** were coded **Carrier Code `A`** (internal airline/crew/dispatch breakdown) vs. only **`2,220` (`13.3%`) Weather Code `B`**. On Dec 29, Southwest cancelled **`2,397` Carrier flights and `0` Weather flights (`100%` Carrier)**, while non-storm hubs (`LAS`, `DAL`, `PHX`, `SAN`) suffered massive contagion.
- **Model evolution (non-append-only):**
  - **Disproven assumption (`verdict: artifact`):** Attributing the full `$820M` meltdown primarily to winter weather is preserved as a disproven artifact after BTS cause codes and peer baselines (`4.98%` average across `UA`/`DL`/`AA`) contradicted it.
  - **Retired workaround (`review: rejected`):** `Manual phone-based crew reassignment workaround` (17-hour pilot phone holds) is marked rejected in favor of automated crew notification and `Baker`–`SkySolver` integration.
- **2 POC-ready bottlenecks:**
  1. `Disconnected aircraft and crew scheduling systems` (`14,424` Carrier Code `A` flights `confirmed / data`; `$45k–$50k`/flight unit cost is our own `estimate` ($820M ÷ 16,701), kept `unverified`)
  2. `Insufficient winter hub de-icing and cold readiness` (`628–2,248` cancelled flights at `DEN` + `MDW` `confirmed / data`)

## Try It Locally (Zero-Server or Live UI)

Run from the repository root:

```bash
# Inspect stage, gaps, and POC readiness directly from Relate (zero server, zero API keys)
uv run python tools/render.py examples/demo-en --stage
uv run python tools/render.py examples/demo-en --check

# Open the offline interactive HTML map (zero server)
open examples/demo-en/view/index.html

# Or launch the optional Live UI (supports --agent claude or --agent agy)
uv run python tools/live/server.py examples/demo-en --open
```

To test the terminal POC & evaluation loop (`/offdesk-poc` → `/offdesk-eval`), point your coding agent (`claude`, `agy`, or `codex`) at `examples/demo-en/` — both BTS CSVs are ready in `evidence/samples/` for building and independently auditing an IROPS Cascade Early-Warning & Contagion Monitor POC.
