import type { Meta, StoryObj } from "@storybook/react-vite";
import { devicePair } from "../../stories/devices";
import { Button } from "../actions/button";
import { Badge } from "../status/badge";
import { StatusDot } from "../status/status-dot";
import {
	Drawer,
	DrawerClose,
	DrawerContent,
	DrawerDescription,
	DrawerFooter,
	DrawerHeader,
	DrawerTitle,
	DrawerTitleBox,
	DrawerTrigger,
} from "./drawer";

const SIDES = ["right", "left"] as const;

function Sample({ side }: { side?: "right" | "left" }) {
	return (
		<Drawer>
			<DrawerTrigger asChild>
				<Button variant="secondary">Open {side ?? "right"}</Button>
			</DrawerTrigger>
			<DrawerContent side={side}>
				<DrawerHeader>
					<DrawerTitle>Drawer from {side ?? "right"}</DrawerTitle>
					<DrawerDescription>
						Slides in from the edge. Close with the scrim, Esc, or a swipe back to the edge.
					</DrawerDescription>
				</DrawerHeader>
			</DrawerContent>
		</Drawer>
	);
}

// A header line in place of the string title: DrawerTitleBox still names the
// drawer by its text, and lets a one-line name inside it truncate.
function HeaderSample() {
	return (
		<Drawer>
			<DrawerTrigger asChild>
				<Button variant="secondary">Open with header box</Button>
			</DrawerTrigger>
			<DrawerContent>
				<DrawerHeader className="pr-8">
					<DrawerTitleBox>
						<div className="flex min-w-0 items-center gap-2">
							<StatusDot tone="ok" />
							<span className="min-w-0 flex-1 truncate font-semibold text-text-primary">
								web-03.eu-central.cluster.internal, rebuilt from main
							</span>
							<Badge>primary</Badge>
						</div>
					</DrawerTitleBox>
					<DrawerDescription>4 vCPU, 16 GB, up 12 days.</DrawerDescription>
				</DrawerHeader>
			</DrawerContent>
		</Drawer>
	);
}

export const Default: StoryObj = {
	render: () => (
		<div className="p-8">
			<Sample />
		</div>
	),
};

export const Matrix: StoryObj = {
	render: () => (
		<div className="p-8">
			<div className="mb-3 font-mono text-xs uppercase tracking-widest text-text-muted">sides</div>
			<div className="flex flex-wrap gap-3">
				{SIDES.map((s) => (
					<Sample key={s} side={s} />
				))}
			</div>
			<div className="mt-8 mb-3 font-mono text-xs uppercase tracking-widest text-text-muted">
				header box
			</div>
			<HeaderSample />
		</div>
	),
};

// Opened at load. On desktop the 440px drawer; on a phone it stays a drawer,
// a strip of page beside it, its actions stacked, swiped back to close.
export const Open: StoryObj = {
	render: () => (
		<div className="p-8">
			<Drawer defaultOpen>
				<DrawerTrigger asChild>
					<Button variant="secondary">Open drawer</Button>
				</DrawerTrigger>
				<DrawerContent>
					<DrawerHeader>
						<DrawerTitle>Edit host</DrawerTitle>
						<DrawerDescription>Changes apply on the next deploy.</DrawerDescription>
					</DrawerHeader>
					<div className="text-sm text-text-secondary">web-03, 4 vCPU, 16 GB, up 12 days.</div>
					<DrawerFooter>
						<DrawerClose asChild>
							<Button variant="secondary">Cancel</Button>
						</DrawerClose>
						<DrawerClose asChild>
							<Button>Save</Button>
						</DrawerClose>
					</DrawerFooter>
				</DrawerContent>
			</Drawer>
		</div>
	),
};

const meta: Meta = {
	// Each story shows its desktop and phone forms side by side.
	decorators: [devicePair],
	title: "Overlays/Drawer",
};

export default meta;
