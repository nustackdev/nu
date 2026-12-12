import type { Meta, StoryObj } from "@storybook/react-vite";
import { Copy, Pencil, RotateCw, Trash2 } from "lucide-react";
import { useState } from "react";
import { Button } from "../actions/button";
import { Input } from "../inputs/input";
import { Row, TouchSeparator } from "../overlays/parts/menu";
import {
	BottomSheet,
	BottomSheetContent,
	BottomSheetFooter,
	BottomSheetTrigger,
} from "./bottom-sheet";

// The touch-mode surface. Bottom sheets look the same on any device, so these
// stories open on desktop too; the kit only reaches for them in touch mode.
// The rows are the kit's internal menu rows (../overlays/parts/menu.tsx), the
// ones Select, the pickers and the menus put in the sheet.

export const Actions: StoryObj = {
	render: () => (
		<div className="p-8">
			<BottomSheet defaultOpen>
				<BottomSheetTrigger asChild>
					<Button variant="secondary">Cell actions</Button>
				</BottomSheetTrigger>
				<BottomSheetContent title="deploy-api">
					<Row>
						<RotateCw />
						Restart
					</Row>
					<Row>
						<Copy />
						Copy id
					</Row>
					<Row>
						<Pencil />
						Rename
					</Row>
					<Row variant="danger">
						<Trash2 />
						Delete
					</Row>
				</BottomSheetContent>
			</BottomSheet>
		</div>
	),
};

export const Options: StoryObj = {
	render: () => (
		<div className="p-8">
			<BottomSheet defaultOpen>
				<BottomSheetTrigger asChild>
					<Button variant="secondary">env</Button>
				</BottomSheetTrigger>
				<BottomSheetContent label="env">
					{["dev", "staging", "prod"].map((env) => (
						<Row key={env} selected={env === "prod"}>
							{env}
						</Row>
					))}
				</BottomSheetContent>
			</BottomSheet>
		</div>
	),
};

export const Form: StoryObj = {
	render: () => (
		<div className="p-8">
			<BottomSheet defaultOpen>
				<BottomSheetTrigger asChild>
					<Button variant="secondary">Rename plane</Button>
				</BottomSheetTrigger>
				<BottomSheetContent title="Rename plane">
					<Input defaultValue="deploys" aria-label="Name" />
					<BottomSheetFooter>
						<Button variant="secondary">Cancel</Button>
						<Button>Save</Button>
					</BottomSheetFooter>
				</BottomSheetContent>
			</BottomSheet>
		</div>
	),
};

export const LongList: StoryObj = {
	render: () => (
		<div className="p-8">
			<BottomSheet defaultOpen>
				<BottomSheetTrigger asChild>
					<Button variant="secondary">Timezone</Button>
				</BottomSheetTrigger>
				<BottomSheetContent title="Timezone">
					{Array.from({ length: 27 }, (_, i) => `UTC${i >= 12 ? "+" : ""}${i - 12}:00`).map(
						(tz) => (
							<Row key={tz}>{tz}</Row>
						),
					)}
				</BottomSheetContent>
			</BottomSheet>
		</div>
	),
};

// A pressed item drives the sheet: open while one is pressed, its name the
// title. Picking an action clears it, and the sheet keeps the last item on
// its way out instead of emptying mid-slide.
function HeldDemo() {
	const [pressed, setPressed] = useState<string | null>(null);
	return (
		<div className="flex gap-2 p-8">
			{["deploy-api", "worker", "cron"].map((name) => (
				<Button key={name} variant="secondary" onClick={() => setPressed(name)}>
					{name}
				</Button>
			))}
			<BottomSheet
				open={pressed !== null}
				onOpenChange={(open) => (open ? null : setPressed(null))}
			>
				<BottomSheetContent title={pressed}>
					<p className="pb-3 text-sm text-text-secondary">Running since 09:12, 3 restarts today.</p>
					<TouchSeparator />
					<Row onClick={() => setPressed(null)}>
						<RotateCw />
						Restart {pressed}
					</Row>
					<Row variant="danger" onClick={() => setPressed(null)}>
						<Trash2 />
						Delete {pressed}
					</Row>
				</BottomSheetContent>
			</BottomSheet>
		</div>
	);
}

export const HeldWhileClosing: StoryObj = {
	render: () => <HeldDemo />,
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "Touch/BottomSheet",
};
export default meta;
