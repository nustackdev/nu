// Inputs: text-like controls, and the Form, Fieldset, Field and
// InputGroup containers that hold them.

import type { NodeEntry } from "../../tree";
import { FieldNode } from "./field";
import { FieldsetNode } from "./fieldset";
import { FormNode } from "./form";
import { InlineEditNode } from "./inline-edit";
import { InputNode } from "./input";
import { InputGroupNode } from "./input-group";
import { NumberInputNode } from "./number-input";
import { TagInputNode } from "./tag-input";
import { TextAreaNode } from "./text-area";

export const inputsEntries: Record<string, NodeEntry> = {
	Input: InputNode,
	InlineEdit: InlineEditNode,
	TextArea: TextAreaNode,
	NumberInput: NumberInputNode,
	TagInput: TagInputNode,
	Form: FormNode,
	Fieldset: FieldsetNode,
	Field: FieldNode,
	InputGroup: InputGroupNode,
};
