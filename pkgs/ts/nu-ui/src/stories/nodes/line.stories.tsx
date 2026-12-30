// Nodes/Layout/Line: the Line node as a program draws it. One sentence mixing a
// text run, a link, a badge, a shortcut and a status dot, wrapping like a
// paragraph; then the same Badge in a Column, a Row and a Line, where the
// parent's flow decides how it draws.

import type { Meta, StoryObj } from "@storybook/react-vite";
import { NodeStage, sinkParameters, step } from "./harness";

const meta: Meta = {
	title: "Nodes/Layout/Line",
	parameters: sinkParameters,
};

export default meta;

type Story = StoryObj;

export const Sentence: Story = {
	render: () => {
		const line = step("line-sentence", "Line");
		return (
			<NodeStage
				root="line-sentence"
				label="text, link, badge, shortcut and status dot in one Line"
				chains={[
					[line, step("lead", "Text", { value: "Built with" })],
					[line, step("nu", "Link", { href: "https://nustack.dev", label: "Nu" })],
					[line, step("ver", "Badge", { label: "0.6", variant: "info" })],
					[line, step("mid", "Text", { value: "and ready: press" })],
					[line, step("keys", "Shortcut", { keys: ["mod", "K"] })],
					[line, step("tail", "Text", { value: "to search, status" })],
					[line, step("dot", "StatusDot", { tone: "ok", label: "live" })],
					[line, step("end", "Text", { value: "live." })],
				]}
			/>
		);
	},
};

export const Wrapping: Story = {
	render: () => {
		const line = step("line-wrap", "Line");
		return (
			<NodeStage
				root="line-wrap"
				label="a long run wraps mid-run beside the chips"
				chains={[
					[line, step("dot", "StatusDot", { tone: "warn", label: "degraded" })],
					[line, step("b", "Badge", { label: "degraded", variant: "warn" })],
					[
						line,
						step("t", "Text", {
							value:
								"the plane keeps every write it has seen since the last snapshot and replays them in order when it comes back, so nothing a reader saw goes missing; press",
						}),
					],
					[line, step("k", "Kbd", { label: "Esc" })],
					[line, step("t2", "Text", { value: "to dismiss." })],
				]}
			/>
		);
	},
};

export const SameBadgeThreeFlows: Story = {
	render: () => {
		const page = step("line-flows", "Column", { gap: 4 });
		const badge = { label: "0.6", variant: "info" };
		return (
			<NodeStage
				root="line-flows"
				label="the same Badge in a Column, a Row and a Line"
				chains={[
					[page, step("col", "Column", { gap: 2 }), step("t", "Text", { value: "In a Column" })],
					[page, step("col", "Column"), step("b", "Badge", badge)],
					[page, step("row", "Row", { gap: 2 }), step("t", "Text", { value: "In a Row" })],
					[page, step("row", "Row"), step("b", "Badge", badge)],
					[page, step("line", "Line"), step("t", "Text", { value: "In a Line" })],
					[page, step("line", "Line"), step("b", "Badge", badge)],
					[page, step("line", "Line"), step("t2", "Text", { value: "it reads as a word." })],
				]}
			/>
		);
	},
};
