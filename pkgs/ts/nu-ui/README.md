# @nustackdev/nu-ui

What connects a browser to `nustd.ui`, the ui fabric of [Nu](https://nustack.dev). A Python program writes a tree of refs, this package holds that tree in the page and draws it with [softstone](https://github.com/nustackdev/softstone) components.

To run a Nu app you do not need it: `pip install "nustd[ui]"` brings nudle, a ready app built on it. Take it to build an app of your own around the tree.

```sh
npm install @nustackdev/nu-ui @softstone/ui react react-dom
```

| Entry | What |
| --- | --- |
| `@nustackdev/nu-ui` | the wire protocol, the tree store, the hooks, `NodeView`, `History` |
| `@nustackdev/nu-ui/nodes` | every `ui.*Ref` as a node type. Importing it registers them |
| `@nustackdev/nu-ui/styles.css` | the classes only nodes use |

## Styles

Softstone first, then this one:

```css
@import "@softstone/ui/reset.css";
@import "@softstone/ui/styles.css";
@import "@nustackdev/nu-ui/styles.css";
```

With Tailwind in the app, its own reset takes the place of `reset.css`:

```css
@import "@softstone/ui/styles.css";
@import "@nustackdev/nu-ui/styles.css";
@import "@softstone/ui/theme.css";
@import "tailwindcss";
```

## Drawing the tree

```tsx
import { AnchorCatcher, BareCell, historyNavigation, NodeChildren } from "@nustackdev/nu-ui";
import "@nustackdev/nu-ui/nodes";
import { NavigationProvider } from "@softstone/ui";

export function App() {
	return (
		<NavigationProvider value={historyNavigation}>
			<AnchorCatcher>
				<NodeChildren path={[]} cell={BareCell} />
			</AnchorCatcher>
		</NavigationProvider>
	);
}
```

`historyNavigation` gives softstone's components our `History`, so the page has one writer of its history. The socket is the app's: decode a frame, hand it to `tree.dispatch`, and send what `tree.setSender` gets. nudle does it in [connect.ts](https://github.com/nustackdev/nu/blob/main/pkgs/ts/nudle/src/connect.ts).
