// BottomBar's one decision, as a plain function: whether an item is the
// place on screen. The bar (./bottom-bar.tsx) only draws it.
//
// The same rule a nav item follows (../../nodes/structural/nav-item.tsx):
// `active` true or false is what it says; unset, an item with an href is
// active while the page's pathname is the href's or under it ("/docs" on
// "/docs/intro"), unless `exact`. "/" only ever matches itself. The matcher
// is the kit's one, `matchesPath`. An item with no href (a toggle) is active
// only when told.

import { matchesPath } from "../../tree/history";

export type ItemActivity = {
	active?: boolean;
	href?: string;
	exact?: boolean;
};

/** Whether the item is the place on screen, the page at `pathname`. */
export function itemActive(
	{ active, href, exact = false }: ItemActivity,
	pathname: string,
): boolean {
	if (active !== undefined) return active;
	if (!href) return false;
	return matchesPath(href, pathname, exact);
}
