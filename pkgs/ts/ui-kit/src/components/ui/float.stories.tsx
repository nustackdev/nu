import type { Meta, StoryObj } from "@storybook/react-vite";
import {
	FileText,
	Hash,
	House,
	Maximize2,
	MessageSquare,
	NotebookPen,
	PanelRight,
	ScrollText,
	Search,
	Settings,
	Terminal,
} from "lucide-react";
import { type ReactNode, useState } from "react";
import { Phone } from "../../stories/phone";
import { AppBar } from "./app-bar";
import { AppFrame, AppFrameBody } from "./app-frame";
import { BottomBar, BottomBarItem } from "./bottom-bar";
import { Button } from "./button";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuTrigger,
} from "./dropdown-menu";
import {
	Float,
	FloatActions,
	type FloatChange,
	FloatClose,
	FloatContent,
	FloatHeader,
	FloatMenu,
	FloatMinimize,
	FloatStack,
	useFloatStack,
} from "./float";
import { FLOAT_TOUCH_BAR, type FloatCorner, type FloatStackState } from "./float-stack-model";
import { TextArea } from "./text-area";
import { TooltipProvider } from "./tooltip";

// Floating windows over an app's main surface (./float.tsx): one window,
// a tab per float. Click a tab to bring its float forward (the tabs stay
// put), minimize to shade the window to its tab bar, a tab click restores.
// Drag the grip at the header's start, or its empty space, to another
// corner: an outline shows where it lands (click the grip, or use the more
// menu, to pick one instead). The more menu is always there: the app's
// items, then the corners. Pull an inner edge or the inner corner to
// resize (or focus one and use the arrows, double click it for the default
// size). Type in Notes,
// scroll Logs, then switch: nothing is lost. Open a fourth and the leftmost
// tab not in front is evicted, named under the buttons.

type Doc = { id: string; title: string; icon: ReactNode; body: () => ReactNode };

const LOG_LINES = Array.from(
	{ length: 240 },
	(_, i) =>
		`${String(9 + Math.floor(i / 60)).padStart(2, "0")}:${String(i % 60).padStart(2, "0")}  ${
			["build", "deploy", "check", "sync"][i % 4]
		} step ${i + 1} ${i % 7 === 0 ? "warn: slow" : "ok"}`,
);

function Notes() {
	const [text, setText] = useState(
		"Things to look at after the demo:\n- the tab bar\n- the shade\n- the grip",
	);
	return (
		<div className="flex h-full flex-col gap-2 p-3">
			<TextArea
				aria-label="Notes"
				value={text}
				onChange={(e) => setText(e.target.value)}
				className="min-h-0 flex-1 resize-none"
			/>
			<p className="text-xs text-text-muted">{text.length} characters, kept across switches</p>
		</div>
	);
}

function Logs() {
	return (
		<div className="px-3 py-2 font-mono text-xs leading-5 text-text-secondary">
			{LOG_LINES.map((line) => (
				<div key={line} className={line.includes("warn") ? "text-status-warn" : undefined}>
					{line}
				</div>
			))}
		</div>
	);
}

function Chat() {
	const lines = [
		["you", "Can you check why the deploy took 4 minutes?"],
		["sonny", "The sync step waited on the cache lock twice. It cleared on retry."],
		["you", "Pin that in the notes."],
		["sonny", "Done. It is the third line now."],
	];
	return (
		<div className="flex flex-col gap-3 p-3 text-base">
			{lines.map(([who, text]) => (
				<div key={text} className="flex flex-col gap-0.5">
					<span className="text-xs text-text-muted">{who}</span>
					<span className="text-text-primary">{text}</span>
				</div>
			))}
		</div>
	);
}

function Draft() {
	return (
		<div className="flex flex-col gap-2 p-3 text-base text-text-secondary">
			<p>A fourth float. Opening it past the cap of three closed the leftmost tab.</p>
		</div>
	);
}

const DOCS: Doc[] = [
	{ id: "notes", title: "Notes", icon: <NotebookPen />, body: () => <Notes /> },
	{ id: "logs", title: "Deploy logs", icon: <ScrollText />, body: () => <Logs /> },
	{
		id: "chat",
		title: "Chat about the slow deploy and the cache lock",
		icon: <MessageSquare />,
		body: () => <Chat />,
	},
	{ id: "draft", title: "Draft", icon: <FileText />, body: () => <Draft /> },
];

// The extra floats ManyTabs opens, past the default cap.
const MORE: Doc[] = [
	{ id: "term", title: "Terminal", icon: <Terminal />, body: () => <Draft /> },
	{ id: "channel", title: "Release channel", icon: <Hash />, body: () => <Chat /> },
];

// The app's items in the header's more menu; the stack adds the corners
// after them (and none on touch).
function Floats({ docs = DOCS, appItems = true }: { docs?: Doc[]; appItems?: boolean }) {
	return docs.map((d) => (
		<Float key={d.id} id={d.id} title={d.title} icon={d.icon}>
			<FloatHeader>
				<FloatActions>
					{appItems && (
						<FloatMenu>
							<DropdownMenuItem>
								<PanelRight />
								Open to the side
							</DropdownMenuItem>
							<DropdownMenuItem>
								<Maximize2 />
								Open full
							</DropdownMenuItem>
						</FloatMenu>
					)}
					<FloatMinimize />
					<FloatClose />
				</FloatActions>
			</FloatHeader>
			<FloatContent>{d.body()}</FloatContent>
		</Float>
	));
}

function describeChange(change: FloatChange): string {
	switch (change.kind) {
		case "move":
			return `moved to ${change.corner}`;
		case "resize":
			return change.size
				? `resized to ${change.size.width} x ${change.size.height}`
				: "default size";
		case "minimize":
			return "minimized";
		case "restore":
			return `restored ${change.id}`;
		default:
			return `${change.kind} ${change.id}`;
	}
}

function Surface() {
	return (
		<div className="grid h-full grid-cols-3 content-start gap-3 overflow-auto p-6 max-sm:grid-cols-1">
			{Array.from({ length: 9 }, (_, i) => (
				<div
					// biome-ignore lint/suspicious/noArrayIndexKey: a fixed backdrop
					key={i}
					className="h-40 rounded-md border border-border-default bg-bg-surface p-3 text-sm text-text-muted"
				>
					Main surface card {i + 1}
				</div>
			))}
		</div>
	);
}

function FloatDemo({
	initial,
	docs = DOCS,
	max,
	appItems,
	className = "flex h-screen flex-col",
}: {
	initial: Partial<FloatStackState>;
	docs?: Doc[];
	max?: number;
	appItems?: boolean;
	className?: string;
}) {
	const [state, setState, floats] = useFloatStack({ initial, max });
	const [said, setSaid] = useState("");
	return (
		<TooltipProvider>
			<div className={className}>
				<div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-border-default px-6 py-3">
					{docs.map((d) => (
						<Button
							key={d.id}
							size="sm"
							variant="secondary"
							onClick={() => {
								const evicted = floats.open(d.id);
								setSaid(
									evicted.length
										? `opened ${d.id}, evicted ${evicted.join(", ")}`
										: `opened ${d.id}`,
								);
							}}
						>
							{d.title.split(" ")[0]}
						</Button>
					))}
					{/* Opening from a menu item: focus lands in the float, not back on the trigger. */}
					<DropdownMenu>
						<DropdownMenuTrigger asChild>
							<Button size="sm" variant="ghost" data-open-menu>
								Open from menu
							</Button>
						</DropdownMenuTrigger>
						<DropdownMenuContent align="start">
							{docs.map((d) => (
								<DropdownMenuItem key={d.id} onSelect={() => floats.open(d.id)}>
									{d.icon}
									{d.title}
								</DropdownMenuItem>
							))}
						</DropdownMenuContent>
					</DropdownMenu>
					<span className="font-mono text-xs text-text-muted">
						{state.corner} · tabs {state.order.join(" ") || "none"} · front {state.front ?? "-"}
						{state.minimized ? " · minimized" : ""}
						{said ? ` · ${said}` : ""}
					</span>
				</div>
				{/* The stack lays itself over this box: the main surface, under the toolbar. */}
				<div className="relative min-h-0 flex-1">
					<Surface />
					<FloatStack
						state={state}
						onStateChange={(next, change) => {
							setState(next);
							setSaid(describeChange(change));
						}}
					>
						<Floats docs={docs} appItems={appItems} />
					</FloatStack>
				</div>
			</div>
		</TooltipProvider>
	);
}

const STACK = ["notes", "logs", "chat"];

export const Single: StoryObj = {
	render: () => <FloatDemo initial={{ order: ["notes"] }} />,
};

export const Stack: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK }} />,
};

export const Minimized: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK, minimized: true }} />,
};

const corner = (c: FloatCorner): StoryObj => ({
	render: () => <FloatDemo initial={{ order: STACK, corner: c }} />,
});

export const TopLeft = corner("top-left");
export const TopRight = corner("top-right");
export const BottomLeft = corner("bottom-left");
export const BottomRight = corner("bottom-right");

export const LongContent: StoryObj = {
	render: () => <FloatDemo initial={{ order: ["notes", "logs"] }} />,
};

// A cap of six on a narrow frame: the tabs narrow to their floor, then the
// bar scrolls sideways, keeping the front tab in view.
export const ManyTabs: StoryObj = {
	render: () => (
		<FloatDemo
			initial={{
				order: [...DOCS, ...MORE].map((d) => d.id),
				front: "logs",
				size: { width: 300, height: 480 },
			}}
			docs={[...DOCS, ...MORE]}
			max={6}
		/>
	),
};

// No items of the app's: the more menu is still there, the corners alone.
// On touch it would not show.
export const NoAppItems: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK }} appItems={false} />,
};

export const Dark: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK }} />,
	globals: { theme: "dark" },
};

export const Light: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK }} />,
	globals: { theme: "light" },
};

// On a phone: the front float is a sheet, the tab bar under its handle.
// Tabs behind are icons; tap one to switch. Swipe the handle or the header
// down (or tap the chevron) for the mini player; swipe up, tap the handle or
// any tab to bring it back.
export const Touch: StoryObj = {
	render: () => (
		<Phone>
			<FloatDemo initial={{ order: STACK }} className="flex h-full flex-col" />
		</Phone>
	),
	globals: { touch: "on" },
};

// The mini player: the handle and the header on the bottom edge, the main
// surface live above it.
export const TouchMinimized: StoryObj = {
	render: () => (
		<Phone>
			<FloatDemo initial={{ order: STACK, minimized: true }} className="flex h-full flex-col" />
		</Phone>
	),
	globals: { touch: "on" },
};

// A long scroll in front: the body scrolls under a finger, only the handle
// and the header take the swipe. Notes holds a text area for the keyboard.
export const TouchLongContent: StoryObj = {
	render: () => (
		<Phone>
			<FloatDemo
				initial={{ order: ["notes", "logs"], front: "logs" }}
				className="flex h-full flex-col"
			/>
		</Phone>
	),
	globals: { touch: "on" },
};

// The phone app's way: the stack in the AppFrame's overlay slot. The sheet
// and the mini player stand on the BottomBar, never under it, and the screen
// pads its bottom by the bar's height while minimized. Notes holds a text
// area for the keyboard.
function FrameFloatDemo({ initial }: { initial: Partial<FloatStackState> }) {
	const [state, setState, floats] = useFloatStack({ initial });
	const [at, setAt] = useState("home");
	const up = state.order.length > 0;
	return (
		<TooltipProvider>
			<AppFrame
				className="h-full"
				overlay={
					<FloatStack state={state} onStateChange={setState}>
						<Floats />
					</FloatStack>
				}
				bottomBar={
					<BottomBar label="Places">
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
				<AppBar title="Home" />
				<AppFrameBody>
					<div
						className="flex flex-col gap-3 py-3"
						style={{ paddingBottom: up && state.minimized ? FLOAT_TOUCH_BAR : undefined }}
					>
						<div className="flex flex-wrap gap-2">
							{DOCS.map((d) => (
								<Button key={d.id} size="sm" variant="secondary" onClick={() => floats.open(d.id)}>
									{d.title.split(" ")[0]}
								</Button>
							))}
						</div>
						{Array.from({ length: 12 }, (_, i) => (
							<div
								// biome-ignore lint/suspicious/noArrayIndexKey: a fixed backdrop
								key={i}
								className="h-24 rounded-md border border-border-default bg-bg-surface p-3 text-sm text-text-muted"
							>
								Main surface card {i + 1}
							</div>
						))}
					</div>
				</AppFrameBody>
			</AppFrame>
		</TooltipProvider>
	);
}

export const TouchInFrame: StoryObj = {
	render: () => (
		<Phone>
			<FrameFloatDemo initial={{ order: STACK }} />
		</Phone>
	),
	globals: { touch: "on" },
};

export const TouchInFrameMinimized: StoryObj = {
	render: () => (
		<Phone>
			<FrameFloatDemo initial={{ order: STACK, minimized: true }} />
		</Phone>
	),
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "UI/Float",
};
export default meta;
