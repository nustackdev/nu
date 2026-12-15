// useEdgeLoader alone, over a plain list that grows at its end.

import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { Button } from "../../components/actions/button";
import { type Edge, useEdgeLoader } from "../../lib/scroll/edge-loader";
import { BOX, KeyedRow } from "./rows";

const TOTAL = 200;
const PAGE = 20;

/**
 * Scroll down: near the end it asks once for the next page, which lands a
 * little later. One ask in flight at a time; at row 200 the edge is exhausted
 * and it stops asking. The threshold sets how near is near, in viewports.
 */
export const LoadMore: StoryObj = {
	render: function Render() {
		const [box, setBox] = useState<HTMLDivElement | null>(null);
		const [count, setCount] = useState(PAGE);
		const [threshold, setThreshold] = useState(1);
		const [asks, setAsks] = useState<string[]>([]);
		const { pending } = useEdgeLoader(box, {
			startKey: 0,
			endKey: count - 1,
			threshold,
			exhausted: { start: true, end: count >= TOTAL },
			onNearEdge: (edge: Edge) => {
				setAsks((a) => [`${edge} at ${count}`, ...a].slice(0, 8));
				// A reply from a server, a little later.
				setTimeout(() => setCount((c) => Math.min(TOTAL, c + PAGE)), 600);
			},
		});
		return (
			<div className="flex gap-6 p-8">
				<div className="flex flex-col gap-3">
					<div className="flex gap-2">
						{[0.25, 1, 2].map((t) => (
							<Button
								key={t}
								variant={t === threshold ? "default" : "outline"}
								onClick={() => setThreshold(t)}
							>
								{t} viewport{t === 1 ? "" : "s"}
							</Button>
						))}
					</div>
					<div className="text-sm text-text-secondary">
						{count} of {TOTAL} rows
						{pending.end ? ", loading" : ""}
						{count >= TOTAL ? ", exhausted" : ""}
					</div>
					<div ref={setBox} className={BOX}>
						<div>
							{Array.from({ length: count }, (_, i) => (
								// biome-ignore lint/suspicious/noArrayIndexKey: the index is the row.
								<KeyedRow key={i} index={i} />
							))}
						</div>
					</div>
				</div>
				<div className="flex flex-col gap-1 font-mono text-xs text-text-muted">
					<div className="text-text-secondary">asks, newest first</div>
					{asks.map((a, i) => (
						// biome-ignore lint/suspicious/noArrayIndexKey: a log line.
						<div key={i}>{a}</div>
					))}
				</div>
			</div>
		);
	},
};

const meta: Meta = {
	title: "Layout/Scroll/useEdgeLoader",
};

export default meta;
