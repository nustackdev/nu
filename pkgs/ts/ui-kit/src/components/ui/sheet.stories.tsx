import type { Meta, StoryObj } from "@storybook/react-vite";
import { House, Menu, Plus, Search } from "lucide-react";
import { useEffect } from "react";
import { Phone } from "../../stories/phone";
import { History, useMark } from "../../tree/history";
import { AppBar, AppBarAction } from "./app-bar";
import { AppFrame, AppFrameBody } from "./app-frame";
import { Badge } from "./badge";
import { BottomBar, BottomBarItem } from "./bottom-bar";
import { Button } from "./button";
import {
	Sheet,
	SheetClose,
	SheetContent,
	SheetDescription,
	SheetFooter,
	SheetHeader,
	SheetTitle,
	SheetTitleBox,
	SheetTrigger,
} from "./sheet";
import { StatusDot } from "./status-dot";

const SIDES = ["right", "left", "top", "bottom"] as const;

function Sample({ side }: { side?: "right" | "left" | "top" | "bottom" }) {
	return (
		<Sheet>
			<SheetTrigger asChild>
				<Button variant="secondary">Open {side ?? "right"}</Button>
			</SheetTrigger>
			<SheetContent side={side}>
				<SheetHeader>
					<SheetTitle>Sheet from {side ?? "right"}</SheetTitle>
					<SheetDescription>
						Slide-in drawer built on Radix Dialog. Same focus trap and Esc semantics.
					</SheetDescription>
				</SheetHeader>
			</SheetContent>
		</Sheet>
	);
}

// A header line in place of the string title: SheetTitleBox still names the
// sheet by its text, and lets a one-line name inside it truncate.
function HeaderSample() {
	return (
		<Sheet>
			<SheetTrigger asChild>
				<Button variant="secondary">Open with header box</Button>
			</SheetTrigger>
			<SheetContent>
				<SheetHeader className="pr-8">
					<SheetTitleBox>
						<div className="flex min-w-0 items-center gap-2">
							<StatusDot tone="ok" />
							<span className="min-w-0 flex-1 truncate font-semibold text-text-primary">
								web-03.eu-central.cluster.internal, rebuilt from main
							</span>
							<Badge>primary</Badge>
						</div>
					</SheetTitleBox>
					<SheetDescription>4 vCPU, 16 GB, up 12 days.</SheetDescription>
				</SheetHeader>
			</SheetContent>
		</Sheet>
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

// Opened at load: in touch mode (a phone, or the Touch toolbar) a side
// sheet takes the whole width and stacks its actions; on desktop the 440px
// drawer.
export const Open: StoryObj = {
	render: () => (
		<div className="p-8">
			<Sheet defaultOpen>
				<SheetTrigger asChild>
					<Button variant="secondary">Open sheet</Button>
				</SheetTrigger>
				<SheetContent>
					<SheetHeader>
						<SheetTitle>Edit host</SheetTitle>
						<SheetDescription>Changes apply on the next deploy.</SheetDescription>
					</SheetHeader>
					<div className="text-sm text-text-secondary">web-03, 4 vCPU, 16 GB, up 12 days.</div>
					<SheetFooter>
						<SheetClose asChild>
							<Button variant="secondary">Cancel</Button>
						</SheetClose>
						<SheetClose asChild>
							<Button>Save</Button>
						</SheetClose>
					</SheetFooter>
				</SheetContent>
			</Sheet>
		</div>
	),
};

// The screen variant: a full-width screen over the one under it, between the
// AppFrame edges, no scrim, the bottom bar live. Its open state is the
// history mark "sidebar": the bar's Planes item pushes and drops it, back
// closes it, so does a swipe left (a mouse drag works too) or Esc.
const PLANES = ["Favorites", "Weekly review", "Ideas", "Reading list", "Journal", "Recipes"];

function ScreenSheetDemo({ marked = true }: { marked?: boolean }) {
	const open = useMark("sidebar") !== undefined;
	// A reload while open lands on a marked entry with nothing under it.
	useEffect(() => History.settleMarks(), []);
	const toggle = () => (open ? History.dropMark("sidebar") : History.pushMark("sidebar"));
	return (
		<AppFrame
			className="h-full"
			overlay={
				<Sheet variant="screen" mark={marked ? "sidebar" : undefined} defaultOpen={!marked}>
					<SheetContent side="left" aria-label="Planes">
						<AppBar title="Planes" actions={<AppBarAction label="Add plane" icon={<Plus />} />} />
						<AppFrameBody className="px-2 pb-6">
							{PLANES.map((p) => (
								<SheetClose key={p} asChild>
									<Button variant="ghost" size="lg" className="w-full justify-start">
										{p}
									</Button>
								</SheetClose>
							))}
						</AppFrameBody>
					</SheetContent>
				</Sheet>
			}
			bottomBar={
				<BottomBar label="Places">
					<BottomBarItem
						label="Planes"
						icon={<Menu />}
						active={open}
						aria-expanded={open}
						onClick={toggle}
					/>
					<BottomBarItem label="Home" icon={<House />} active={!open} onClick={() => {}} />
					<BottomBarItem label="Search" icon={<Search />} active={false} onClick={() => {}} />
				</BottomBar>
			}
		>
			<AppBar title="Home" />
			<AppFrameBody className="px-4 text-sm text-text-secondary">
				<p className="py-4">Tap Planes in the bar to open the sidebar screen.</p>
			</AppFrameBody>
		</AppFrame>
	);
}

export const Screen: StoryObj = {
	render: () => (
		<Phone>
			<ScreenSheetDemo />
		</Phone>
	),
	globals: { touch: "on" },
};

// The same screen, open at load and held by its own state rather than a mark.
export const ScreenOpen: StoryObj = {
	render: () => (
		<Phone>
			<ScreenSheetDemo marked={false} />
		</Phone>
	),
	globals: { touch: "on" },
};

// The drawer variant: a side panel over the page that keeps its width on a
// phone. Its scrim taps it closed, and so does a swipe toward its edge.
export const Drawer: StoryObj = {
	render: () => (
		<Phone>
			<div className="flex h-full items-center justify-between px-2">
				{(["left", "right"] as const).map((side) => (
					<Sheet key={side} variant="drawer">
						<SheetTrigger asChild>
							<Button variant="secondary">{side === "left" ? "‹ Left" : "Right ›"}</Button>
						</SheetTrigger>
						<SheetContent side={side} width={280} showClose={false}>
							<SheetHeader className="p-4">
								<SheetTitle>{side === "left" ? "Left rail" : "Right rail"}</SheetTitle>
								<SheetDescription>Swipe it away, or tap outside.</SheetDescription>
							</SheetHeader>
						</SheetContent>
					</Sheet>
				))}
			</div>
		</Phone>
	),
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "UI/Sheet",
};

export default meta;
