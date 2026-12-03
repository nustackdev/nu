import type { Meta, StoryObj } from "@storybook/react-vite";
import {
	FileText,
	Hash,
	House,
	ListTodo,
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
import { DropdownMenuItem } from "./dropdown-menu";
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
import { FLOAT_TOUCH_BAR, type FloatStackState } from "./float-stack-model";
import { TextArea } from "./text-area";
import { TooltipProvider } from "./tooltip";

// Floating windows over an app's main surface (./float.tsx), gathered by one
// bar in the bottom right corner. Click an item to open or shut its window.
// The bar's ⋯ switches the layout: To bottom (windows stand on their items,
// several side by side), To side (one panel on the right, over the body,
// which pads itself to scroll what is under it into view), Free (windows
// anywhere: drag a header, pull the right or bottom edge, click one to bring
// it up). The ✕ at the bar's end closes everything. Type in Notes, scroll
// Logs, then shut, switch mode and reopen: nothing is lost.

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
		"Things to look at after the demo:\n- the bar in each mode\n- the side panel's padding\n- free windows",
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

function Plain({ text }: { text: string }) {
	return <div className="p-3 text-base text-text-secondary">{text}</div>;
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
	{
		id: "plan",
		title: "Release plan",
		icon: <ListTodo />,
		body: () => <Plain text="Cut the branch, run the suite on red, tag." />,
	},
];

// The extra floats ManyFloats opens.
const MORE: Doc[] = [
	{
		id: "term",
		title: "Terminal",
		icon: <Terminal />,
		body: () => <Plain text="$ npm run check" />,
	},
	{ id: "channel", title: "Release channel", icon: <Hash />, body: () => <Chat /> },
	{
		id: "draft",
		title: "Draft",
		icon: <FileText />,
		body: () => <Plain text="A draft, kept as typed." />,
	},
];

// Each window's actions: its more menu (the app's items), then the close.
// The minimize is the phone's alone; on a desktop it draws nothing.
function Floats({ docs, locked = {} }: { docs: Doc[]; locked?: Record<string, string> }) {
	return docs.map((d) => (
		<Float key={d.id} id={d.id} title={d.title} icon={d.icon} locked={locked[d.id]}>
			<FloatHeader>
				<FloatActions>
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
		case "mode":
			return `mode ${change.mode}`;
		case "resize":
			return change.size
				? `resized ${change.id} to ${change.size.width} x ${change.size.height}`
				: `default size for ${change.id}`;
		case "move":
			return change.point
				? `moved ${change.id} to ${change.point.x}, ${change.point.y}`
				: `cascade for ${change.id}`;
		case "sideWidth":
			return change.width === null ? "default panel width" : `panel ${change.width} wide`;
		case "closeAll":
			return `closed ${change.ids.join(", ") || "nothing"}`;
		case "minimize":
			return "minimized";
		default:
			return `${change.kind} ${change.id}`;
	}
}

// The main surface: a row of panes wider than the screen, as a desk would
// be. It scrolls sideways, and pads its end by the side panel's inset, so
// what the panel covers scrolls into view.
function Surface({ inset }: { inset: number }) {
	return (
		<div data-story-surface className="h-full overflow-auto">
			<div
				className="flex h-full w-max gap-3 p-6 transition-[padding] duration-(--duration-base) ease-out"
				style={{ paddingRight: 24 + inset }}
			>
				{Array.from({ length: 6 }, (_, i) => (
					<div
						// biome-ignore lint/suspicious/noArrayIndexKey: a fixed backdrop
						key={i}
						className="flex w-80 shrink-0 flex-col gap-2 rounded-md border border-border-default bg-bg-surface p-4"
					>
						<span className="text-base font-medium text-text-primary">Pane {i + 1}</span>
						{Array.from({ length: 14 }, (_, j) => (
							<span
								// biome-ignore lint/suspicious/noArrayIndexKey: a fixed backdrop
								key={j}
								className="text-sm text-text-muted"
							>
								Row {j + 1} of pane {i + 1}, under whatever floats over it.
							</span>
						))}
					</div>
				))}
			</div>
		</div>
	);
}

function FloatDemo({
	initial,
	docs = DOCS,
	max = 6,
	locked,
	barMenu = false,
	modes = true,
	offset,
	className = "flex h-screen flex-col",
}: {
	initial: Partial<FloatStackState>;
	docs?: Doc[];
	max?: number;
	locked?: Record<string, string>;
	barMenu?: boolean;
	modes?: boolean;
	offset?: number | { x?: number; y?: number };
	className?: string;
}) {
	const [state, setState, floats] = useFloatStack({ initial, max });
	const [said, setSaid] = useState("");
	const [inset, setInset] = useState(0);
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
					<span className="font-mono text-xs text-text-muted">
						{state.mode} · stack {state.order.join(" ") || "none"} · open{" "}
						{(state.mode === "side" ? (state.side ? [state.side] : []) : state.open).join(" ") ||
							"none"}
						{inset ? ` · inset ${inset}` : ""}
						{said ? ` · ${said}` : ""}
					</span>
				</div>
				{/* The stack lays itself over this box: the main surface, under the toolbar. */}
				<div className="relative min-h-0 flex-1">
					<Surface inset={inset} />
					<FloatStack
						state={state}
						onStateChange={(next, change) => {
							setState(next);
							setSaid(describeChange(change));
						}}
						onSideInsetChange={setInset}
						modes={modes}
						offset={offset}
						menu={
							barMenu ? (
								<DropdownMenuItem>
									<Settings />
									Window settings
								</DropdownMenuItem>
							) : undefined
						}
					>
						<Floats docs={docs} locked={locked} />
					</FloatStack>
				</div>
			</div>
		</TooltipProvider>
	);
}

const STACK = ["notes", "logs", "chat", "plan"];

// One window open, standing on its item; the item is its header.
export const Bottom: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK, open: ["chat"] }} barMenu />,
};

// Several open side by side, each on its own item. Pull a window's left or
// top edge to resize it; its item follows.
export const BottomSeveral: StoryObj = {
	render: () => (
		<FloatDemo
			initial={{
				order: STACK,
				open: ["notes", "chat"],
				sizes: { notes: { width: 320, height: 360 } },
			}}
		/>
	),
};

// One panel over the right of the body. The body pads its end by the
// panel's width: scroll the panes sideways to bring Pane 6 out from under
// it. Pull the panel's left edge to change its width.
export const Side: StoryObj = {
	render: () => <FloatDemo initial={{ mode: "side", order: STACK, side: "logs" }} />,
};

// Windows anywhere: drag one by its header, resize from the right or bottom
// edge or the corner, click one to bring it up.
export const Free: StoryObj = {
	render: () => (
		<FloatDemo
			initial={{
				mode: "free",
				order: STACK,
				open: ["logs", "notes", "chat"],
				positions: {
					logs: { x: 80, y: 40 },
					notes: { x: 360, y: 120 },
					chat: { x: 640, y: 60 },
				},
				sizes: {
					logs: { width: 380, height: 420 },
					notes: { width: 340, height: 300 },
					chat: { width: 360, height: 380 },
				},
			}}
		/>
	),
};

// The plan is open in the main surface (say): its item is dimmed, opens
// nothing, and its tooltip says why.
export const Locked: StoryObj = {
	render: () => (
		<FloatDemo
			initial={{ order: STACK, open: ["notes"] }}
			locked={{ plan: "Open in the main surface" }}
		/>
	),
};

export const LockedSide: StoryObj = {
	render: () => (
		<FloatDemo
			initial={{ mode: "side", order: STACK, side: "notes" }}
			locked={{ plan: "Open in the main surface" }}
		/>
	),
};

// The ✕ at the bar's end closes every float; the bar goes with them. Open
// them again from the toolbar.
export const CloseAll: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK, open: ["notes", "logs"] }} />,
};

// Seven floats, a cap of eight: the bar grows, upright in free.
export const ManyFloats: StoryObj = {
	render: () => (
		<FloatDemo
			initial={{ mode: "free", order: [...DOCS, ...MORE].map((d) => d.id), open: ["term"] }}
			docs={[...DOCS, ...MORE]}
			max={8}
		/>
	),
};

/** The bar's menu without the modes: only the app's items, or no menu chip at all without them. */
export const NoModes: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK, open: ["chat"] }} modes={false} barMenu />,
};

export const NoModesNoMenu: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK, open: ["chat"] }} modes={false} />,
};

/** The bar placed further in: 32 off the right, 16 off the bottom. The side window follows. */
export const Offset: StoryObj = {
	render: () => (
		<FloatDemo initial={{ mode: "side", order: STACK, side: "chat" }} offset={{ x: 32, y: 16 }} />
	),
};

export const Empty: StoryObj = {
	render: () => <FloatDemo initial={{}} />,
};

export const Dark: StoryObj = {
	render: () => <FloatDemo initial={{ order: STACK, open: ["notes", "chat"] }} barMenu />,
	globals: { theme: "dark" },
};

export const DarkSide: StoryObj = {
	render: () => <FloatDemo initial={{ mode: "side", order: STACK, side: "chat" }} />,
	globals: { theme: "dark" },
};

export const DarkFree: StoryObj = {
	render: () => (
		<FloatDemo
			initial={{
				mode: "free",
				order: STACK,
				open: ["logs", "chat"],
				positions: { logs: { x: 80, y: 40 }, chat: { x: 420, y: 100 } },
			}}
			locked={{ plan: "Open in the main surface" }}
		/>
	),
	globals: { theme: "dark" },
};

// On a phone there are no modes and no bar: the front float is a sheet, the
// tab bar under its handle. Tabs behind are icons; tap one to switch. Swipe
// the handle or the header down (or tap the chevron) for the mini player;
// swipe up, tap the handle or any tab to bring it back.
export const Touch: StoryObj = {
	render: () => (
		<Phone>
			<FloatDemo initial={{ order: STACK.slice(0, 3) }} className="flex h-full flex-col" />
		</Phone>
	),
	globals: { touch: "on" },
};

// The mini player: the handle and the header on the bottom edge, the main
// surface live above it.
export const TouchMinimized: StoryObj = {
	render: () => (
		<Phone>
			<FloatDemo
				initial={{ order: STACK.slice(0, 3), minimized: true }}
				className="flex h-full flex-col"
			/>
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
// pads its bottom by the bar's height while minimized.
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
						<Floats docs={DOCS} />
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
			<FrameFloatDemo initial={{ order: STACK.slice(0, 3) }} />
		</Phone>
	),
	globals: { touch: "on" },
};

export const TouchInFrameMinimized: StoryObj = {
	render: () => (
		<Phone>
			<FrameFloatDemo initial={{ order: STACK.slice(0, 3), minimized: true }} />
		</Phone>
	),
	globals: { touch: "on" },
};

const meta: Meta = {
	title: "UI/Float",
};
export default meta;
