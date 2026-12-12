import type { Meta, StoryObj } from "@storybook/react-vite";
import { House, Menu, Plus, Search } from "lucide-react";
import { useEffect } from "react";
import { Phone } from "../../stories/phone";
import { History, useMark } from "../../tree/history";
import { Button } from "../actions/button";
import { AppBar, AppBarAction } from "./app-bar";
import { AppFrame, AppFrameBody } from "./app-frame";
import { BottomBar, BottomBarItem } from "./bottom-bar";
import { Screen, ScreenClose, ScreenContent, ScreenTrigger } from "./screen";

// A screen pushed over the one under it (./screen.tsx), between the AppFrame
// edges, no scrim, the bottom bar live. Its open state is the history mark
// "sidebar": the bar's Planes item pushes and drops it, back closes it, so
// does a swipe left (a mouse drag works too) or Esc.
const PLANES = ["Favorites", "Weekly review", "Ideas", "Reading list", "Journal", "Recipes"];

function PlanesScreen({ marked = true }: { marked?: boolean }) {
	return (
		<Screen mark={marked ? "sidebar" : undefined} defaultOpen={!marked}>
			<ScreenContent side="left" aria-label="Planes">
				<AppBar title="Planes" actions={<AppBarAction label="Add plane" icon={<Plus />} />} />
				<AppFrameBody className="px-2 pb-6">
					{PLANES.map((p) => (
						<ScreenClose key={p} asChild>
							<Button variant="ghost" size="lg" className="w-full justify-start">
								{p}
							</Button>
						</ScreenClose>
					))}
				</AppFrameBody>
			</ScreenContent>
		</Screen>
	);
}

function FramedDemo({ marked = true }: { marked?: boolean }) {
	const open = useMark("sidebar") !== undefined;
	// A reload while open lands on a marked entry with nothing under it.
	useEffect(() => History.settleMarks(), []);
	const toggle = () => (open ? History.dropMark("sidebar") : History.pushMark("sidebar"));
	return (
		<AppFrame
			className="h-full"
			overlay={<PlanesScreen marked={marked} />}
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

export const Default: StoryObj = {
	render: () => (
		<Phone>
			<FramedDemo />
		</Phone>
	),
	globals: { touch: "on" },
};

// The same screen, open at load and held by its own state rather than a mark.
export const Open: StoryObj = {
	render: () => (
		<Phone>
			<FramedDemo marked={false} />
		</Phone>
	),
	globals: { touch: "on" },
};

// No AppFrame: the screen keeps clear of the safe areas on its own, and its
// trigger opens it from the page.
export const WithoutFrame: StoryObj = {
	render: () => (
		<Phone>
			<Screen>
				<div className="p-4">
					<ScreenTrigger asChild>
						<Button variant="secondary">Open source</Button>
					</ScreenTrigger>
				</div>
				<ScreenContent aria-label="Source">
					<div className="flex items-center justify-between border-b border-border-subtle p-4">
						<span className="font-semibold">Source</span>
						<ScreenClose asChild>
							<Button variant="ghost">Done</Button>
						</ScreenClose>
					</div>
					<pre className="p-4 font-mono text-xs text-text-secondary">print("hello")</pre>
				</ScreenContent>
			</Screen>
		</Phone>
	),
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "Touch/Screen",
};

export default meta;
