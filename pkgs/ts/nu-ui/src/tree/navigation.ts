// History as softstone's router.
//
// Some softstone components read the page's path, go back, or keep their open
// state as a mark on a history entry. The page has one writer of its history,
// ours, so an app hands it to them once, at its root:
//
//   <NavigationProvider value={historyNavigation}>

import type { NavigationAdapter } from "@softstone/ui";
import { History } from "./history";

/** What `NavigationProvider` of `@softstone/ui` takes, backed by `History`. */
export const historyNavigation: NavigationAdapter = {
	subscribe: (listener) => History.subscribe(listener),
	path: () => History.current().path,
	canGoBack: () => History.canGoBack(),
	back: () => History.back(),
	hasMark: (key) => History.mark(key) !== undefined,
	pushMark: (key) => {
		History.pushMark(key);
	},
	dropMark: (key) => History.dropMark(key),
};
