// The sketch board's value off the wire: a list of elements and the board's
// config, checked before they reach SketchBoard. Every coordinate is 0..1 of
// the board, a `width` a fraction of its shorter side.

import type {
	SketchControl,
	SketchDefaults,
	SketchElement,
	SketchPoint,
	SketchTool,
} from "@softstone/ui";

const SKETCH_TOOLS: readonly SketchTool[] = ["pen", "rect", "ellipse", "line", "arrow"];
const SKETCH_CONTROLS: readonly SketchControl[] = [
	"tools",
	"stroke",
	"fill",
	"size",
	"undo",
	"redo",
	"clear",
];

const SKETCH_DEFAULTS: SketchDefaults = { tool: "pen", stroke: "ink", fill: "none", size: 0.012 };

const clamp01 = (n: number) => (n < 0 ? 0 : n > 1 ? 1 : n);
const num = (v: unknown): number | null => {
	const n = typeof v === "number" ? v : typeof v === "string" && v.trim() !== "" ? Number(v) : NaN;
	return Number.isFinite(n) ? n : null;
};
const colorOr = (v: unknown, fallback: string) =>
	typeof v === "string" && v.trim() !== "" ? v.trim() : fallback;
const widthOr = (v: unknown, fallback: number) => {
	const n = num(v);
	return n !== null && n > 0 ? Math.min(n, 1) : fallback;
};

function point(raw: unknown, withPressure: boolean): SketchPoint | null {
	if (!Array.isArray(raw) || raw.length < 2) return null;
	const x = num(raw[0]);
	const y = num(raw[1]);
	if (x === null || y === null) return null;
	const p = withPressure && raw.length > 2 ? num(raw[2]) : null;
	return p === null ? [clamp01(x), clamp01(y)] : [clamp01(x), clamp01(y), clamp01(p)];
}

function points(raw: unknown, withPressure: boolean): SketchPoint[] {
	if (!Array.isArray(raw)) return [];
	const out: SketchPoint[] = [];
	for (const p of raw) {
		const pt = point(p, withPressure);
		if (pt) out.push(pt);
	}
	return out;
}

/** One element off the wire, or null when there is nothing drawable in it. */
function normalizeElement(
	raw: unknown,
	defaults: Pick<SketchDefaults, "stroke" | "fill" | "size"> = SKETCH_DEFAULTS,
): SketchElement | null {
	// A bare list of points is a pen stroke: the first sketch pad's value.
	if (Array.isArray(raw)) raw = { type: "path", points: raw };
	if (!raw || typeof raw !== "object") return null;
	const el = raw as Record<string, unknown>;
	const stroke = colorOr(el.stroke, defaults.stroke);
	const width = widthOr(el.width, defaults.size);
	switch (el.type) {
		case "path": {
			const pts = points(el.points, true);
			return pts.length ? { type: "path", points: pts, stroke, width } : null;
		}
		case "rect":
		case "ellipse": {
			let x = num(el.x);
			let y = num(el.y);
			let w = num(el.w);
			let h = num(el.h);
			if (x === null || y === null || w === null || h === null) return null;
			if (w < 0) [x, w] = [x + w, -w];
			if (h < 0) [y, h] = [y + h, -h];
			x = clamp01(x);
			y = clamp01(y);
			w = Math.min(w, 1 - x);
			h = Math.min(h, 1 - y);
			if (w <= 0 && h <= 0) return null;
			return { type: el.type, x, y, w, h, stroke, fill: colorOr(el.fill, defaults.fill), width };
		}
		case "line":
		case "arrow": {
			const pts = points(el.points, false);
			if (pts.length < 2) return null;
			const a: [number, number] = [pts[0][0], pts[0][1]];
			const b: [number, number] = [pts[pts.length - 1][0], pts[pts.length - 1][1]];
			return { type: el.type, points: [a, b], stroke, width };
		}
		default:
			return null;
	}
}

/** Wire value -> elements. Anything off-shape is dropped, never thrown on. */
export function normalizeElements(
	raw: unknown,
	defaults: Pick<SketchDefaults, "stroke" | "fill" | "size"> = SKETCH_DEFAULTS,
): SketchElement[] {
	if (!Array.isArray(raw)) return [];
	const out: SketchElement[] = [];
	for (const item of raw) {
		const el = normalizeElement(item, defaults);
		if (el) out.push(el);
	}
	return out;
}

/** Board config off the wire: known tools and controls only, defaults filled in. */
export function sketchConfig(raw: { tools?: unknown; controls?: unknown; defaults?: unknown }): {
	tools: SketchTool[];
	controls: SketchControl[];
	defaults: SketchDefaults;
} {
	const pick = <T extends string>(v: unknown, all: readonly T[]): T[] =>
		Array.isArray(v) ? all.filter((t) => v.includes(t)) : [...all];
	const tools = pick(raw.tools, SKETCH_TOOLS);
	const usable = tools.length ? tools : (["pen"] as SketchTool[]);
	const controls = pick(raw.controls, SKETCH_CONTROLS);
	const d = (raw.defaults && typeof raw.defaults === "object" ? raw.defaults : {}) as Record<
		string,
		unknown
	>;
	const tool = usable.includes(d.tool as SketchTool) ? (d.tool as SketchTool) : usable[0];
	return {
		tools: usable,
		controls,
		defaults: {
			tool,
			stroke: colorOr(d.stroke, SKETCH_DEFAULTS.stroke),
			fill: colorOr(d.fill, SKETCH_DEFAULTS.fill),
			size: widthOr(d.size, SKETCH_DEFAULTS.size),
		},
	};
}
