# pkgs/ts

The TypeScript half of [Nu](https://nustack.dev). One npm workspace, two packages.

| Directory | Published as | What |
| --- | --- | --- |
| [`nu-ui`](nu-ui/README.md) | `@nustackdev/nu-ui` (npm) | The wire protocol, the tree store, the React hooks over it, and a component for every `ui.*Ref` |
| `nudle` | not published to npm | The nudle app. Its vite output ships as the `nudle` wheel from `pkgs/nudle` |

The components, tokens and fonts are not here. They come from [softstone](https://github.com/nustackdev/softstone), `@softstone/ui` on npm. If a node needs a component that is missing, it goes there first.

## Working here

```bash
make web-install    # npm install across the workspace
make web-dev        # vite dev server, HMR, ws proxy to :8080
make web-build      # build the app into nudle/dist
```

Or from this directory:

```bash
npm run typecheck                           # types, both packages
npm run check                               # biome
npm test --workspace @nustackdev/nu-ui      # unit tests, some in a real Firefox
npm run storybook --workspace @nustackdev/nu-ui
```

nudle takes `nu-ui` the way any app does: built, from its `dist/`. The `dev`, `build` and `test` scripts of nudle build it first. After an edit in `nu-ui`, run `npm run build --workspace @nustackdev/nu-ui` and a running dev server picks it up. Storybook reads the source and needs no build.

A page needs one copy of react, of `@softstone/ui` and of `@nustackdev/nu-ui`: hooks, contexts and the tree store live in them. That is why the first two are peers of `nu-ui`, and why this is one workspace.

## Releasing

See [RELEASING.md](RELEASING.md).
