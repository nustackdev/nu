// Drawer -- edge panel over the page, children as its body. Dialog's sibling
// for inspectors and side panels, on both devices.
//
// Server-owned `open` / `title`, plus `side` (left or right) and
// `dismissible`, all plain props merged by the default `write`. The child at
// segment "header" draws in the title's place, for a heading that is more
// than a string; the drawer only places it, in a box that takes the width and
// lets its child shrink, kept clear of the close button. That box is the
// drawer's labelled title, so the drawer is named by its text. Python names
// it `drawer.header`; every other child is the body. Layout (`../layout-model.tsx`):
// the drawer is `width` wide (440px unless set) and always the full height,
// so the height props are dropped; `padding` replaces its pad,
// and the body speaks a stack's layers (`gap` 4, `justify`, `align`,
// `divided`, the per child maps).
// When the user dismisses (backdrop, Escape, a swipe, the close button) and
// `dismissible` is true, the drawer closes in this tab and emits `change`
// with `value: false`, the same as Dialog; a read answers whether it is open.
//
// Composes the kit Drawer (Radix Dialog under the hood): portal, scrim, focus
// trap, Esc, swipe and focus restore come from it, and so do the slide
// (`slow`, no fade), pad 20 and radius `xl`. We own the header, the body and
// the emit. The body scrolls on its own under the header and stacks its
// children under a block flow.

import { useCallback } from "react";
import {
	DrawerContent,
	DrawerHeader,
	Drawer as DrawerPrimitive,
	DrawerTitle,
	DrawerTitleBox,
} from "../../components/overlays/drawer";
import { cn } from "../../lib/utils";
import {
	EVENTS,
	type NodeEntry,
	type NodeProps,
	SlotView,
	useBoolProp,
	useChildren,
	useEmit,
	useEnumProp,
	useSetProps,
	useStringProp,
} from "../../tree";
import {
	childHandlers,
	flowClasses,
	flowStyle,
	type LayoutDefaults,
	StackChildren,
	useLayout,
} from "../layout-model";
import { overlayStyle, readOpen } from "./dialog";

const SIDES = ["left", "right"] as const;
const DEFAULTS: LayoutDefaults = { gap: 4, justify: "start", align: "stretch" };
const HEADER = "header";
const SLOTS: ReadonlySet<string> = new Set([HEADER]);

function DrawerView({ path }: NodeProps) {
	const open = useBoolProp(path, "open");
	const title = useStringProp(path, "title");
	const side = useEnumProp(path, "side", SIDES, "right");
	const layout = useLayout(path, DEFAULTS);
	const dismissible = useBoolProp(path, "dismissible", true);
	const hasHeader = useChildren(path).includes(HEADER);
	const emit = useEmit(path);
	const setProps = useSetProps(path);

	// A dismiss closes in this tab and tells the program, like a Collapsible
	// toggle. A later write of `open: true` opens it again.
	const onOpenChange = useCallback(
		(next: boolean) => {
			if (next) return;
			if (!dismissible) return;
			setProps({ open: false });
			emit(EVENTS.change, { value: false });
		},
		[dismissible, emit, setProps],
	);

	return (
		<DrawerPrimitive open={open} onOpenChange={onOpenChange}>
			<DrawerContent
				data-node="drawer"
				side={side}
				showClose={dismissible}
				swipe={dismissible}
				aria-describedby={undefined}
				width={layout.size?.width}
				style={overlayStyle(layout, ["width", "height", "minHeight", "maxHeight"])}
			>
				{/* Radix needs a title to name the dialog; an untitled drawer keeps one for screen readers. */}
				<DrawerHeader className={cn(!title && !hasHeader && "sr-only", dismissible && "pr-8")}>
					{hasHeader ? (
						<DrawerTitleBox>
							<SlotView path={path} segment={HEADER} />
						</DrawerTitleBox>
					) : (
						<DrawerTitle>{title || "Drawer"}</DrawerTitle>
					)}
				</DrawerHeader>
				<div
					className={cn(
						"-mx-5 -my-1 flex min-h-0 flex-1 flex-col px-5 py-1",
						flowClasses(layout, "column", { padding: false }),
						!layout.scroll && "overflow-y-auto",
					)}
					style={flowStyle({ ...layout, size: undefined })}
				>
					<StackChildren path={path} layout={layout} skip={SLOTS} />
				</div>
			</DrawerContent>
		</DrawerPrimitive>
	);
}

export const DrawerNode: NodeEntry = {
	component: DrawerView,
	handlers: childHandlers,
	reads: { "": readOpen },
};
