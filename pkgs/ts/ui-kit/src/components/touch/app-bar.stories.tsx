import type { Meta, StoryObj } from "@storybook/react-vite";
import { Ellipsis, Plus, Search } from "lucide-react";
import { useState } from "react";
import { Phone, pushStep } from "../../stories/phone";
import { useEntry } from "../../tree/history";
import { Button } from "../actions/button";
import { AppBar, AppBarAction, AppBarBack } from "./app-bar";

// The bar on top of a screen (./app-bar.tsx). Back shows only once this page
// has an entry of its own to go back to: "Go deeper" pushes one.

function Deeper() {
	const entry = useEntry();
	const depth = entry.hash ? entry.hash.replace("#", "") : "top";
	return (
		<div className="flex flex-col gap-3 p-4 text-sm text-text-secondary">
			<p>At: {depth}</p>
			<Button
				variant="secondary"
				className="self-start"
				onClick={() => pushStep(`step-${Date.now() % 1000}`)}
			>
				Go deeper
			</Button>
		</div>
	);
}

export const Default: StoryObj = {
	render: () => (
		<div className="max-w-md">
			<AppBar
				start={<AppBarBack />}
				title="Search"
				actions={<AppBarAction label="More" icon={<Ellipsis />} />}
			/>
			<Deeper />
		</div>
	),
};

export const Subtitle: StoryObj = {
	render: () => (
		<div className="max-w-md">
			<AppBar
				start={<AppBarBack />}
				title="Weekly review"
				subtitle="Planning · 2/5"
				actions={
					<>
						<AppBarAction label="Add cell" icon={<Plus />} />
						<AppBarAction label="More" icon={<Ellipsis />} />
					</>
				}
			/>
			<Deeper />
		</div>
	),
};

// Edit mode: the same bar with other content, a text action on the end.
function EditDemo() {
	const [editing, setEditing] = useState(false);
	return (
		<div className="max-w-md">
			{editing ? (
				<AppBar
					title="Edit cells"
					subtitle="Tap a cell for its options"
					actions={<AppBarAction label="Done" onClick={() => setEditing(false)} />}
				/>
			) : (
				<AppBar
					title="Weekly review"
					actions={<AppBarAction label="Edit" onClick={() => setEditing(true)} />}
				/>
			)}
		</div>
	);
}

export const TextAction: StoryObj = { render: () => <EditDemo /> };

// A long title takes the room the side lanes leave before it truncates; a
// short one stays at the bar's centre.
export const LongTitle: StoryObj = {
	render: () => (
		<div className="flex max-w-sm flex-col gap-4">
			<AppBar
				title="A rather long plane title that cannot possibly fit"
				subtitle="And a subtitle that runs on well past the edge of the bar"
				actions={<AppBarAction label="Search" icon={<Search />} />}
			/>
			<AppBar title="Short" actions={<AppBarAction label="Search" icon={<Search />} />} />
			<AppBar
				title="Two actions and a long title here"
				actions={
					<>
						<AppBarAction label="Add" icon={<Plus />} />
						<AppBarAction label="More" icon={<Ellipsis />} />
					</>
				}
			/>
		</div>
	),
};

// On a phone: touch on, 375 wide. Every action is a 44 target.
export const Touch: StoryObj = {
	render: () => (
		<Phone>
			<AppBar
				start={<AppBarBack />}
				title="Weekly review"
				subtitle="Planning"
				actions={
					<>
						<AppBarAction label="Add cell" icon={<Plus />} />
						<AppBarAction label="More" icon={<Ellipsis />} />
					</>
				}
			/>
			<Deeper />
		</Phone>
	),
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "Touch/AppBar",
};

export default meta;
