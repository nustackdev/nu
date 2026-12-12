// SketchBoard -- a board a person draws on. Browser is source of truth.
//
// The value is the elements on `value` (paths, rects, ellipses, lines,
// arrows; see components/capture/sketch-board-model). The kit SketchBoard draws an
// element locally while the pointer moves and hands the new list over once it
// lands, and again on undo, redo and clear. Each is a local edit plus one
// `{event: "change", value}`. While a stroke is drawn each point sends
// `{event: "input", value}`, the elements with the one in flight last, built
// only when someone listens; `value` (and so a read) holds the committed
// elements. A server-initiated read is answered by the store from `value`.
//
// In a Row it fills its share of the free width up to `width`, so a narrow
// screen gets a smaller board rather than a scrollbar. Config rides as props: `tools`, `controls`, `defaults`, `width`, `height`,
// `readonly`, `label`. The write handler is here because a list value needs
// care the default does not give: nil clears to [], a list replaces the
// elements wholesale (normalized against the board's defaults, so a program
// can leave out stroke and width), and a map merges config, with `value`
// normalized the same way. That is how a program, an agent or a replay draws.

import type { Props } from "@nustackdev/ui-core";
import { SketchBoard } from "../../components/capture/sketch-board";
import {
	normalizeElements,
	type SketchControl,
	type SketchDefaults,
	type SketchTool,
	sketchConfig,
} from "../../components/capture/sketch-board-model";
import { Text } from "../../components/content/text";
import {
	isWatched,
	type NodeEntry,
	type NodeProps,
	useBoolProp,
	useEmit,
	useListProp,
	useNumberProp,
	useProp,
	useSetValue,
	useStringProp,
} from "../../tree";
import { EVENTS, resetHandler } from "../control";

function normalized(props: Props, raw: unknown) {
	return normalizeElements(raw, sketchConfig(props).defaults);
}

function SketchBoardView({ path }: NodeProps) {
	const value = useListProp<unknown>(path, "value");
	const width = useNumberProp(path, "width", 280);
	const height = useNumberProp(path, "height", 0);
	const tools = useProp<SketchTool[] | null>(path, "tools", null);
	const controls = useProp<SketchControl[] | null>(path, "controls", null);
	const defaults = useProp<Partial<SketchDefaults> | null>(path, "defaults", null);
	const label = useStringProp(path, "label");
	const readonly = useBoolProp(path, "readonly");
	const setValue = useSetValue(path);
	const emit = useEmit(path);

	return (
		<div className="flex w-full min-w-0 flex-col gap-1" style={{ maxWidth: width }}>
			{label && (
				<Text as="span" size="sm" tone="secondary" weight="medium">
					{label}
				</Text>
			)}
			<SketchBoard
				value={value}
				width={width}
				height={height > 0 ? height : undefined}
				tools={tools ?? undefined}
				controls={controls ?? undefined}
				defaults={defaults ?? undefined}
				readonly={readonly}
				label={label || undefined}
				style={{ width: "100%", maxWidth: width }}
				onValueChange={(next) => {
					setValue(next);
					emit(EVENTS.change, { value: next });
				}}
				onEdit={(read) => {
					if (isWatched(path, EVENTS.input)) emit(EVENTS.input, { value: read() });
				}}
			/>
		</div>
	);
}

export const SketchBoardNode: NodeEntry = {
	component: SketchBoardView,
	// The board shrinks to its share of a row, keeping its aspect, and never
	// grows past its configured width.
	fill: true,
	input: { empty: [] },
	handlers: {
		reset: resetHandler,
		write: (ctx, payload) =>
			ctx.update((props) => {
				if (payload == null) {
					props.value = [];
					return;
				}
				if (Array.isArray(payload)) {
					props.value = normalized(props, payload);
					return;
				}
				if (typeof payload === "object") {
					Object.assign(props, payload);
					if ("value" in payload) props.value = normalized(props, props.value);
				}
			}),
	},
};
