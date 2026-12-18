# offdesk (npm)

Evidence-backed company graphs for forward deployed engineers, on an embedded [Relate](https://relatedb.ai/) graph.

This npm package is a thin launcher: it runs the `offdesk` Python package with [`uv`](https://docs.astral.sh/uv/) (`uvx offdesk`), pinned to the same version.

```bash
npx offdesk demo      # copy the English demo client and open the live screen
npx offdesk --help
```

If `uv` is missing, the command prints how to install it. Full documentation: https://github.com/ToruAI/offdesk
