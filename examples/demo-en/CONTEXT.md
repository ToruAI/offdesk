# Southwest Airlines — Dec 2022 Operations Case (Public-Domain FDE Demo)

- **Case:** Real-world airline operations discovery built **100% organically by the FDE framework** from unedited, public-domain **U.S. Senate Committee on Commerce, Science, and Transportation Hearing `S. Hrg. 118-487`** (*"Strengthening Airline Operations and Consumer Protections"*, Feb 9, 2023, `govinfo.gov/content/pkg/CHRG-118shrg57391`).
- **Real Stakeholder Testimonies Ingested Verbatim (`kind: interview`):**
  1. **Captain Casey (SWAPA Pilots Union President)** — frontline pilot & dispatch perspective (`The Baker` vs `SkySolver`, crew scheduling phone collapse, deadheading/ferry flights).
  2. **Andrew (Chief Operating Officer, Southwest Airlines)** + written Senate Appendix responses — executive network/hub perspective (Denver/Midway winter ops, `$820M` pre-tax impact, `$1.3B` 2023 IT budget).
  3. **Paul (Flyers' Rights President)** — passenger perspective (2M stranded passengers, rebooking/refund/baggage breakdown).
  4. **Live Senate Cross-Examination Q&A** — surfacing real executive vs. frontline contradictions, SkySolver patch commitments, and retired manual workarounds.
- **Independent Federal Data Verification (`kind: data`):**
  - `evidence/samples/bts_southwest_dec2022_daily_origin.csv` (1,284 rows, 47 KB) — real U.S. DOT Bureau of Transportation Statistics (BTS) Dec 20–31, 2022 daily-by-origin flight performance for Southwest (`WN`).
  - `evidence/samples/bts_dec2022_carrier_comparison.csv` (48 rows, 2.3 KB) — real U.S. DOT BTS Dec 20–31, 2022 peer storm benchmark (`WN` vs `UA`, `DL`, `AA`).
  - Independently confirms **`16,701`** cancelled Southwest flights (**`36.8%`** vs peer storm average **`4.98%`**), of which **`14,424` (`86.4%`)** were **Carrier Code `A`** vs only **`2,220` (`13.3%`) Weather Code `B`**, peaking at **`2,397` Carrier / `0` Weather** on Dec 29.
- **Stage:** `before-visit` (follow-up questions waiting in `questions/2023-02-20-follow-up.md`), with **2 POC-ready problems** (`Disconnected aircraft and crew scheduling systems` and `Insufficient winter hub de-icing and cold readiness`), **1 disproven executive framing (`verdict: artifact`)**, **1 retired workaround (`review: rejected`)**, and **22 authentic open discovery gaps**.
