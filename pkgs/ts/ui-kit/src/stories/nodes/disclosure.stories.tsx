// Nodes/Layout/Disclosure: the containers that open and close over their children,
// as a program draws them. A Collapsible folds a region in place, open and
// closed, with a Card as its body; with a header child its trigger row holds
// anything (a status dot, a truncating name, a badge, a button), and an
// Accordion section takes one the same way. A Drawer slides in from the right
// over the page with a Form as its body, once with a string title and once
// with a Row at `header` in its place. A Dialog headed by a Row, and a Popover
// whose trigger is an avatar and a name in one button and whose panel is
// headed by a Row. The overlays portal to <body>, so each renders alone in a
// hidden story that the visible one frames once per theme.

import type { Meta, StoryObj } from "@storybook/react-vite";
import { FramePair, NodeSolo, NodeStage, SinkPage, sinkParameters, step } from "./harness";

// The light pin rides each visible story, not the meta, so the hidden pane
// takes the theme its frame asks for.
const meta: Meta = {
	title: "Nodes/Layout/Disclosure",
	parameters: { layout: "fullscreen" },
};

export default meta;

type Story = StoryObj;

export const Collapsible: Story = {
	parameters: sinkParameters,
	render: () => {
		const col = step("disclosure-collapsible", "Column", { gap: 2 });
		const open = step("open", "Collapsible", { title: "Deploy details", open: true });
		const card = step("card", "Card", { title: "web-03", subtitle: "eu-central, 4 vCPU" });
		const closed = step("closed", "Collapsible", { title: "Advanced settings", open: false });
		return (
			<NodeStage
				root="disclosure-collapsible"
				label="one open with a Card inside, one closed"
				chains={[
					[col, open, card, step("status", "Badge", { label: "healthy", variant: "ok" })],
					[col, open, card, step("note", "Text", { value: "Last deploy 12 minutes ago." })],
					[col, closed, step("hidden", "Text", { value: "Folded away." })],
				]}
			/>
		);
	},
};

// A header Row: a status dot, a name that grows and truncates, a badge and a
// button. A click on the name or the empty space toggles; the button does not.
function headerRow(seg: string, name: string, tone: string, badge: string) {
	const row = step(seg, "Row", { gap: 2, grow: { name: 1 } });
	return [
		[row, step("dot", "StatusDot", { tone })],
		[row, step("name", "Text", { value: name, lines: 1, weight: "medium" })],
		[row, step("state", "Badge", { label: badge })],
		[row, step("open", "Button", { label: "Open", variant: "ghost", size: "sm" })],
	];
}

export const CollapsibleHeader: Story = {
	parameters: sinkParameters,
	render: () => {
		const col = step("disclosure-collapsible-header", "Column", { gap: 2 });
		const done = step("done", "Collapsible", { open: true });
		const busy = step("busy", "Collapsible", { open: false });
		return (
			<NodeStage
				root="disclosure-collapsible-header"
				label="header rows with controls; the row toggles, the button does not"
				chains={[
					...headerRow("header", "read_file src/nu/lang/runtime.py", "ok", "done").map((c) => [
						col,
						done,
						...c,
					]),
					[col, done, step("out", "Text", { value: "212 lines read.", tone: "muted" })],
					...headerRow("header", "run_tests tests/nustd/ui", "warn", "running").map((c) => [
						col,
						busy,
						...c,
					]),
					[col, busy, step("out", "Text", { value: "Folded away." })],
				]}
			/>
		);
	},
};

export const AccordionHeader: Story = {
	parameters: sinkParameters,
	render: () => {
		const acc = step("disclosure-accordion-header", "Accordion", {
			sections: [
				{ id: "build", label: "Build" },
				{ id: "deploy", label: "Deploy" },
			],
			open: ["build"],
		});
		return (
			<NodeStage
				root="disclosure-accordion-header"
				label="one section with a header row, one with its plain label"
				chains={[
					...headerRow("header:build", "Build web-03", "ok", "passed").map((c) => [acc, ...c]),
					[acc, step("build", "Text", { value: "Built in 42s." })],
					[acc, step("deploy", "Text", { value: "Not deployed yet." })],
				]}
			/>
		);
	},
};

// Hidden: the whole document is the frame, so the portal keeps its theme.
export const DrawerPane: Story = {
	tags: ["!dev", "!autodocs"],
	render: () => {
		const col = step("disclosure-drawer", "Column", { gap: 3 });
		const drawer = step("inspector", "Drawer", {
			title: "Edit host",
			open: true,
			side: "right",
			width: 320,
		});
		const form = step("form", "Form", { gap: 4 });
		return (
			<NodeSolo
				root="disclosure-drawer"
				chains={[
					[col, step("heading", "Heading", { label: "Hosts" })],
					[
						col,
						step("intro", "Text", { value: "The page under the drawer, dimmed by the scrim." }),
					],
					[col, drawer, step("hint", "Text", { value: "Changes apply on the next deploy." })],
					[col, drawer, form, step("name", "Input", { label: "Host name", placeholder: "web-03" })],
					[
						col,
						drawer,
						form,
						step("region", "Input", { label: "Region", placeholder: "eu-central" }),
					],
					[col, drawer, form, step("save", "Button", { label: "Save changes" })],
				]}
			/>
		);
	},
};

// Hidden: a drawer headed by a Row (status dot, host name cut to one line, a
// badge) in place of its title, the close button kept beside it.
export const DrawerHeaderPane: Story = {
	tags: ["!dev", "!autodocs"],
	render: () => {
		const col = step("disclosure-drawer-header", "Column", { gap: 3 });
		const drawer = step("inspector", "Drawer", { open: true, side: "right", width: 320 });
		const head = step("header", "Row", { gap: 2, grow: { name: 1 } });
		return (
			<NodeSolo
				root="disclosure-drawer-header"
				chains={[
					[col, step("heading", "Heading", { label: "Hosts" })],
					[col, drawer, head, step("dot", "StatusDot", { tone: "ok" })],
					[
						col,
						drawer,
						head,
						step("name", "Text", {
							value: "web-03.eu-central.cluster.internal",
							weight: "semibold",
							lines: 1,
						}),
					],
					[col, drawer, head, step("role", "Badge", { label: "primary" })],
					[col, drawer, step("hint", "Text", { value: "4 vCPU, 16 GB, up 12 days." })],
				]}
			/>
		);
	},
};

export const Drawer: Story = {
	parameters: sinkParameters,
	render: () => (
		<SinkPage
			title="Drawer"
			description="Open on the right with a Form as its body, then with a Row at `header` in place of the title. One frame per theme so the portal keeps its theme."
		>
			<div className="flex flex-col gap-6 py-6">
				<FramePair
					storyId="nodes-layout-disclosure--drawer-pane"
					label="Drawer, right, sm"
					height={460}
				/>
				<FramePair
					storyId="nodes-layout-disclosure--drawer-header-pane"
					label="Drawer, header Row in place of the title"
					height={320}
				/>
			</div>
		</SinkPage>
	),
};

// Hidden: a dialog headed by a Row (icon, name, badge), the close button kept.
export const DialogHeaderPane: Story = {
	tags: ["!dev", "!autodocs"],
	render: () => {
		const col = step("disclosure-dialog-header", "Column", { gap: 3 });
		const dialog = step("confirm", "Dialog", { open: true, width: 420 });
		const head = step("header", "Row", { gap: 2 });
		return (
			<NodeSolo
				root="disclosure-dialog-header"
				chains={[
					[col, step("heading", "Heading", { label: "Deploys" })],
					[col, dialog, head, step("icon", "Icon", { name: "rocket", tone: "accent" })],
					[
						col,
						dialog,
						head,
						step("title", "Text", { value: "Deploy web-03", size: "lg", weight: "semibold" }),
					],
					[col, dialog, head, step("env", "Badge", { label: "prod", variant: "warn" })],
					[col, dialog, step("note", "Text", { value: "Rolls out to 4 hosts, one at a time." })],
					[col, dialog, step("go", "Button", { label: "Deploy" })],
				]}
			/>
		);
	},
};

export const Dialog: Story = {
	parameters: sinkParameters,
	render: () => (
		<SinkPage
			title="Dialog"
			description="A Row at `header` in place of the title, the close button kept; the dialog is named by it."
		>
			<div className="py-6">
				<FramePair
					storyId="nodes-layout-disclosure--dialog-header-pane"
					label="Dialog, header Row"
					height={340}
				/>
			</div>
		</SinkPage>
	),
};

// Hidden: an open popover whose trigger is an avatar and a name in one button,
// and whose panel is headed by a Row in place of its title.
export const PopoverHeaderPane: Story = {
	tags: ["!dev", "!autodocs"],
	render: () => {
		const row = step("disclosure-popover-header", "Row", { gap: 3, justify: "end" });
		const pop = step("account", "Popover", {
			tooltip: "Account",
			variant: "ghost",
			open: true,
			width: 260,
		});
		const trigger = step("trigger", "Row", { gap: 2 });
		const head = step("header", "Row", { gap: 2 });
		return (
			<NodeSolo
				root="disclosure-popover-header"
				chains={[
					[row, pop, trigger, step("avatar", "Avatar", { name: "Ada Lovelace", size: "sm" })],
					[row, pop, trigger, step("name", "Text", { value: "Ada", size: "sm" })],
					[row, pop, head, step("who", "Text", { value: "ada@example.com", lines: 1 })],
					[row, pop, head, step("plan", "Badge", { label: "pro" })],
					[row, pop, step("settings", "Button", { label: "Settings", variant: "ghost" })],
					[row, pop, step("out", "Button", { label: "Sign out", variant: "ghost" })],
				]}
			/>
		);
	},
};

export const Popover: Story = {
	parameters: sinkParameters,
	render: () => (
		<SinkPage
			title="Popover"
			description="A Row at `trigger` drawn inside one button, and a Row at `header` heading the panel."
		>
			<div className="py-6">
				<FramePair
					storyId="nodes-layout-disclosure--popover-header-pane"
					label="Popover, trigger and header Rows"
					height={300}
				/>
			</div>
		</SinkPage>
	),
};
