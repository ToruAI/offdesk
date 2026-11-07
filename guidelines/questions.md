# Questions

Goal: the FDE goes to a visit with 6–12 questions that close the most valuable gaps and open parts of the company we have not seen yet, phrased the way a good seller would ask. The FDE is an engineer, not a salesperson: the question file is their cheat sheet during the conversation, so every question carries its follow-ups.

## Two parts in every list: deepen and widen

The biggest risk is fixation: drilling one problem the first person mentioned while the rest of the company stays dark. Every list has both parts:

- **Deepen** (about two thirds): the problems with the most money at stake — baseline, frequency, cost of one occurrence, who owns it, which document shows it.
- **Widen** (at least 2–3 questions, and at least one of them among the first three): `WIDEN` gaps from `render.py --check` — departments where nobody asked what goes wrong, steps of the order path we have not walked, services without a known process, where the money comes from and goes.

At the first visit widen dominates (guidelines/first-visit.md). If the last two visits were only about one department, tell the FDE in your message (not only in the file) and put widen among the first three questions.

## From gaps to questions

1. Run `render.py <client> --check` and read the gaps.
2. Pick the deepen gaps with the most money at stake, then the widen gaps.
3. Before writing, check what you already know about the person you will meet (`model/people/`): their role and influence decide what they can answer. Do not ask a warehouse worker about margins.
4. Write `questions/<date>-<who>.md`:

```markdown
# Visit <date> — <who> (<role>)
Goal of this visit: <one sentence: what we want to know after it>

## Deepen
### 1. <question in the client's language>
- if vague: <the follow-up, e.g. "ile razy w zeszłym tygodniu?" / "kiedy ostatnio? co wtedy kosztowało?">
- closes when: <what answer fills the gap, e.g. "a number per week + who counts it">
- gap: model/problems/powroty-na-poprawki → value.baseline
- why it matters: without the baseline we cannot say how much is lost
- technique: <name from internal/knowledge, e.g. "commercial insight" / "liczba za przymiotnikiem">
- status: (after the visit) answered / partly / not asked

## Widen
### 7. ...

## Ask for documents
- <which report / export / invoice would turn a stated number into a document number>
```

Put the three questions that matter most first; a visit often ends early. If someone brushed a topic aside ("to nie jest problem"), do not drop it: ask the person who does that work, and put it among the first three. Every "next time ask" from the debrief and every missing baseline (what it was like before the problem) becomes a question in the next list. One question asks about one thing.

## How to ask (from the sales knowledge)

- **Lead with what we already know.** Start from a number or fact from the registry or earlier visits ("revenue grew 8%, result fell by half — what happened that year?"). It shows preparation and gets specific answers.
- **One concrete case, then frequency, then cost.** "When did it last happen? What happened then? How many times last month? What did that one cost?"
- **The number behind the adjective.** "Often" → "how many a week?". "Expensive" → "how much was the last one?". "Everybody" → "who exactly?"
- **Who counts it.** "Where do you see that number? Who could show it to us?" A person who counts is a source; a person who guesses is a lead.
- **Who decides, who suffers, who blocks.** Influence is a field on the person; ask it indirectly ("who has to agree if we change this?").
- **Ask for a document.** A document moves a number from stated to document.
- **Do not suggest the answer and do not pitch a solution** during diagnosis. "Is it about 20%?", "I heard that…", "you, Danuta or the owner?" are suggestions; "what share?", "who decides?" are questions. Check every question you write against this before saving.
- **Check identity.** When someone names a person, system or report, ask enough to be sure it is the same one we already have ("the Excel Paweł keeps — is that the returns sheet?"). Two names for one thing is a common error in the model.

For more techniques and phrasings: grep `internal/knowledge/challenger/` for the situation (e.g. "dlaczego teraz", "wątpliwość", "decydent", "pytania otwarte"). Name the technique in the question file so the FDE learns it.
