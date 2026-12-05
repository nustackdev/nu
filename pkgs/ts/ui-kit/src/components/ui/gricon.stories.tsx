import type { Meta, StoryObj } from "@storybook/react-vite";
import { Gricon } from "./gricon";

const SEEDS = [
	"k3Xa9P",
	"b8Rt",
	"Zq",
	"7f2",
	"quiet",
	"3kLp",
	"QwE",
	"n0p",
	"v77",
	"R2d2",
	"x9",
	"Mm2",
];
const SIZES = [16, 20, 24] as const;

function Sheet() {
	return (
		<div className="space-y-4 bg-bg-canvas p-6 text-text-primary">
			{SIZES.map((size) => (
				<div key={size} className="flex items-center gap-3">
					<div className="w-10 font-mono text-xs text-text-muted">{size}</div>
					{SEEDS.map((seed) => (
						<Gricon key={seed} seed={seed} size={size} label={seed} />
					))}
				</div>
			))}
			<div className="space-y-1 pt-2 text-sm">
				{SEEDS.slice(0, 5).map((seed) => (
					<div key={seed} className="flex h-7 items-center gap-2">
						<Gricon seed={seed} />
						<span>Plane {seed}</span>
					</div>
				))}
			</div>
		</div>
	);
}

/** The grid in the toolbar's theme. */
export const Grid: StoryObj = {
	render: () => <Sheet />,
};

/** Light and dark side by side, whatever the toolbar says. */
export const BothThemes: StoryObj = {
	render: () => (
		<div className="flex flex-wrap">
			{/* The light ground by value: a light subtree cannot sit inside a dark page. */}
			<div className="[--bg-canvas:#f9fafc] [--text-primary:#1b1e24] [--text-muted:#6b7280]">
				<Sheet />
			</div>
			<div className="dark">
				<Sheet />
			</div>
		</div>
	),
};

const meta: Meta = {
	title: "UI/Gricon",
};

export default meta;
