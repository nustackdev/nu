import type { Meta, StoryObj } from "@storybook/react-vite";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useScrollAnchor } from "../../lib/scroll/anchor";
import { useEdgeLoader } from "../../lib/scroll/edge-loader";
import { Button } from "../actions/button";
import { WindowedList, type WindowedListHandle } from "./windowed-list";

const KEYS = Array.from({ length: 100_000 }, (_, i) => `row-${i}`);

/** A height per row that differs, fixed for a row, so the sums are real ones. */
const lines = (i: number) => 1 + ((i * 7) % 5);

function Row({ index }: { index: number }) {
	return (
		<div className="px-3 py-1.5">
			<div className="rounded-sm border border-border-subtle bg-bg-surface px-3 py-2 text-sm text-text-primary">
				<div className="font-mono text-xs text-text-muted">#{index}</div>
				{Array.from({ length: lines(index) }, (_, j) => (
					// biome-ignore lint/suspicious/noArrayIndexKey: fixed lines of a row.
					<div key={j}>
						Line {j + 1} of row {index}
					</div>
				))}
			</div>
		</div>
	);
}

/** Mounted rows only: scroll anywhere in 100000 rows of mixed heights. */
export const Default: StoryObj = {
	render: () => (
		<div className="p-8">
			<WindowedList
				keys={KEYS}
				estimate={60}
				className="h-96 w-96 rounded-md border border-border-default bg-bg-base"
			>
				{(_, i) => <Row index={i} />}
			</WindowedList>
		</div>
	),
};

/** `scrollToKey` to rows never mounted, at each align. */
export const ScrollToKey: StoryObj = {
	render: function Render() {
		const handle = useRef<WindowedListHandle>(null);
		const [align, setAlign] = useState<"start" | "end" | "nearest">("start");
		const go = (i: number) => handle.current?.scrollToKey(KEYS[i], { align });
		return (
			<div className="flex flex-col gap-3 p-8">
				<div className="flex gap-2">
					{(["start", "end", "nearest"] as const).map((a) => (
						<Button
							key={a}
							variant={a === align ? "default" : "outline"}
							onClick={() => setAlign(a)}
						>
							{a}
						</Button>
					))}
				</div>
				<div className="flex gap-2">
					{[0, 500, 50_000, 99_999].map((i) => (
						<Button key={i} variant="ghost" onClick={() => go(i)}>
							#{i}
						</Button>
					))}
				</div>
				<WindowedList
					keys={KEYS}
					estimate={60}
					handle={handle}
					className="h-96 w-96 rounded-md border border-border-default bg-bg-base"
				>
					{(_, i) => <Row index={i} />}
				</WindowedList>
			</div>
		);
	},
};

/** Inside a scroller of the caller's, below a header it scrolls past. */
export const InScroller: StoryObj = {
	render: function Render() {
		const [box, setBox] = useState<HTMLDivElement | null>(null);
		return (
			<div className="p-8">
				<div
					ref={setBox}
					className="h-96 w-96 overflow-y-auto rounded-md border border-border-default bg-bg-base"
				>
					<div className="p-3 text-sm text-text-secondary">
						A header above the list, in the same scroll box.
					</div>
					{box && (
						<WindowedList keys={KEYS.slice(0, 5000)} estimate={60} scroller={box}>
							{(_, i) => <Row index={i} />}
						</WindowedList>
					)}
				</div>
			</div>
		);
	},
};

/**
 * With `useScrollAnchor` and `useEdgeLoader` on its scroller: starts at the
 * end and holds it as rows append; scroll up and older rows land a batch at
 * a time above, the view held where it is.
 */
export const Anchored: StoryObj = {
	render: function Render() {
		const [box, setBox] = useState<HTMLDivElement | null>(null);
		const [first, setFirst] = useState(KEYS.length - 200);
		const [last, setLast] = useState(KEYS.length - 100);
		const keys = useMemo(() => KEYS.slice(first, last), [first, last]);
		const anchor = useScrollAnchor(box, { bottom: true });
		const { pending } = useEdgeLoader(box, {
			startKey: keys[0] ?? null,
			endKey: keys[keys.length - 1] ?? null,
			exhausted: { start: first === 0, end: true },
			// A reply from a server, a little later.
			onNearEdge: () => setTimeout(() => setFirst((f) => Math.max(0, f - 100)), 300),
		});
		useLayoutEffect(() => {
			if (box) anchor.pin();
		}, [box, anchor.pin]);
		useEffect(() => {
			const id = setInterval(() => setLast((l) => Math.min(KEYS.length, l + 1)), 1500);
			return () => clearInterval(id);
		}, []);
		return (
			<div className="flex flex-col gap-3 p-8">
				<div className="text-sm text-text-secondary">
					{keys.length} rows held{pending.start ? ", loading older" : ""}
					{anchor.pinned ? ", at the end" : ""}
				</div>
				<div
					ref={setBox}
					className="h-96 w-96 overflow-y-auto rounded-md border border-border-default bg-bg-base"
				>
					{box && (
						<WindowedList keys={keys} estimate={60} scroller={box} onLayout={anchor.correct}>
							{(key) => <Row index={Number(key.slice(4))} />}
						</WindowedList>
					)}
				</div>
				<Button variant="outline" onClick={anchor.pin}>
					To the end
				</Button>
			</div>
		);
	},
};

const meta: Meta = {
	title: "Layout/WindowedList",
};

export default meta;
