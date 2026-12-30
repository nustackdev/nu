// Choice: pick one or several from a set.

import type { NodeEntry } from "../../tree";
import { AutocompleteNode } from "./autocomplete";
import { CheckboxNode } from "./checkbox";
import { CheckboxGroupNode } from "./checkbox-group";
import { MultiSelectNode } from "./multi-select";
import { RadioGroupNode } from "./radio-group";
import { SegmentedControlNode } from "./segmented-control";
import { SelectNode } from "./select";
import { SwitchNode } from "./switch";

export const choiceEntries: Record<string, NodeEntry> = {
	Checkbox: CheckboxNode,
	CheckboxGroup: CheckboxGroupNode,
	Switch: SwitchNode,
	RadioGroup: RadioGroupNode,
	SegmentedControl: SegmentedControlNode,
	Select: SelectNode,
	MultiSelect: MultiSelectNode,
	Autocomplete: AutocompleteNode,
};
