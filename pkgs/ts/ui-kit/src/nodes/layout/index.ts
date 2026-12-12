// Layout: stacks, frames, surfaces and the disclosure containers.

import type { NodeEntry } from "../../tree";
import { AccordionNode } from "./accordion";
import { CardNode } from "./card";
import { CollapsibleNode } from "./collapsible";
import { ColumnNode } from "./column";
import { ContainerNode } from "./container";
import { GridNode } from "./grid";
import { LineNode } from "./line";
import { RowNode } from "./row";
import { SectionNode } from "./section";
import { SeparatorNode } from "./separator";
import { SpacerNode } from "./spacer";

export const layoutEntries: Record<string, NodeEntry> = {
	Column: ColumnNode,
	Row: RowNode,
	Container: ContainerNode,
	Section: SectionNode,
	Card: CardNode,
	Grid: GridNode,
	Line: LineNode,
	Accordion: AccordionNode,
	Collapsible: CollapsibleNode,
	Separator: SeparatorNode,
	Spacer: SpacerNode,
};
