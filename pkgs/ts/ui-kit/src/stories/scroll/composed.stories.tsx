// The three scroll pieces on one scroller: WindowedList mounts, useScrollAnchor
// holds the view, useEdgeLoader asks for more.

import type { Meta, StoryObj } from "@storybook/react-vite";
import { useEffect, useLayoutEffect, useMemo, useState } from "react";
import { Button } from "../../components/actions/button";
import { WindowedList } from "../../components/layout/windowed-list";
import { useScrollAnchor } from "../../lib/scroll/anchor";
import { useEdgeLoader } from "../../lib/scroll/edge-loader";
import { BOX, KeyedRow, Row } from "./rows";

const TOTAL = 100_000;
const PAGE = 100;

/** Rows `[first, last)` held, older pages landing at the start, a new row at the end every 1.5s. */
function useFeed() {
	const [first, setFirst] = useState(TOTAL - 2 * PAGE);
	const [last, setLast] = useState(TOTAL - PAGE);
	useEffect(() => {
		const id = setInterval(() => setLast((l) => Math.min(TOTAL, l + 1)), 1500);
		return () => clearInterval(id);
	}, []);
	// A reply from a server, a little later.
	const older = () => setTimeout(() => setFirst((f) => Math.max(0, f - PAGE)), 300);
	return { first, last, older };
}

function Status({ held, loading, pinned }: { held: number; loading: boolean; pinned: boolean }) {
	return (
		<div className="text-sm text-text-secondary">
			{held} rows held{loading ? ", loading older" : ""}
			{pinned ? ", at the end" : ""}
		</div>
	);
}

/**
 * All three: starts at the end and holds it as rows append; scroll up and
 * older rows land a page at a time above, the view held where it is, with
 * only about a screen of rows mounted.
 */
export const Windowed: StoryObj = {
	render: function Render() {
		const [box, setBox] = useState<HTMLDivElement | null>(null);
		const { first, last, older } = useFeed();
		const keys = useMemo(
			() => Array.from({ length: last - first }, (_, i) => `row-${first + i}`),
			[first, last],
		);
		const anchor = useScrollAnchor(box, { bottom: true });
		const { pending } = useEdgeLoader(box, {
			startKey: keys[0] ?? null,
			endKey: keys[keys.length - 1] ?? null,
			exhausted: { start: first === 0, end: true },
			onNearEdge: older,
		});
		useLayoutEffect(() => {
			if (box) anchor.pin();
		}, [box, anchor.pin]);
		return (
			<div className="flex flex-col gap-3 p-8">
				<Status held={keys.length} loading={pending.start} pinned={anchor.pinned} />
				<div ref={setBox} className={BOX}>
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

/**
 * The anchor and the loader without windowing: the same feel, every held row
 * mounted. The anchor needs no virtualizer.
 */
export const Plain: StoryObj = {
	render: function Render() {
		const [box, setBox] = useState<HTMLDivElement | null>(null);
		const { first, last, older } = useFeed();
		const rows = useMemo(
			() => Array.from({ length: last - first }, (_, i) => first + i),
			[first, last],
		);
		const anchor = useScrollAnchor(box, { bottom: true });
		const { pending } = useEdgeLoader(box, {
			startKey: first,
			endKey: last - 1,
			exhausted: { start: first === 0, end: true },
			onNearEdge: older,
		});
		useLayoutEffect(() => {
			if (box) anchor.pin();
		}, [box, anchor.pin]);
		return (
			<div className="flex flex-col gap-3 p-8">
				<Status held={last - first} loading={pending.start} pinned={anchor.pinned} />
				<div ref={setBox} className={BOX}>
					<div>
						{rows.map((i) => (
							<KeyedRow key={i} index={i} />
						))}
					</div>
				</div>
				<Button variant="outline" onClick={anchor.pin}>
					To the end
				</Button>
			</div>
		);
	},
};

const meta: Meta = {
	title: "Layout/Scroll/Composed",
};

export default meta;
