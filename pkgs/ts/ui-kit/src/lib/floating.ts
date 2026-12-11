// How floating content stays inside the window.
//
// Every anchored surface in the kit (popover, dropdown and context menus and
// their submenus, select, combobox, autocomplete, date picker, tooltip) is a
// Radix popper, and every one keeps to the window the same way:
//
// 1. Fit by moving. Radix flips the content to the other side and shifts it
//    along its edge when it would cross the window (`avoidCollisions`, on by
//    default), and keeps `FLOAT_EDGE` clear of the window's edges while it
//    does (`collisionPadding`).
// 2. Fit by shrinking. When moving is not enough, the content is capped to
//    the room the popper measured on its chosen side (`floatFit`), and a
//    scroller inside takes what is left over (`floatScroll`). A surface with
//    a head (a picker's search field) scrolls its list, not itself: the head
//    stays and the list, a flex child with `min-h-0`, gives up the height.
//
// The room is `--radix-popper-available-height` / `-width`: Radix sets it on
// the popper's wrapper for every primitive (the per primitive names, like
// `--radix-popover-content-available-height`, are aliases of it), so one
// recipe serves them all. It already leaves out the collision padding.
//
// The scroller is native, drawn with the kit's `scrollbar-thin`, not a
// ScrollArea: a ScrollArea cannot take a max height from outside (its
// viewport is `h-full` of an auto height box), and menus need their rows as
// the scroller's own children for the keyboard to bring them into view.
//
// A caller's own placement props and classes still win (they come later), so
// a surface that wants a tighter cap or another margin says so where it opens.

/**
 * Clear room between floating content and the window's edges, in px: the
 * spacing scale's `2` (8px), the tightest step that still reads as a margin.
 */
export const FLOAT_EDGE = 8;

/** Placement defaults for every Radix popper content in the kit. Spread first, so caller props win. */
export const floatPlacement = { collisionPadding: FLOAT_EDGE } as const;

/** Caps the content to the room the popper measured on its side. */
export const floatFit =
	"max-h-(--radix-popper-available-height) max-w-(--radix-popper-available-width)";

/**
 * The capped content scrolls itself: down, and sideways only when something
 * inside truly cannot wrap. For surfaces with no head to keep in place.
 */
export const floatScroll = "overflow-auto overscroll-contain scrollbar-thin";

/** As `floatScroll`, for lists of rows, which truncate rather than scroll sideways. */
export const floatScrollRows =
	"overflow-x-hidden overflow-y-auto overscroll-contain scrollbar-thin";

/**
 * The capped content is a column whose list scrolls under a fixed head. The
 * list carries `floatList`.
 */
export const floatColumn = "flex flex-col overflow-hidden";

/** The list in a `floatColumn`: gives up height to the cap and scrolls. */
export const floatList =
	"min-h-0 shrink overflow-x-hidden overflow-y-auto overscroll-contain scrollbar-thin";
