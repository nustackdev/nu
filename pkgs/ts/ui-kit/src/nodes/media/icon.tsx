// Icon -- one icon by name.
//
// Server-owned, plain props merged by the default store `write`: `name` (any
// value the kit Icon reads: "lucide:<name>", "emoji:<char>", "gricon:<seed>"
// or a bare lucide name in kebab case), `size` (xs, sm, md, lg, xl, 2xl, 3xl), `tone` (inherit, the text tiers, accent and the status hues),
// `framed` (set in a soft tinted square) and `label` (the accessible name;
// unset, the icon is decorative). Composes the kit Icon primitive. An
// unknown name draws nothing and warns once, as a button's icon does.
//
// In a Line (inline flow) it is a run of the sentence: text sized, on the
// baseline, in the text's color unless a tone says otherwise, so a check
// mark between two words reads as part of the line. Anywhere else it keeps
// its own size.

import { ICON_SIZES, ICON_TONES, Icon, wireIcon } from "../../components/media/icon";
import {
	type NodeEntry,
	type NodeProps,
	useBoolProp,
	useEnumProp,
	useFlow,
	useStringProp,
} from "../../tree";

function IconView({ path }: NodeProps) {
	const name = useStringProp(path, "name");
	const size = useEnumProp(path, "size", ICON_SIZES, "md");
	const tone = useEnumProp(path, "tone", ICON_TONES, "inherit");
	const framed = useBoolProp(path, "framed");
	const label = useStringProp(path, "label");
	const inline = useFlow() === "inline";
	const icon = wireIcon(name);
	if (!icon) return null;
	return (
		<Icon
			icon={icon}
			size={size}
			tone={tone}
			inline={inline && !framed}
			framed={framed}
			label={label || undefined}
		/>
	);
}

export const IconNode: NodeEntry = { component: IconView };
