import type { Meta, StoryObj } from "@storybook/react-vite";
import { Ellipsis, House, LayoutGrid, Menu, Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "../components/actions/button";
import { Input } from "../components/inputs/input";
import { Toaster, toast } from "../components/status/toast";
import { AppBar, AppBarAction, AppBarBack } from "../components/touch/app-bar";
import { AppFrame, AppFrameBody } from "../components/touch/app-frame";
import { BottomBar, BottomBarItem } from "../components/touch/bottom-bar";
import { Pager, PagerPage } from "../components/touch/pager";
import { Screen, ScreenContent } from "../components/touch/screen";
import { History, useEntry, useMark } from "../tree/history";
import { Phone } from "./phone";

// The phone chrome together: AppFrame, each screen's own AppBar, the
// BottomBar, the sidebar as a Screen on the history mark "sidebar", and
// a Pager desk. Every move is one History move, so the AppBar's back, the
// browser's back and the Screen's swipe all walk the same stack:
//
//   - open a plane from Home, then back (the ‹ shows only now)
//   - Planes in the bar opens the sidebar; back, a swipe left or Planes again
//     closes it. A row in it closes it first and then opens the plane, so
//     back from the plane lands on Home, not on the sidebar
//   - Desk pages sideways, its n/m in the AppBar; Edit locks the pager and
//     hides the bar
//
// The screens live in the hash of this story's page ("#/plane/ideas"), so
// the story's own url stays put.

const PLANES = ["Favorites", "Weekly review", "Ideas", "Reading list", "Journal", "Recipes"];
const PANES = ["Morning", "Inbox", "Projects", "Reading", "Evening"];
const ROWS = Array.from({ length: 24 }, (_, i) => `Row ${i + 1}`);

type Route =
	| { kind: "home" }
	| { kind: "search" }
	| { kind: "desk" }
	| { kind: "plane"; name: string };

function screenOf(hash: string): Route {
	const [, kind, rest] = hash.match(/^#\/([a-z]+)(?:\/(.*))?$/) ?? [];
	if (kind === "search") return { kind: "search" };
	if (kind === "desk") return { kind: "desk" };
	if (kind === "plane" && rest) return { kind: "plane", name: decodeURIComponent(rest) };
	return { kind: "home" };
}

function hrefOf(screen: string): string {
	const { pathname, search } = window.location;
	return `${pathname}${search}#/${screen}`;
}

/** Go to `screen`, leaving the sidebar first when it is open. */
function go(screen: string): void {
	History.dropMark("sidebar", () => History.push(hrefOf(screen)));
}

function PlaneRow({ name }: { name: string }) {
	return (
		<Button
			variant="ghost"
			size="lg"
			className="w-full justify-start px-3"
			onClick={() => go(`plane/${encodeURIComponent(name)}`)}
		>
			{name}
		</Button>
	);
}

function Home() {
	return (
		<>
			<AppBar start={<AppBarBack />} title="Home" />
			<AppFrameBody gutter={false} className="px-[calc(var(--frame-gutter)-0.75rem)] pb-6">
				<p className="px-3 py-3 text-sm text-text-secondary">
					Open a plane, then go back with the ‹.
				</p>
				{PLANES.map((p) => (
					<PlaneRow key={p} name={p} />
				))}
			</AppFrameBody>
		</>
	);
}

function Plane({ name }: { name: string }) {
	return (
		<>
			<AppBar
				start={<AppBarBack />}
				title={name}
				subtitle="Plane"
				actions={
					<>
						<AppBarAction
							label="Add cell"
							icon={<Plus />}
							onClick={() => toast({ title: "Cell added", tone: "ok" })}
						/>
						<AppBarAction label="More" icon={<Ellipsis />} />
					</>
				}
			/>
			<AppFrameBody className="pb-6">
				{ROWS.map((r) => (
					<p key={r} className="border-b border-border-subtle py-3 text-text-primary">
						{name}: {r}
					</p>
				))}
			</AppFrameBody>
		</>
	);
}

function SearchScreen() {
	return (
		<>
			<AppBar start={<AppBarBack />} title="Search" />
			<AppFrameBody className="pt-2 pb-6">
				<Input size="lg" placeholder="Search planes" aria-label="Search planes" />
			</AppFrameBody>
		</>
	);
}

function Desk({ editing, onEditing }: { editing: boolean; onEditing: (on: boolean) => void }) {
	const [index, setIndex] = useState(0);
	return (
		<>
			{editing ? (
				<AppBar
					title="Edit cells"
					subtitle="Tap a cell for its options"
					actions={<AppBarAction label="Done" onClick={() => onEditing(false)} />}
				/>
			) : (
				<AppBar
					start={<AppBarBack />}
					title="Weekly review"
					subtitle={`${PANES[index]} · ${index + 1}/${PANES.length}`}
					actions={<AppBarAction label="Edit" onClick={() => onEditing(true)} />}
				/>
			)}
			<Pager index={index} onIndexChange={setIndex} label="Weekly review" locked={editing}>
				{PANES.map((p) => (
					<PagerPage key={p} className="px-(--frame-gutter) pb-6">
						{ROWS.map((r) => (
							<p key={r} className="border-b border-border-subtle py-3 text-text-primary">
								{p}: {r}
							</p>
						))}
					</PagerPage>
				))}
			</Pager>
		</>
	);
}

function Shell() {
	const entry = useEntry();
	const screen = screenOf(entry.hash);
	const sidebar = useMark("sidebar") !== undefined;
	const [editing, setEditing] = useState(false);

	// A fresh load: no stale marks, and a screen in the hash.
	useEffect(() => {
		History.settleMarks();
		if (!History.current().hash.startsWith("#/")) History.replace(hrefOf("home"));
	}, []);
	// Edit mode belongs to the desk.
	useEffect(() => {
		if (screen.kind !== "desk") setEditing(false);
	}, [screen.kind]);

	const toggleSidebar = () => (sidebar ? History.dropMark("sidebar") : History.pushMark("sidebar"));
	const at = (kind: Route["kind"]) => !sidebar && screen.kind === kind;

	return (
		<AppFrame
			className="h-full"
			overlay={
				<>
					<Screen mark="sidebar">
						<ScreenContent side="left" aria-label="Planes">
							<AppBar title="Planes" actions={<AppBarAction label="Add plane" icon={<Plus />} />} />
							<AppFrameBody gutter={false} className="px-[calc(var(--frame-gutter)-0.75rem)] pb-6">
								{PLANES.map((p) => (
									<PlaneRow key={p} name={p} />
								))}
							</AppFrameBody>
						</ScreenContent>
					</Screen>
					<Toaster />
				</>
			}
			bottomBar={
				<BottomBar label="Places" hidden={editing}>
					<BottomBarItem
						label="Planes"
						icon={<Menu />}
						active={sidebar}
						aria-expanded={sidebar}
						onClick={toggleSidebar}
					/>
					<BottomBarItem
						label="Home"
						icon={<House />}
						active={at("home")}
						onClick={() => go("home")}
					/>
					<BottomBarItem
						label="Desk"
						icon={<LayoutGrid />}
						active={at("desk")}
						onClick={() => go("desk")}
					/>
					<BottomBarItem
						label="Search"
						icon={<Search />}
						active={at("search")}
						onClick={() => go("search")}
					/>
				</BottomBar>
			}
		>
			{screen.kind === "plane" ? (
				<Plane name={screen.name} />
			) : screen.kind === "search" ? (
				<SearchScreen />
			) : screen.kind === "desk" ? (
				<Desk editing={editing} onEditing={setEditing} />
			) : (
				<Home />
			)}
		</AppFrame>
	);
}

export const PhoneShell: StoryObj = {
	name: "Phone shell",
	render: () => (
		<Phone>
			<Shell />
		</Phone>
	),
	globals: { touch: "on" },
};

// The same shell with a mouse: the chrome is layout, not touch only.
export const PhoneShellMouse: StoryObj = {
	name: "Phone shell, mouse",
	render: () => (
		<Phone>
			<Shell />
		</Phone>
	),
	globals: { touch: "off" },
};

const meta: Meta = {
	title: "Touch/Phone Shell",
};

export default meta;
