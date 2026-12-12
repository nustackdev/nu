import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { Phone } from "../../stories/phone";
import { AppBar, AppBarAction } from "./app-bar";
import { AppFrame } from "./app-frame";
import { Pager, PagerPage } from "./pager";

// Pages you swipe through (./pager.tsx). Swipe, drag the scrollbar-less
// scroller with a trackpad, or focus it and use the arrows. Each page
// scrolls up and down inside itself.

const PANES = ["Morning", "Inbox", "Projects", "Reading", "Evening"];
const ROWS = Array.from({ length: 30 }, (_, i) => `row ${i + 1}`);

function Page({ name }: { name: string }) {
	return (
		<PagerPage className="px-4">
			<h2 className="pt-4 pb-2 text-xl font-semibold text-text-primary">{name}</h2>
			{ROWS.map((row) => (
				<p key={row} className="border-b border-border-subtle py-3 text-sm text-text-secondary">
					{name} {row}
				</p>
			))}
		</PagerPage>
	);
}

function PagerDemo({ dots = false, locked = false }: { dots?: boolean; locked?: boolean }) {
	const [index, setIndex] = useState(1);
	return (
		<div className="flex h-[520px] max-w-sm flex-col border border-border-default">
			<p className="shrink-0 px-4 py-2 text-sm text-text-secondary">
				{PANES[index]} · {index + 1}/{PANES.length}
			</p>
			<Pager
				index={index}
				onIndexChange={setIndex}
				label="Desk"
				locked={locked}
				indicator={dots ? "dots" : undefined}
			>
				{PANES.map((p) => (
					<Page key={p} name={p} />
				))}
			</Pager>
		</div>
	);
}

export const Default: StoryObj = { render: () => <PagerDemo /> };

export const Dots: StoryObj = { render: () => <PagerDemo dots /> };

// A mode owns the screen: no swipe, no keys.
export const Locked: StoryObj = { render: () => <PagerDemo locked /> };

// On a phone: the AppBar says where you are ("Inbox · 2/5"), following the
// finger as a swipe moves (`onIndexPreview`), the pager under it as the
// screen's scroller. Edit locks it on its page.
function PhoneDemo() {
	const [index, setIndex] = useState(1);
	const [shown, setShown] = useState(1);
	const [editing, setEditing] = useState(false);
	return (
		<AppFrame className="h-full">
			{editing ? (
				<AppBar
					title="Edit cells"
					subtitle="The pager holds on this page"
					actions={<AppBarAction label="Done" onClick={() => setEditing(false)} />}
				/>
			) : (
				<AppBar
					title="Weekly review"
					subtitle={`${PANES[shown]} · ${shown + 1}/${PANES.length}`}
					actions={<AppBarAction label="Edit" onClick={() => setEditing(true)} />}
				/>
			)}
			<Pager
				index={index}
				onIndexChange={setIndex}
				onIndexPreview={setShown}
				label="Weekly review"
				locked={editing}
			>
				{PANES.map((p) => (
					<Page key={p} name={p} />
				))}
			</Pager>
		</AppFrame>
	);
}

export const Touch: StoryObj = {
	render: () => (
		<Phone>
			<PhoneDemo />
		</Phone>
	),
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "Touch/Pager",
};

export default meta;
