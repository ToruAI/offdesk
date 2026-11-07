# Questions

Goal: the FDE goes to a visit with 5–12 questions that close the most valuable gaps, phrased the way a good seller would ask.

## From gaps to questions

1. Run `render.py <client> --check` and read the gaps: departments without processes, processes without owners, problems without value or baseline, numbers resting only on what someone said, people with unknown influence.
2. Pick the gaps with the most money at stake (problems first, then the processes they affect).
3. For each, write one question in `questions/<date>-<who>.md`:

```markdown
## 1. <question in the client's language>
- gap: model/problems/powroty-na-poprawki → value.baseline
- why it matters: without the baseline we cannot say how much is lost
- technique: <name from internal/knowledge, e.g. "commercial insight" / "pytanie o liczbę" / "co by było, gdyby">
- status: (after the visit) answered / partly / not asked
```

## How to ask (from the sales knowledge)

- **Lead with what we already know.** Start from a number or fact from the registry or earlier visits ("revenue grew 8%, result fell by half — what happened in that year?"). It shows preparation and gets specific answers.
- **Ask for one concrete case, then for frequency.** "When did it last happen? How many times last month? What did it cost that time?"
- **Ask for the number behind the adjective.** "Often" → "how many a week?". "Expensive" → "how much was the last one?"
- **Ask who decides and who is affected.** Influence is a field on the person.
- **Ask for a document.** "Is there a report / Excel / invoice where we could see it?" A document moves a number from stated to document.
- **Do not suggest the answer and do not pitch a solution** during diagnosis.

For more techniques and phrasings: grep `internal/knowledge/challenger/` for the situation (e.g. "dlaczego teraz", "wątpliwość", "decydent"). Name the technique in the question file so the FDE learns it.
