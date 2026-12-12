import type { Meta, StoryObj } from "@storybook/react-vite";
import { House, Menu, Search, Settings, Star } from "lucide-react";
import { useState } from "react";
import { Phone } from "../../stories/phone";
import { Button } from "../actions/button";
import { BottomBar, BottomBarItem } from "./bottom-bar";

// The places under the thumb (./bottom-bar.tsx). The current one is primary
// ink at a heavier stroke, no background, no dot. These items are buttons
// with `active` set by hand; in an app an item with an href follows the page.

const PLACES = [
	{ id: "home", label: "Home", icon: <House /> },
	{ id: "search", label: "Search", icon: <Search /> },
	{ id: "starred", label: "Starred", icon: <Star /> },
	{ id: "settings", label: "Settings", icon: <Settings /> },
] as const;

function Places({ showLabels = false }: { showLabels?: boolean }) {
	const [at, setAt] = useState<string>("home");
	const [sidebar, setSidebar] = useState(false);
	return (
		<BottomBar label="Places" showLabels={showLabels}>
			<BottomBarItem
				label="Planes"
				icon={<Menu />}
				active={sidebar}
				aria-expanded={sidebar}
				onClick={() => setSidebar((s) => !s)}
			/>
			{PLACES.map((p) => (
				<BottomBarItem
					key={p.id}
					label={p.label}
					icon={p.icon}
					active={!sidebar && at === p.id}
					onClick={() => {
						setSidebar(false);
						setAt(p.id);
					}}
				/>
			))}
		</BottomBar>
	);
}

export const Default: StoryObj = {
	render: () => (
		<div className="max-w-md pt-6">
			<Places />
		</div>
	),
};

export const WithLabels: StoryObj = {
	render: () => (
		<div className="max-w-md pt-6">
			<Places showLabels />
		</div>
	),
};

// Three items, the fewest it takes.
export const Three: StoryObj = {
	render: () => (
		<div className="max-w-md pt-6">
			<BottomBar label="Places">
				<BottomBarItem label="Home" icon={<House />} active onClick={() => {}} />
				<BottomBarItem label="Search" icon={<Search />} active={false} onClick={() => {}} />
				<BottomBarItem label="Settings" icon={<Settings />} active={false} onClick={() => {}} />
			</BottomBar>
		</div>
	),
};

// A mode owns the screen: the bar hides, without being unmounted.
function HiddenDemo() {
	const [editing, setEditing] = useState(false);
	return (
		<div className="flex max-w-md flex-col gap-4 pt-6">
			<Button variant="secondary" className="self-start" onClick={() => setEditing((e) => !e)}>
				{editing ? "Done" : "Edit"}
			</Button>
			<BottomBar label="Places" hidden={editing}>
				<BottomBarItem label="Home" icon={<House />} active onClick={() => {}} />
				<BottomBarItem label="Search" icon={<Search />} active={false} onClick={() => {}} />
				<BottomBarItem label="Settings" icon={<Settings />} active={false} onClick={() => {}} />
			</BottomBar>
		</div>
	);
}

export const Hidden: StoryObj = { render: () => <HiddenDemo /> };

// On a phone: touch on, at the bottom of a 375 screen.
export const Touch: StoryObj = {
	render: () => (
		<Phone className="flex flex-col justify-end bg-bg-canvas">
			<Places />
		</Phone>
	),
	globals: { touch: "on" },
};

export const TouchWithLabels: StoryObj = {
	render: () => (
		<Phone className="flex flex-col justify-end bg-bg-canvas">
			<Places showLabels />
		</Phone>
	),
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "Touch/BottomBar",
};

export default meta;
