// Nodes/Media: Video, Audio and File as Python sends them. A video with a
// poster held to a ratio, a stack of audio rows, and the empty frames.

import type { Meta, StoryObj } from "@storybook/react-vite";
import { NodeStage, sinkParameters, step } from "./harness";

const meta: Meta = {
	title: "Nodes/Media",
	parameters: sinkParameters,
};

export default meta;

type Story = StoryObj;

const MDN = "https://interactive-examples.mdn.mozilla.net/media";

export const Video: Story = {
	render: () => {
		const root = "media-video";
		return (
			<NodeStage
				root={root}
				label="Video: a poster, 16/9, md corners; then one with no source"
				chains={[
					[
						step(root, "Column", { gap: 4 }),
						step("clip", "Video", {
							src: `${MDN}/cc0-videos/friday.mp4`,
							poster: "https://picsum.photos/seed/nu-video/1280/720",
							aspect: "16/9",
							radius: "md",
							fit: "cover",
						}),
					],
					[step(root, "Column", { gap: 4 }), step("empty", "Video", { src: "", aspect: "21/9" })],
				]}
			/>
		);
	},
};

export const Audio: Story = {
	render: () => {
		const root = "media-audio";
		return (
			<NodeStage
				root={root}
				label="Audio: rows in a column, a title each, one with no source"
				chains={[
					[
						step(root, "Column", { gap: 1 }),
						step("roar", "Audio", {
							src: `${MDN}/cc0-audio/t-rex-roar.mp3`,
							title: "t-rex-roar.mp3",
						}),
					],
					[
						step(root, "Column", { gap: 1 }),
						step("take", "Audio", {
							src: "https://samplelib.com/mp3/sample-9s.mp3",
							title: "sample-9s.mp3",
							loop: true,
						}),
					],
					[step(root, "Column", { gap: 1 }), step("none", "Audio", { title: "untitled.mp3" })],
				]}
			/>
		);
	},
};

export const File: Story = {
	render: () => {
		const root = "media-file";
		return (
			<NodeStage
				root={root}
				label="File: rows in a column, by kind, one with no source"
				chains={[
					[
						step(root, "Column", { gap: 1 }),
						step("pdf", "File", {
							src: `${MDN}/examples/lizard.png`,
							name: "quarterly-report.pdf",
							size: 2_480_113,
							mime: "application/pdf",
							download: `${MDN}/examples/lizard.png`,
						}),
					],
					[
						step(root, "Column", { gap: 1 }),
						step("csv", "File", {
							src: `${MDN}/examples/lizard.png`,
							name: "runs.csv",
							size: 48_200,
							mime: "text/csv",
						}),
					],
					[
						step(root, "Column", { gap: 1 }),
						step("zip", "File", {
							src: `${MDN}/examples/lizard.png`,
							name: "weights.zip",
							size: 1_204_000_000,
							mime: "application/zip",
							download: `${MDN}/examples/lizard.png`,
						}),
					],
					[step(root, "Column", { gap: 1 }), step("none", "File", { name: "later.bin" })],
				]}
			/>
		);
	},
};
