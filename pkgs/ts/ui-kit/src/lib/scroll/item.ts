// Scroll items: how a scroll box marks its items, the one thing the scroll
// pieces share.
//
// Every item a scroll box holds carries its key on its outermost element as
// `data-key`. `WindowedList` (../../components/layout/windowed-list.tsx)
// puts it on the box it wraps each item in; a list drawn plainly puts it on
// each item itself with `itemKeyProps`. `useScrollAnchor` (./anchor.ts)
// finds the items by it, so it works the same with or without windowing.
// A `data-key` inside another one is part of that item, not an item.

import type * as React from "react";

/** The attribute an item's key sits on. */
export const ITEM_KEY_ATTR = "data-key";

/** The attributes that mark an element as the item of `key`. */
export function itemKeyProps(key: React.Key): { "data-key": string } {
	return { [ITEM_KEY_ATTR]: String(key) } as { "data-key": string };
}
