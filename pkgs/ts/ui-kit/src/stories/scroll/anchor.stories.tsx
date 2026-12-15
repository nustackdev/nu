// useScrollAnchor alone, over a plain list: no windowing, no loading.

import type { Meta, StoryObj } from "@storybook/react-vite";
import { useEffect, useLayoutEffect, useState } from "react";
import { Button } from "../../components/actions/button";
import { useScrollAnchor } from "../../lib/scroll/anchor";
import { BOX, KeyedRow } from "./rows";

const range = (from: number, to: number) => Array.from({ length: to - from }, (_, i) => from + i);

/**
 * Rows land above and rows grow, the row you look at stays put. Turn the
 * anchor off to see the same changes push the view (the browser's own
 * anchoring is off on this box either way).
 */
export const Hold: StoryObj = {
	render: function Render() {
		const [box, setBox] = useState<HTMLDivElement | null>(null);
		const [on, setOn] = useState(true);
		const [rows, setRows] = useState(() => range(1000, 1040));
		const [extra, setExtra] = useState(0);
		useScrollAnchor(box, { enabled: on });
		useLayoutEffect(() => {
			if (box) box.scrollTop = box.scrollHeight / 2;
		}, [box]);
		return (
			<div className="flex flex-col gap-3 p-8">
				<div className="flex flex-wrap gap-2">
					<Button variant={on ? "default" : "outline"} onClick={() => setOn((v) => !v)}>
						Anchor {on ? "on" : "off"}
					</Button>
					<Button
						variant="outline"
						onClick={() => setRows((r) => [...range(r[0] - 10, r[0]), ...r])}
					>
						Add 10 above
					</Button>
					<Button variant="outline" onClick={() => setExtra((e) => e + 2)}>
						Grow every row
					</Button>
					<Button variant="ghost" onClick={() => setExtra(0)}>
						Shrink back
					</Button>
				</div>
				<div ref={setBox} className={BOX} style={{ overflowAnchor: "none" }}>
					<div>
						{rows.map((i) => (
							<KeyedRow key={i} index={i} extra={extra} />
						))}
					</div>
				</div>
			</div>
		);
	},
};

/**
 * `bottom` mode: rows append every second and the end stays in view. Scroll
 * up to let go; scroll back to the end, or press the button, to take hold again.
 */
export const Bottom: StoryObj = {
	render: function Render() {
		const [box, setBox] = useState<HTMLDivElement | null>(null);
		const [rows, setRows] = useState(() => range(0, 30));
		const anchor = useScrollAnchor(box, { bottom: true });
		useLayoutEffect(() => {
			if (box) anchor.pin();
		}, [box, anchor.pin]);
		useEffect(() => {
			const id = setInterval(() => setRows((r) => [...r, r.length]), 1000);
			return () => clearInterval(id);
		}, []);
		return (
			<div className="flex flex-col gap-3 p-8">
				<div className="text-sm text-text-secondary">
					{rows.length} rows, {anchor.pinned ? "held at the end" : "let go"}
				</div>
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
	title: "Layout/Scroll/useScrollAnchor",
};

export default meta;
