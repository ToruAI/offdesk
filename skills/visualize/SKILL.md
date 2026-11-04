---
name: visualize
description: Generate an offline client view after model updates.
---

# Visualize a client model

After processing each conversation, adding source-backed cards or correcting a
model, regenerate the view so the human steward has something current to show.

From the framework checkout:

```sh
python3 fde.py --client ../clients/<name> check
python3 fde.py --client ../clients/<name> build --output ../clients/<name>/view.html
```

Keep the model and HTML outside the framework repository. Never copy real client
cards into examples or tests. Use the client's own labels; keep unknown estimates
unknown. A view is not evidence of acceptance, confirmed diagnosis or savings.

Open the HTML locally, check long labels and graph neighbors, and inspect a
screenshot before sharing it with the steward. Report the HTML path and any open
valuation gaps. Do not publish or send client data without explicit permission.
