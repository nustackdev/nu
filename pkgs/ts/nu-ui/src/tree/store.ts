// The page's tree store instance, wired to the type registry.
//
// The store itself is react-free and lives in core. This is the single
// browser-wide instance; the React bindings over it are in hooks.ts.

import { createTreeStore, type ReaderCount } from "../core";
import { resolve } from "./registry";

export const tree = createTreeStore({ resolve });

/**
 * Dev only: who reads where in this store, the most read paths first. What
 * to call from the console or a test when a redraw or a leak needs
 * explaining. Empty in a production build.
 */
export function inspectReaders(): ReaderCount[] {
	if (process.env.NODE_ENV === "production") return [];
	return tree
		.readers()
		.sort((a, b) => b.node + b.children + b.each - (a.node + a.children + a.each));
}
