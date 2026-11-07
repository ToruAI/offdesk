---
{
  "type": "problem",
  "title": "Powroty ekip na poprawki montażu",
  "review": "proposed",
  "stage": "open",
  "kind": "persistent",
  "symptom": "ciągle wracamy na poprawki",
  "summary": "Crews return to fix installations; each return costs a crew day.",
  "value": {
    "unit_of_occurrence": "one return visit of a crew to a finished order",
    "baseline": "unknown: ask what share of returns is normal in the industry or in their best quarter",
    "frequency": {"low": 200, "high": 300, "unit": "returns per year", "basis": "stated", "verdict": "unverified",
                  "evidence": [{"source": "evidence/interviews/2026-11-10-kierownik-produkcji", "quote": "poprawki to chyba co piąte zlecenie, a robimy jakieś 1300 rocznie"}]},
    "cost_per_occurrence": {"low": 600, "high": 900, "unit": "PLN", "basis": "stated", "verdict": "unverified",
                  "evidence": [{"source": "evidence/interviews/2026-11-10-kierownik-produkcji", "quote": "wyjazd ekipy to z 600 do 900 zł"}]},
    "annual_loss": {"low": 120000, "high": 270000, "unit": "PLN/year", "basis": "stated", "verdict": "unverified",
                  "evidence": [{"source": "model/problems/powroty-na-poprawki", "quote": "frequency x cost per occurrence"}]},
    "annual_gain": null
  },
  "sources": [{"source": "evidence/interviews/2026-11-10-kierownik-produkcji", "quote": "ciągle wracamy na poprawki"}],
  "links": [{"rel": "affects", "to": "model/processes/montaz-u-klienta"}]
}
---
Hypotheses about causes go here, each marked as a hypothesis with its source.
stage: open | diagnosed | in_trial | solved | rejected. kind: one_off | persistent | external.
basis: stated | document | data | estimate. verdict: unverified | confirmed | artifact.
