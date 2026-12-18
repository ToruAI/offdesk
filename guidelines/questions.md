# Questions

Goal: the FDE goes to a visit with 6–12 questions that close the most valuable gaps and open parts of the company we have not seen yet, phrased the way a good seller would ask. The FDE is an engineer, not a salesperson: the question file is their cheat sheet during the conversation, so every question carries its follow-ups.

## Two parts in every list: deepen and widen

The biggest risk is fixation: drilling one problem the first person mentioned while the rest of the company stays dark. Every list has both parts:

- **Deepen** (about two thirds): the problems with the most money at stake — baseline, frequency, cost of one occurrence, who owns it, which document shows it.
- **Widen** (at least 2–3 questions, and at least one of them among the first three): `WIDEN` gaps from `uv run python tools/render.py CLIENT --check` — departments where nobody asked what goes wrong, steps of the order path we have not walked, services without a known process, where the money comes from and goes.

At the first visit widen dominates (guidelines/first-visit.md). If the last two visits were only about one department, tell the FDE in your message (not only in the file) and put widen among the first three questions.

## From gaps to questions

1. Run `uv run python tools/render.py CLIENT --check` from the framework root (`CLIENT` is the client folder) and read the gaps. This reads `graph/` without writing it.
2. Pick the deepen gaps with the most money at stake, then the widen gaps.
3. Before writing, open `Graph(client / "graph", read_only=True)` for this read and use `find_nodes(type=TYPES.ENTITY)`, keeping nodes with `category: person`, to check what you know about the person you will meet: their role and influence decide what they can answer. Close the connection afterwards. Do not ask a warehouse worker about margins.
4. Write `questions/<date>-<who>.md`. When the day of the conversation is not set, leave the date out (`questions/<who>.md`): the stage treats such a file as the next conversation until every question is answered. Add the date by renaming the file once the day is known, at the latest when the conversation is saved as a source:

```markdown
# Visit <date> — <who> (<role>)
Goal of this visit: <one sentence: what we want to know after it>

## Deepen
### 1. <question in the client's language>
- if vague: <the follow-up, e.g. "ile razy w zeszłym tygodniu?" / "kiedy ostatnio? co wtedy kosztowało?">
- closes when: <what answer fills the gap, e.g. "a number per week + who counts it">
- gap: PROBLEM_UUID (powroty na poprawki) → baseline
- why it matters: without the baseline we cannot say how much is lost
- technique: <name of the technique, e.g. "commercial insight" / "liczba za przymiotnikiem">
- status: (after the visit) answered / partly / not asked

## Widen
### 7. ...

## Ask for documents
- <which report / export / invoice would turn a stated number into a document number>
```

Replace `PROBLEM_UUID` with the problem's UUID from the graph. Baseline is a problem property; a frequency or cost gap refers to its separate `value` UUID through `HAS_VALUE`, or to the missing component kind if no value exists.

Put the three questions that matter most first; a visit often ends early. If someone brushed a topic aside ("to nie jest problem"), do not drop it: ask the person who does that work, and put it among the first three. Every "next time ask" from the debrief and every missing baseline (what it was like before the problem) becomes a question in the next list. One question asks about one thing.

## How to ask (from the sales knowledge)

- **Lead with what we already know.** Start from a number or fact from the registry or earlier visits ("revenue grew 8%, result fell by half — what happened that year?"). It shows preparation and gets specific answers.
- **One concrete case, then frequency, then cost.** "When did it last happen? What happened then? How many times last month? What did that one cost?"
- **The number behind the adjective.** "Often" → "how many a week?". "Expensive" → "how much was the last one?". "Everybody" → "who exactly?"
- **Who counts it.** "Where do you see that number? Who could show it to us?" A person who counts is a source; a person who guesses is a lead.
- **Who decides, who suffers, who blocks.** Influence is a field on the person; ask it indirectly ("who has to agree if we change this?").
- **Ask for a document.** Store the quoted document as a `source` node and cite its UUID through `SOURCED_FROM` before changing a number's basis from `stated` to `document`. This alone does not make its verdict `confirmed`; independent verification still applies.
- **Do not suggest the answer and do not pitch a solution** during diagnosis. "Is it about 20%?", "I heard that…", "you, Danuta or the owner?" are suggestions; "what share?", "who decides?" are questions. Check every question you write against this before saving.
- **Check identity.** When someone names a person, system or report, ask enough to be sure it is the same one we already have ("the Excel Paweł keeps — is that the returns sheet?"). Two names for one thing is a common error in the model.

Name the technique in the question file so the FDE learns it.
