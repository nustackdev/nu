import type { Meta, StoryObj } from "@storybook/react-vite";
import { devicePair } from "../../stories/devices";
import { Button } from "../actions/button";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "./tooltip";

export const Default: StoryObj = {
	render: () => (
		<div className="p-8">
			<TooltipProvider>
				<Tooltip>
					<TooltipTrigger asChild>
						<Button variant="secondary">Hover me</Button>
					</TooltipTrigger>
					<TooltipContent>Tooltip content</TooltipContent>
				</Tooltip>
			</TooltipProvider>
		</div>
	),
};

export const Matrix: StoryObj = {
	render: () => (
		<div className="p-8">
			<TooltipProvider>
				<div className="mb-3 font-mono text-xs uppercase tracking-widest text-text-muted">
					sides
				</div>
				<div className="grid grid-cols-2 gap-6">
					<Tooltip>
						<TooltipTrigger asChild>
							<Button variant="secondary">Top</Button>
						</TooltipTrigger>
						<TooltipContent side="top">Top hint</TooltipContent>
					</Tooltip>
					<Tooltip>
						<TooltipTrigger asChild>
							<Button variant="secondary">Right</Button>
						</TooltipTrigger>
						<TooltipContent side="right">Right hint</TooltipContent>
					</Tooltip>
					<Tooltip>
						<TooltipTrigger asChild>
							<Button variant="secondary">Bottom</Button>
						</TooltipTrigger>
						<TooltipContent side="bottom">Bottom hint</TooltipContent>
					</Tooltip>
					<Tooltip>
						<TooltipTrigger asChild>
							<Button variant="secondary">Left</Button>
						</TooltipTrigger>
						<TooltipContent side="left">Left hint</TooltipContent>
					</Tooltip>
				</div>
			</TooltipProvider>
		</div>
	),
};

// Opened at load: on desktop the hint shows; in touch mode (a phone, or the
// Touch toolbar) it never opens, and the button stands alone.
export const Open: StoryObj = {
	render: () => (
		<div className="p-8">
			<TooltipProvider>
				<Tooltip defaultOpen>
					<TooltipTrigger asChild>
						<Button variant="secondary">Hover me</Button>
					</TooltipTrigger>
					<TooltipContent side="right">Tooltip content</TooltipContent>
				</Tooltip>
			</TooltipProvider>
		</div>
	),
};

const SHORT = "Roadmap";
const LONG = "Quarterly roadmap for the storage engine rewrite and its migration";

// Overflow mode: the full text of a truncated label, only while the ellipsis
// hides some of it. The short title never opens one; a `right` tooltip that
// would run off the window opens below.
export const Overflow: StoryObj = {
	render: () => (
		<div className="p-8">
			<TooltipProvider>
				<div className="w-48 space-y-2 text-sm text-text-primary">
					{[SHORT, LONG].map((title) => (
						<Tooltip key={title} overflow>
							<TooltipTrigger asChild>
								<button type="button" className="block w-full truncate text-left">
									{title}
								</button>
							</TooltipTrigger>
							<TooltipContent side="right">{title}</TooltipContent>
						</Tooltip>
					))}
				</div>
			</TooltipProvider>
		</div>
	),
};

const meta: Meta = {
	// Each story shows its desktop and phone forms side by side.
	decorators: [devicePair],
	title: "Overlays/Tooltip",
};

export default meta;
