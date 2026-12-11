# Engagement Log — Southwest Airlines (Dec 2022 Operations Case)

## 2023-02-09 — Wave 1: Frontline Pilots (SWAPA) & Executive COO Testimonies
- Ingested verbatim public-domain testimonies from U.S. Senate Hearing `S. Hrg. 118-487` (`CHRG-118shrg57391`) for **Casey (SWAPA Pilots Union President)** and **Andrew (Chief Operating Officer)** into Relate (`47` nodes, `167` edges, `29` gaps).
- Mapped the 6-step operational spine (`Schedule Planning & Point-to-Point Network` → `Winter Hub Ramp & De-icing Ops` → `Flight Dispatch & Irregular Ops Recovery` → `Crew Scheduling & Reassignment` → `Flight Execution & Crew Duty` → `Customer Rebooking, Baggage & Refunds`), core systems (`The Baker`, `SkySolver`, `Crew Scheduling Phone System`, `Crew Hotel Accommodation System`, `Early Indicator Operational Dashboard`, `Customer Rebooking, Refund & Baggage Portal`), and 6 operational problems — keeping all testimony numbers honestly `stated`/`unverified` (`poc_ready: []`).

## 2023-02-09 — Wave 2A: Flyers' Rights Testimony & Live Senate Q&A Cross-Examination
- Added verbatim testimony from **Paul (Flyers' Rights President)** and live Senate cross-examination Q&A with **Andrew (COO)** and **Casey (SWAPA)**.
- Captured passenger recovery scale (`284,188` reimbursement cases, `17`-hour pilot phone holds), recorded the retired workaround (`Manual phone-based crew reassignment workaround`, `review: rejected`), and added active proposed solutions (`Baker–SkySolver Integration & Automated Crew Notification`, `Winter Hub Disruption Early-Warning & Recovery Monitor`).

## 2023-03-16 — Wave 2B: Independent U.S. DOT BTS Federal Data Verification
- Audited real federal BTS Dec 20–31, 2022 flight exports (`evidence/samples/bts_southwest_dec2022_daily_origin.csv` & `bts_dec2022_carrier_comparison.csv`) as an independent `kind: data` source.
- **Confirmed `frequency` (`basis: data`, `verdict: confirmed`)** for `Disconnected aircraft and crew scheduling systems` (`14,424` Carrier Code A cancellations; `86.4%` of `16,701` total vs `4.98%` peer storm average across UA/DL/AA) and `Insufficient winter hub de-icing and cold readiness` (`628–2,248` cancellations at DEN + MDW), while keeping per-flight dollar unit cost (`$45k–$50k`) honestly `stated`/`unverified` pending SEC 10-K / Finance ledger verification.
- **Model evolution:** Marked the full `$820M` weather-attribution claim as **`verdict: artifact`** after BTS cause codes disproved weather as the primary driver (`13.3%` Weather B vs `86.4%` Carrier A; `2,397` Carrier / `0` Weather on Dec 29).
- Final state: **57 nodes, 211 edges, 2 POC-ready problems, 22 open gaps**; generated 5 follow-up questions in `questions/2023-02-20-follow-up.md`.
