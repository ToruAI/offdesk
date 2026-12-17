# First visit: walk the company, find where it hurts

Goal: after the first visit we know how an order moves through the company (steps, who does each, in what system) and where along the way things go wrong. That is the map; problems hang on its steps. Do not value anything in depth yet; collect cases and names.

## The questions for visit one

Prepare `questions/<date>-<who>.md` in the usual format (questions.md; if the date is not set yet, name it `questions/<who>.md` and add the date later). Start the file with a short "Na start" block: consent to recording, and anything about the company identity to confirm. Then this core, adapted to the company:

1. **Opening from the registry** (one question): the number that stands out ("przychód płaski, wynik spadł o jedną czwartą — co się wydarzyło?"). Listen; it often names the first problem.
2. **The order path.** "Przeprowadź mnie przez jedno zamówienie, od pierwszego kontaktu klienta do pieniędzy na koncie." Then, at every step:
   - who does it (first name and role),
   - in what (system, Excel, paper, phone),
   - what goes wrong here, and when did it last happen,
   - what happens next (who gets it after).
   Typical steps: inquiry → offer → order → planning → purchase → production/warehouse → delivery/installation → invoice → payment → complaints.
3. **Pain in their words.** "Gdzie tracicie najwięcej czasu albo pieniędzy?" and "Co Pana najbardziej wkurza w tym tygodniu?" Ask for the last concrete case, not an opinion.
4. **Money.** "Z czego żyjecie najbardziej (produkty, kanały, klienci)? Jakie są trzy największe koszty?"
5. **People.** "Kto jeszcze powinien z nami porozmawiać? Kto zna liczby? Kto musi się zgodzić na zmianę?"
6. **Documents.** "Jakie raporty oglądacie co tydzień / co miesiąc? Czy możemy je zobaczyć?"
7. **Consent.** Before recording: ask, and note who agreed.

The FDE does not need to finish the list. The order path (2) matters most; if time runs short, skip the rest.

## After visit one

In after-visit.md, create graph-native sources in `<client>/graph/` with the full sanitized transcript, `kind: interview`, ISO `date`, `provenance`, and `consent: true`. Each step becomes a `process` node with `journey_step` (1, 2, 3 … in order). Use person → `OWNS` → process and process → `USES` → system. Every "goes wrong here" becomes a `problem` with `AFFECTS` → that step, even without a value yet. Create nodes through `Graph.add_node` and links through `Graph.link_node`, citing source UUIDs and exact quotes; set `first_hand` only for direct confirmation. Use first names and roles only. All proposals start `review: proposed`; approval does not verify numbers. The map then shows steps, owners, systems, and problems.

Gaps in the walk (a step nobody could describe, a step with "somebody does it") are questions for visit two, addressed to the person who does that step.
