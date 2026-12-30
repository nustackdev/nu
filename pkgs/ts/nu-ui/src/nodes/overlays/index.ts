// Overlays: Dialog, Drawer and Popover, children as their body.

import type { NodeEntry } from "../../tree";
import { DialogNode } from "./dialog";
import { DrawerNode } from "./drawer";
import { PopoverNode } from "./popover";

export const overlaysEntries: Record<string, NodeEntry> = {
	Dialog: DialogNode,
	Drawer: DrawerNode,
	Popover: PopoverNode,
};
