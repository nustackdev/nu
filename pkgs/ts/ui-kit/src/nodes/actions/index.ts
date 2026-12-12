// Actions: Button and Toggle.

import type { NodeEntry } from "../../tree";
import { ButtonNode } from "./button";
import { ToggleNode } from "./toggle";

export const actionsEntries: Record<string, NodeEntry> = {
	Button: ButtonNode,
	Toggle: ToggleNode,
};
