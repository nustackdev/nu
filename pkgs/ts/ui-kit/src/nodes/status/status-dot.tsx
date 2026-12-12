// StatusDot -- a tone dot for a live state, the words left to its label.
//
// Server-owned. A write is a partial merge of `tone` / `label` / `pulse` into
// the node's props, which is the default store behaviour, so this type is a
// component and nothing else. An unknown tone reads as `neutral`. Composes
// the kit StatusDot primitive.
//
// In a Line (inline flow) the dot centers on the text's x-height.

import { lineDot } from "../../components/layout/line";
import { StatusDot } from "../../components/status/status-dot";
import { readStatusTone } from "../../components/status/tone";
import { type NodeEntry, type NodeProps, useBoolProp, useFlow, useStringProp } from "../../tree";

function StatusDotView({ path }: NodeProps) {
	const tone = readStatusTone(useStringProp(path, "tone", "neutral"));
	const label = useStringProp(path, "label");
	const pulse = useBoolProp(path, "pulse");
	const inline = useFlow() === "inline";
	return (
		<StatusDot
			tone={tone}
			pulse={pulse}
			label={label || undefined}
			className={inline ? lineDot : undefined}
		/>
	);
}

export const StatusDotNode: NodeEntry = { component: StatusDotView };
