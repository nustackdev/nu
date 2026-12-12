// Overlay behavior parts: how surfaces open, follow their root, and move.
// Internal to the kit, never exported from the root entry.
//
//   useControllable  a value the caller may own (`value`) or leave to us
//                    (`defaultValue`), every change reported. The one copy
//                    behind every overlay's open state and every picker's value
//   useOpenState     useControllable for `open`, or bound to a history mark
//   useHistoryMark   open while the history entry carries a mark: back closes
//   createTouchMode  a root's choice (sheet or not) its parts follow
//   GrabHandle       the bar on top of a bottom sheet
//   useKeyboardLift  rides a bottom surface up with the on-screen keyboard
//   withoutPlacement drops anchored placement props a sheet has no use for
//   withoutWidth     drops a width from a style, for a surface the window's width
//   touchLabel       the one default accessible name scheme for sheets
//
// Two behaviors are shared with code that is not an overlay and stay in lib:
// the swipe to dismiss (`useSwipeDismiss`, ../../../lib/gestures.ts, also the
// tray's) and the portal container (`usePortalContainer`, ../../../lib/portal.ts,
// also provided by a full screen video). Every overlay content takes a
// `container` prop and passes it through `usePortalContainer`, on both devices.

import * as React from "react";

import { useOnScreenKeyboard } from "../../../lib/on-screen-keyboard";
import { useTouch } from "../../../lib/touch";
import { cn } from "../../../lib/utils";
import { History, useMark } from "../../../tree/history";

/**
 * A value the caller may control. `value` wins when given, our own state
 * otherwise (starting at `defaultValue`); every change is reported to
 * `onChange`, controlled or not.
 */
export function useControllable<T>(
	value: T | undefined,
	defaultValue: T,
	onChange?: (next: T) => void,
): [T, (next: T) => void] {
	const [own, setOwn] = React.useState(defaultValue);
	const controlled = value !== undefined;
	const set = React.useCallback(
		(next: T) => {
			if (!controlled) setOwn(next);
			onChange?.(next);
		},
		[controlled, onChange],
	);
	return [controlled ? (value as T) : own, set];
}

// Hooks run whatever the props: with no mark, the read is a key no entry carries.
const NO_MARK = "";

/**
 * Open while the history entry carries `mark`. Opening pushes the entry again
 * with it, closing leaves it (`History.pushMark`, `History.dropMark`, see
 * ../../../tree/history.ts), so the system back closes the surface and
 * nothing keeps a flag in step with the url.
 */
export function useHistoryMark(mark: string | undefined): [boolean, (next: boolean) => void] {
	const marked = useMark(mark ?? NO_MARK) !== undefined;
	const set = React.useCallback(
		(next: boolean) => {
			if (!mark) return;
			if (next) History.pushMark(mark);
			else History.dropMark(mark);
		},
		[mark],
	);
	return [Boolean(mark) && marked, set];
}

export interface OpenStateProps {
	open?: boolean;
	defaultOpen?: boolean;
	onOpenChange?: (open: boolean) => void;
	/** Bind the open state to a history mark instead (`useHistoryMark`). */
	mark?: string;
}

/** An overlay's open state: the caller's, ours, or a history mark's. */
export function useOpenState({
	open,
	defaultOpen,
	onOpenChange,
	mark,
}: OpenStateProps): [boolean, (next: boolean) => void] {
	const [held, setHeld] = useControllable(open, defaultOpen ?? false, onOpenChange);
	const [marked, setMarked] = useHistoryMark(mark);
	const setFromMark = React.useCallback(
		(next: boolean) => {
			setMarked(next);
			onOpenChange?.(next);
		},
		[setMarked, onOpenChange],
	);
	return mark ? [marked, setFromMark] : [held, setHeld];
}

/**
 * A root's choice its parts follow: whether this overlay renders as a bottom
 * sheet. The root provides it, so a part reads what its own root chose (a
 * `sheet={false}` dialog stays a dialog in touch mode, a part under a nested
 * TouchProvider still matches its root); outside a root, the touch mode
 * decides. One context per family, so a menu inside a dialog reads its menu.
 */
export function createTouchMode(): {
	Provider: React.Provider<boolean | undefined>;
	useSheet: () => boolean;
} {
	const Context = React.createContext<boolean | undefined>(undefined);
	function useSheet(): boolean {
		const touch = useTouch();
		return React.useContext(Context) ?? touch;
	}
	return { Provider: Context.Provider, useSheet };
}

/** The bar on top of a bottom surface: what says it drags. */
export function GrabHandle({ className, slot }: { className?: string; slot?: string }) {
	return (
		<div
			aria-hidden="true"
			data-slot={slot}
			className={cn("mx-auto mt-2 mb-2 h-1 w-9 shrink-0 rounded-full bg-border-strong", className)}
		/>
	);
}

/**
 * A bottom surface up with the on-screen keyboard
 * (../../../lib/on-screen-keyboard.ts): lifted by what the keyboard covers, at
 * most 90% of what is left above it, no safe area under it (the keyboard is
 * there instead). `style` is undefined while the keyboard is down.
 */
export function useKeyboardLift(enabled = true): {
	lifted: boolean;
	style: React.CSSProperties | undefined;
} {
	const keyboard = useOnScreenKeyboard(enabled);
	if (!keyboard.inset) return { lifted: false, style: undefined };
	return {
		lifted: true,
		style: {
			bottom: keyboard.inset,
			maxHeight: Math.round(keyboard.visible * 0.9),
			paddingBottom: 0,
		},
	};
}

// What an anchored content (Radix popover or menu) takes that a sheet does
// not: placement, the keyboard loop, forced mounting.
type PlacementProps =
	| "side"
	| "sideOffset"
	| "align"
	| "alignOffset"
	| "avoidCollisions"
	| "collisionBoundary"
	| "collisionPadding"
	| "arrowPadding"
	| "sticky"
	| "hideWhenDetached"
	| "updatePositionStrategy"
	| "loop"
	| "forceMount";

/** An anchored content's props without placement, so none reach a sheet's DOM. */
export function withoutPlacement<T extends object>(props: T): Omit<T, PlacementProps> {
	const {
		side: _side,
		sideOffset: _sideOffset,
		align: _align,
		alignOffset: _alignOffset,
		avoidCollisions: _avoidCollisions,
		collisionBoundary: _collisionBoundary,
		collisionPadding: _collisionPadding,
		arrowPadding: _arrowPadding,
		sticky: _sticky,
		hideWhenDetached: _hideWhenDetached,
		updatePositionStrategy: _updatePositionStrategy,
		loop: _loop,
		forceMount: _forceMount,
		...rest
	} = props as T & Record<PlacementProps, unknown>;
	return rest;
}

/**
 * A style without its width: a surface the window's width (a sheet) would be
 * pulled off the window's edges by one. The rest (a height) stays.
 */
export function withoutWidth(
	style: React.CSSProperties | undefined,
): React.CSSProperties | undefined {
	if (!style) return style;
	const { width: _width, minWidth: _minWidth, maxWidth: _maxWidth, ...rest } = style;
	return rest;
}

/** The default accessible name of each kind of sheet. */
const TOUCH_LABELS = {
	/** Actions: DropdownMenu, ContextMenu. */
	menu: "Menu",
	/** A list of values to pick from: Select, Combobox, Autocomplete, pickers. */
	options: "Options",
	/** Free content: Popover. */
	panel: "Panel",
	/** CommandPalette. */
	commands: "Command palette",
} as const;

/**
 * A sheet's accessible name: the caller's `aria-label`, else the field's
 * placeholder (a picker names its sheet after what it asks for), else the
 * name of its kind. One scheme for every overlay that becomes a sheet.
 */
export function touchLabel(
	kind: keyof typeof TOUCH_LABELS,
	own?: string,
	placeholder?: string,
): string {
	return own || placeholder || TOUCH_LABELS[kind];
}

/** A length as CSS: a number is px, text passes as written. */
export function lengthCss(value: number | string | undefined): string | undefined {
	return typeof value === "number" ? `${value}px` : value;
}
