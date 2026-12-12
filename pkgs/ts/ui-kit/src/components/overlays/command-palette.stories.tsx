import type { Meta, StoryObj } from "@storybook/react-vite";
import { Calendar, LayoutDashboard, Settings, User } from "lucide-react";
import { useState } from "react";
import { devicePair } from "../../stories/devices";
import { Button } from "../actions/button";
import {
	CommandEmpty,
	CommandGroup,
	CommandInput,
	CommandItem,
	CommandList,
	CommandPalette,
	CommandSeparator,
	CommandShortcut,
	useCommandPaletteHotkey,
} from "./command-palette";

function Sample({ initialOpen = false }: { initialOpen?: boolean }) {
	const [open, setOpen] = useState(initialOpen);
	useCommandPaletteHotkey(setOpen);
	return (
		<>
			<div className="mb-3 text-sm text-text-secondary">
				Press{" "}
				<kbd className="rounded-sm bg-bg-sunken border border-border-subtle px-1.5 py-0.5 font-mono text-xs">
					⌘K
				</kbd>{" "}
				or click the button to open.
			</div>
			<Button onClick={() => setOpen(true)}>Open palette</Button>
			<CommandPalette open={open} onOpenChange={setOpen}>
				<CommandInput placeholder="Type a command or search..." />
				<CommandList>
					<CommandEmpty>No results.</CommandEmpty>
					<CommandGroup heading="Navigation">
						<CommandItem>
							<LayoutDashboard />
							Go to dashboard
							<CommandShortcut keys={["G", "D"]} />
						</CommandItem>
						<CommandItem>
							<Calendar />
							Go to schedule
							<CommandShortcut keys={["G", "S"]} />
						</CommandItem>
					</CommandGroup>
					<CommandSeparator />
					<CommandGroup heading="Settings">
						<CommandItem>
							<User />
							Profile
						</CommandItem>
						<CommandItem>
							<Settings />
							Preferences
						</CommandItem>
					</CommandGroup>
					<CommandSeparator />
					<CommandGroup heading="Dangerous">
						<CommandItem variant="danger">Reset workspace</CommandItem>
					</CommandGroup>
				</CommandList>
			</CommandPalette>
		</>
	);
}

export const Default: StoryObj = {
	render: () => (
		<div className="p-8">
			<Sample />
		</div>
	),
};

export const Matrix = Default;

// Opened at load: in touch mode (a phone, or the Touch toolbar) the bottom
// sheet at its 90% height with the field on top, the page peeking above; the
// centered dialog on desktop.
export const Open: StoryObj = {
	render: () => (
		<div className="p-8">
			<Sample initialOpen />
		</div>
	),
};

const meta: Meta = {
	// Each story shows its desktop and phone forms side by side.
	decorators: [devicePair],
	title: "Overlays/CommandPalette",
};

export default meta;
