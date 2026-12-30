// Every node type nu ships, registered on import.
//
// The registry is closed by default: adding a type means dropping a module
// under one of the group folders and adding a line to that group's barrel.
// The groups are the component families of @softstone/ui. The modules at this level are shared
// by several groups: the layout model, the control and draft helpers, the
// input chrome and the wire adapters.
// A type that lives in a downstream package (nuspace, an app) calls
// `register` from the tree barrel at boot instead.

import { type NodeEntry, register } from "../tree";
import { actionsEntries } from "./actions";
import { captureEntries } from "./capture";
import { choiceEntries } from "./choice";
import { contentEntries } from "./content";
import { dataEntries } from "./data";
import { withInputChrome } from "./input-chrome";
import { inputsEntries } from "./inputs";
import { layoutEntries } from "./layout";
import { mediaEntries } from "./media";
import { navEntries } from "./nav";
import { overlaysEntries } from "./overlays";
import { pickersEntries } from "./pickers";
import { statusEntries } from "./status";

export {
	type MarkdownEntry,
	type MarkdownListener,
	type MarkdownRegistration,
	markdownAt,
	registerMarkdown,
	subscribeMarkdown,
} from "./content/markdown";
export { LensColumns, type LensColumnsProps } from "./data/lens/columns";
export type { Column as LensColumn, Entry as LensEntry } from "./data/lens/types";

const entries: Record<string, NodeEntry> = {
	...actionsEntries,
	...inputsEntries,
	...choiceEntries,
	...pickersEntries,
	...captureEntries,
	...contentEntries,
	...statusEntries,
	...dataEntries,
	...layoutEntries,
	...navEntries,
	...mediaEntries,
	...overlaysEntries,
};

/** Every type, each input with the focus op and bare-control errors (./input-chrome.tsx). */
export const nodeEntries: Record<string, NodeEntry> = Object.fromEntries(
	Object.entries(entries).map(([name, entry]) => [name, withInputChrome(entry)]),
);

for (const [type, entry] of Object.entries(nodeEntries)) register(type, entry);
