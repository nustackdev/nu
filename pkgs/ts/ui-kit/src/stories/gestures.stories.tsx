import type { Meta, StoryObj } from "@storybook/react-vite";
import { useRef, useState } from "react";
import { Button } from "../components/actions/button";
import { useLongPress, useSwipeDismiss } from "../lib/gestures";

// The kit's touch gestures (../lib/gestures.ts). Pointer events, so a
// mouse drives them the same as a finger: hold the card still for half a
// second, or drag the panel left past a third of its width (or flick it).

function LongPressDemo() {
	const [count, setCount] = useState(0);
	const [taps, setTaps] = useState(0);
	const press = useLongPress(() => setCount((n) => n + 1));
	return (
		<div className="flex max-w-sm flex-col gap-3 p-4">
			<button
				type="button"
				{...press}
				onClick={() => setTaps((n) => n + 1)}
				className="rounded-lg border border-border-default bg-bg-elevated p-6 text-left text-text-primary"
			>
				Hold me
			</button>
			<p className="text-sm text-text-secondary">
				Long-presses {count}, taps {taps}. The tap that ends a long-press is not counted.
			</p>
		</div>
	);
}

export const LongPress: StoryObj = {
	render: () => <LongPressDemo />,
	globals: { touch: "on" },
};

const ROWS = Array.from({ length: 30 }, (_, i) => `Row ${i + 1}`);

function SwipeDismissDemo() {
	const [open, setOpen] = useState(true);
	const ref = useRef<HTMLDivElement>(null);
	useSwipeDismiss(ref, { edge: "left", enabled: open, onDismiss: () => setOpen(false) });
	return (
		<div className="relative h-96 max-w-sm overflow-hidden p-4">
			{open ? (
				<div
					ref={ref}
					className="h-full overflow-y-auto rounded-lg border border-border-default bg-bg-elevated p-4 transition-transform duration-base"
				>
					<p className="mb-3 text-sm text-text-secondary">
						Swipe left to dismiss. Scroll still scrolls.
					</p>
					{ROWS.map((row) => (
						<p key={row} className="py-2 text-text-primary">
							{row}
						</p>
					))}
				</div>
			) : (
				<Button variant="secondary" onClick={() => setOpen(true)}>
					Bring it back
				</Button>
			)}
		</div>
	);
}

export const SwipeDismiss: StoryObj = {
	render: () => <SwipeDismissDemo />,
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "Docs/Gestures",
};

export default meta;
