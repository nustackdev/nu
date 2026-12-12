// Nodes/Capture: MicCapture and CameraCapture as Python sends them, over
// fake devices (lib/capture/fake-media.ts): real streams from a canvas and an
// oscillator, recorded by the browser's own MediaRecorder, so a take plays.

import type { Meta, StoryObj } from "@storybook/react-vite";
import { type FakeMediaOptions, installFakeMedia } from "../../lib/capture/fake-media";
import { NodeStage, sinkParameters, step } from "./harness";

/** A story's `beforeEach`: fake devices while it shows, the browser's own back after. */
function fakeMedia(opts: FakeMediaOptions) {
	return () => {
		const media = installFakeMedia(opts);
		return () => media.restore();
	};
}

const meta: Meta = {
	title: "Nodes/Capture",
	parameters: sinkParameters,
};

export default meta;

type Story = StoryObj;

export const Mic: Story = {
	beforeEach: fakeMedia({ mics: 2, delayMs: 400 }),
	render: () => {
		const root = "capture-mic";
		return (
			<NodeStage
				root={root}
				label="MicCapture: a voice memo up to 1:00; a music take with no voice cleanup, sm"
				chains={[
					[
						step(root, "Column", { gap: 4 }),
						step("memo", "MicCapture", {
							label: "Voice memo",
							max_duration: 60,
							processing: true,
							required: true,
						}),
					],
					[
						step(root, "Column", { gap: 4 }),
						step("music", "MicCapture", {
							label: "Room take",
							processing: false,
							size: "sm",
						}),
					],
				]}
			/>
		);
	},
};

export const Camera: Story = {
	beforeEach: fakeMedia({ cameras: 2, delayMs: 400 }),
	render: () => {
		const root = "capture-camera";
		return (
			<NodeStage
				root={root}
				label="CameraCapture: a profile photo, webp, square; a back camera snapshot, sd, sm"
				chains={[
					[
						step(root, "Column", { gap: 4 }),
						step("profile", "CameraCapture", {
							label: "Profile photo",
							format: "webp",
							aspect: "1/1",
							required: true,
						}),
					],
					[
						step(root, "Column", { gap: 4 }),
						step("snap", "CameraCapture", {
							label: "Receipt",
							facing: "environment",
							resolution: "sd",
							size: "sm",
						}),
					],
				]}
			/>
		);
	},
};

export const CameraVideo: Story = {
	beforeEach: fakeMedia({ cameras: 2, delayMs: 400 }),
	render: () => {
		const root = "capture-camera-video";
		return (
			<NodeStage
				root={root}
				label="CameraCapture mode=video: a clip up to 0:30 with sound; a silent one, fhd"
				chains={[
					[
						step(root, "Column", { gap: 4 }),
						step("clip", "CameraCapture", {
							label: "Video answer",
							mode: "video",
							max_duration: 30,
						}),
					],
					[
						step(root, "Column", { gap: 4 }),
						step("silent", "CameraCapture", {
							label: "Silent clip",
							mode: "video",
							audio: false,
							resolution: "fhd",
						}),
					],
				]}
			/>
		);
	},
};
