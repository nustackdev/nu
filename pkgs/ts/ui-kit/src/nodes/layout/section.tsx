// Section -- a titled part of a page: a heading, a line under it,
// actions on the right, and a body of children. On the wire it is
// `Section` (Python's PageSectionRef).
//
// Composes the kit Section primitive (a semantic <section>). Chrome is plain
// props, merged by the default store `write`: `title`, `description` and
// `size` ("md" or "lg", the preset for the section's look: the space between
// header and body). A hairline between one section and the next is the
// stack that holds them (`divided`), not the section's.
//
// The child at segment "actions" is the header's action area: drawn on the
// right of the title, in a row flow, so a Button or a Row of them sits there
// at its own size. Python names it `section.actions`. The child at segment
// "header" draws in place of the title and description, for a heading that
// is more than a string; the section only places it, in a box that takes the
// width beside the actions and lets its child shrink (`min-w-0`). Python
// names it `section.header`. Every other child is the body, a stack
// (`../layout-model.tsx`: `gap` 4, `padding`, `justify`, `align`, `divided`, the per
// child maps). The size props sit on the section. No header is drawn with no
// title, description, header or actions.

import { Section as SectionPrimitive } from "../../components/layout/section";
import {
	ACTIONS_SLOT,
	type NodeEntry,
	type NodeProps,
	SlotView,
	useChildCount,
	useEnumProp,
	useHasChild,
	useStringProp,
} from "../../tree";
import { childHandlers, type LayoutDefaults, Stack, useLayout } from "../layout-model";

const SIZES = ["md", "lg"] as const;
const HEADER = "header";
const SLOTS: ReadonlySet<string> = new Set([HEADER, ACTIONS_SLOT]);
const DEFAULTS: LayoutDefaults = { gap: 4, justify: "start", align: "stretch" };

function SectionView({ path }: NodeProps) {
	const title = useStringProp(path, "title");
	const description = useStringProp(path, "description");
	const size = useEnumProp(path, "size", SIZES, "md");
	const layout = useLayout(path, DEFAULTS);
	const hasHeader = useHasChild(path, HEADER);
	const hasActions = useHasChild(path, ACTIONS_SLOT);
	const hasBody = useChildCount(path) > Number(hasHeader) + Number(hasActions);

	return (
		<SectionPrimitive
			size={size}
			header={hasHeader ? <SlotView path={path} segment={HEADER} /> : undefined}
			title={title || undefined}
			description={description || undefined}
			actions={hasActions ? <SlotView path={path} segment={ACTIONS_SLOT} flow="row" /> : undefined}
			style={layout.size}
		>
			{hasBody ? (
				<Stack
					path={path}
					layout={{ ...layout, size: undefined }}
					slot="section-body"
					skip={SLOTS}
				/>
			) : null}
		</SectionPrimitive>
	);
}

export const SectionNode: NodeEntry = {
	component: SectionView,
	fill: true,
	handlers: childHandlers,
};
