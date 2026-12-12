import type { Meta, StoryObj } from "@storybook/react-vite";
import { House, Search, Settings } from "lucide-react";
import { useState } from "react";
import { Phone } from "../../stories/phone";
import { Button } from "../actions/button";
import { Toaster, toast } from "../status/toast";
import { AppBar, AppBarAction } from "./app-bar";
import { AppFrame, AppFrameBody } from "./app-frame";
import { BottomBar, BottomBarItem } from "./bottom-bar";

// The page skeleton (./app-frame.tsx): the screen's own AppBar over its
// scroller, the bottom bar under it, the toaster in the overlay slot reading
// the frame's edges. "Edit" hides the bar: the screen takes its room.

const ROWS = Array.from({ length: 40 }, (_, i) => `Row ${i + 1}`);

function FrameDemo() {
	const [at, setAt] = useState("home");
	const [editing, setEditing] = useState(false);
	return (
		<AppFrame
			className="h-full"
			overlay={<Toaster />}
			bottomBar={
				<BottomBar label="Places" hidden={editing}>
					{[
						{ id: "home", label: "Home", icon: <House /> },
						{ id: "search", label: "Search", icon: <Search /> },
						{ id: "settings", label: "Settings", icon: <Settings /> },
					].map((p) => (
						<BottomBarItem
							key={p.id}
							label={p.label}
							icon={p.icon}
							active={at === p.id}
							onClick={() => setAt(p.id)}
						/>
					))}
				</BottomBar>
			}
		>
			{editing ? (
				<AppBar
					title="Edit rows"
					subtitle="Tap a row for its options"
					actions={<AppBarAction label="Done" onClick={() => setEditing(false)} />}
				/>
			) : (
				<AppBar
					title={at[0]?.toUpperCase() + at.slice(1)}
					actions={<AppBarAction label="Edit" onClick={() => setEditing(true)} />}
				/>
			)}
			<AppFrameBody>
				<div className="flex flex-col px-(--frame-gutter) pb-6">
					<Button
						variant="secondary"
						className="my-3 self-start"
						onClick={() => toast({ title: "Saved", tone: "ok" })}
					>
						Show a toast
					</Button>
					{ROWS.map((r) => (
						<p key={r} className="border-b border-border-subtle py-3 text-text-primary">
							{r}
						</p>
					))}
				</div>
			</AppFrameBody>
		</AppFrame>
	);
}

// In a 375 frame on a desktop page, mouse.
export const Default: StoryObj = {
	render: () => (
		<Phone>
			<FrameDemo />
		</Phone>
	),
	globals: { touch: "off" },
};

export const Touch: StoryObj = {
	render: () => (
		<Phone>
			<FrameDemo />
		</Phone>
	),
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "Touch/AppFrame",
};

export default meta;
