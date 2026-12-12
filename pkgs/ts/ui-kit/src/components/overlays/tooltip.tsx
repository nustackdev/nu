// Tooltip primitive: hover/focus hint anchored to a trigger.
// Design refs:
//   primitives.md    §Tooltip (parts, sizes, motion)
//   palette.md       backgrounds (bg-bg-elevated)
//   space-radius.md  §Density Tooltip (pad 4x8, radius `sm`, text-xs)
//   motion.md        §3 Tooltip (`duration-base` fade+scale-96)
//   a11y.md          §3 Tooltip (trigger-focus opens, Esc dismisses)
//
// Kit overrides the Radix 300ms default to 200ms (primitives.md §Tooltip);
// mount TooltipProvider once near the app root.
//
// In touch mode (../../lib/touch.ts) a tooltip never opens: there is no
// hover to ask for it, and a hint that pops up on a tap or a focus covers
// what the finger is on. The parts still render, so a trigger keeps its
// element and handlers; what a label must say is written inline instead.
//
// `overflow` mode: the full text of a truncated label, shown only while the
// ellipsis is actually hiding some of it. Whether the text is cut off is read
// when the tooltip would start opening (`canOpen`), not on every render, so a
// resize or a rename needs nothing to keep it right. The measured box is the
// trigger or any element inside it, so a link whose inner span carries the
// ellipsis works the same as a bare span. A `right` tooltip that would run off
// the window opens below instead: Radix only ever flips to the opposite side,
// and left of a sidebar is off screen too.
//
// `disabled` refuses to open, and closes an open tooltip (a row being
// dragged): a drag that starts under it does not bring it back once it ends.

import { Tooltip as TooltipPrimitive } from "radix-ui";
import * as React from "react";

import { floatPlacement } from "../../lib/floating";
import { usePortalContainer } from "../../lib/portal";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";

// Content box geometry, for the overflow mode to size a tooltip before it
// opens. Kept in step with TooltipContent's classes: px-2 plus a 1px border a
// side, max-w-xs, and the default side offset.
const TOOLTIP_CHROME_PX = 18;
const TOOLTIP_MAX_PX = 320;
const TOOLTIP_SIDE_OFFSET = 4;

/** The first box under `trigger`, itself included, that cuts its text off. */
function truncatedIn(trigger: HTMLElement | null): Element | null {
	if (!trigger) return null;
	if (trigger.scrollWidth > trigger.clientWidth) return trigger;
	for (const el of trigger.querySelectorAll("*")) {
		if (el.scrollWidth > el.clientWidth) return el;
	}
	return null;
}

/** Whether a tooltip for `text` fits to the right of `trigger`. */
function fitsRight(trigger: HTMLElement, text: Element): boolean {
	const width = Math.min(text.scrollWidth + TOOLTIP_CHROME_PX, TOOLTIP_MAX_PX);
	const right = trigger.getBoundingClientRect().right + TOOLTIP_SIDE_OFFSET + width;
	return right <= document.documentElement.clientWidth;
}

// Kit tooltips are hints, never interactive, so their content is not
// hoverable. Radix's hoverable content keeps a tooltip open while the pointer
// crosses a grace area from the trigger toward the content, and counts the
// pointer as in transit meanwhile, which blocks every other trigger from
// opening. Under a row of adjacent controls with tooltips below them, that
// area covers the neighbours: moving from one control to the next leaves the
// first tooltip up and the next one shut until the pointer happens to leave
// the area. Not hoverable, leaving a trigger closes its tooltip, and the next
// one opens at once inside the skip window.
function TooltipProvider({
	delayDuration = 800,
	skipDelayDuration = 300,
	disableHoverableContent = true,
	...props
}: React.ComponentProps<typeof TooltipPrimitive.Provider>) {
	return (
		<TooltipPrimitive.Provider
			data-slot="tooltip-provider"
			delayDuration={delayDuration}
			skipDelayDuration={skipDelayDuration}
			disableHoverableContent={disableHoverableContent}
			{...props}
		/>
	);
}

// Refusing to open, done before Radix starts its timer.
//
// A controlled tooltip that refuses in `onOpenChange` is too late: by then
// Radix has told the provider a tooltip opened, which turns off the delay for
// every tooltip under it, and since the refused one never closes the provider
// never starts the timer that turns it back on. Every tooltip after that opens
// instantly. `canOpen` is asked on the trigger's pointer move and focus
// instead, and a no cancels the event before Radix sees it, so a refused
// tooltip never starts opening and the provider is never told. Every refusal
// goes through it.
interface TooltipState {
	/** Asked before the tooltip starts opening; false keeps it shut. */
	canOpen?: () => boolean;
	/** Overflow mode: the trigger's node, measured as it opens. */
	triggerRef?: (el: HTMLElement | null) => void;
	/** Overflow mode: a `right` tooltip that would run off the window opens below. */
	rightToBottom?: boolean;
}
const TooltipContext = React.createContext<TooltipState>({});

export type TooltipProps = React.ComponentProps<typeof TooltipPrimitive.Root> & {
	/** Asked before the tooltip starts opening; false keeps it shut. */
	canOpen?: () => boolean;
	/** Open only while the trigger's text is cut off by its ellipsis. */
	overflow?: boolean;
	/** Refuse to open, and close if open. */
	disabled?: boolean;
};

function Tooltip({ canOpen, overflow, disabled, ...props }: TooltipProps) {
	const touch = useTouch();
	if (touch) {
		// Held shut and never asked: neither `open` nor `onOpenChange` reach it.
		const { open: _open, defaultOpen: _defaultOpen, onOpenChange: _onOpenChange, ...rest } = props;
		return <TooltipPrimitive.Root data-slot="tooltip" {...rest} open={false} />;
	}
	if (overflow) return <OverflowRoot canOpen={canOpen} disabled={disabled} {...props} />;
	if (disabled) {
		const { open: _open, defaultOpen: _defaultOpen, ...rest } = props;
		return (
			<TooltipContext.Provider value={{ canOpen: () => false }}>
				<TooltipPrimitive.Root data-slot="tooltip" {...rest} open={false} />
			</TooltipContext.Provider>
		);
	}
	return (
		<TooltipContext.Provider value={{ canOpen }}>
			<TooltipPrimitive.Root data-slot="tooltip" {...props} />
		</TooltipContext.Provider>
	);
}

// The overflow mode's root: it owns the open state, so it can measure the
// trigger as it opens and pick the side.
function OverflowRoot({
	canOpen: callerCanOpen,
	disabled = false,
	open: _open,
	defaultOpen: _defaultOpen,
	onOpenChange,
	...props
}: Omit<TooltipProps, "overflow">) {
	const trigger = React.useRef<HTMLElement | null>(null);
	const triggerRef = React.useCallback((el: HTMLElement | null) => {
		trigger.current = el;
	}, []);
	const [open, setOpen] = React.useState(false);
	const [rightToBottom, setRightToBottom] = React.useState(false);

	React.useEffect(() => {
		if (disabled) setOpen(false);
	}, [disabled]);

	const canOpen = React.useCallback(
		() =>
			!disabled &&
			truncatedIn(trigger.current) !== null &&
			(callerCanOpen === undefined || callerCanOpen()),
		[disabled, callerCanOpen],
	);

	// Only placement is decided here: whether to open at all is `canOpen`.
	const change = React.useCallback(
		(next: boolean) => {
			const el = trigger.current;
			const text = next ? truncatedIn(el) : null;
			if (el && text) setRightToBottom(!fitsRight(el, text));
			setOpen(next);
			onOpenChange?.(next);
		},
		[onOpenChange],
	);

	const state = React.useMemo(
		() => ({ canOpen, triggerRef, rightToBottom }),
		[canOpen, triggerRef, rightToBottom],
	);
	return (
		<TooltipContext.Provider value={state}>
			<TooltipPrimitive.Root
				data-slot="tooltip"
				{...props}
				open={open && !disabled}
				onOpenChange={change}
			/>
		</TooltipContext.Provider>
	);
}

function TooltipTrigger({
	onPointerMove,
	onFocus,
	ref,
	...props
}: React.ComponentProps<typeof TooltipPrimitive.Trigger>) {
	const { canOpen, triggerRef } = React.useContext(TooltipContext);
	// The overflow mode measures the trigger; the caller's ref gets it too.
	const setRef = React.useCallback(
		(el: HTMLButtonElement | null) => {
			triggerRef?.(el);
			if (typeof ref === "function") ref(el);
			else if (ref) ref.current = el;
		},
		[triggerRef, ref],
	);
	return (
		<TooltipPrimitive.Trigger
			data-slot="tooltip-trigger"
			ref={setRef}
			onPointerMove={(e) => {
				onPointerMove?.(e);
				if (!e.defaultPrevented && canOpen && !canOpen()) e.preventDefault();
			}}
			onFocus={(e) => {
				onFocus?.(e);
				if (!e.defaultPrevented && canOpen && !canOpen()) e.preventDefault();
			}}
			{...props}
		/>
	);
}

type TooltipContentProps = React.ComponentProps<typeof TooltipPrimitive.Content> & {
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
};

function TooltipContent({
	className,
	side,
	sideOffset = TOOLTIP_SIDE_OFFSET,
	container,
	children,
	...props
}: TooltipContentProps) {
	const touch = useTouch();
	const portal = usePortalContainer(container);
	const { rightToBottom } = React.useContext(TooltipContext);
	if (touch) return null;
	return (
		<TooltipPrimitive.Portal container={portal}>
			<TooltipPrimitive.Content
				data-slot="tooltip-content"
				{...floatPlacement}
				side={side === "right" && rightToBottom ? "bottom" : side}
				sideOffset={sideOffset}
				className={cn(
					// Inside the window (../../lib/floating.ts): never wider than the
					// room beside it, never taller. A hint is not hoverable, so it
					// cannot scroll; what is past the cap is clipped.
					"z-50 px-2 py-1 rounded-sm overflow-hidden",
					"max-w-[min(20rem,var(--radix-popper-available-width))]",
					"max-h-(--radix-popper-available-height)",
					"bg-bg-elevated text-text-primary border border-border-default shadow-floating",
					"text-xs leading-tight break-words",
					"data-[state=delayed-open]:animate-in data-[state=closed]:animate-out",
					"data-[state=delayed-open]:fade-in-0 data-[state=closed]:fade-out-0",
					"data-[state=delayed-open]:zoom-in-95 data-[state=closed]:zoom-out-95",
					"data-[state=delayed-open]:duration-base data-[state=closed]:duration-base",
					"data-[state=delayed-open]:ease-out data-[state=closed]:ease-in",
					className,
				)}
				{...props}
			>
				{children}
			</TooltipPrimitive.Content>
		</TooltipPrimitive.Portal>
	);
}

export { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger };
