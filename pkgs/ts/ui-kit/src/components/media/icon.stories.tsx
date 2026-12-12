import type { Meta, StoryObj } from "@storybook/react-vite";
import { Rocket } from "lucide-react";
import type { ReactNode } from "react";
import { Icon, type IconSource } from "./icon";

const SIZES = ["xs", "sm", "md", "lg", "xl", "2xl"] as const;

const KINDS: [string, IconSource][] = [
	["component", Rocket],
	["lucide:", "lucide:folder"],
	["bare name", "file-text"],
	["emoji:", "emoji:🌱"],
	["gricon:", "gricon:k3Xa9P"],
];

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

function Label({ children }: { children: ReactNode }) {
	return <div className="w-20 shrink-0 font-mono text-xs text-text-muted">{children}</div>;
}

function Sheet() {
	return (
		<div className="space-y-6 bg-bg-canvas p-6 text-text-primary">
			<div className="space-y-3">
				<div className="flex items-center gap-4">
					<Label>size</Label>
					{KINDS.map(([name]) => (
						<div key={name} className="w-16 font-mono text-xs text-text-muted">
							{name}
						</div>
					))}
				</div>
				{SIZES.map((size) => (
					<div key={size} className="flex items-center gap-4">
						<Label>{size}</Label>
						{KINDS.map(([name, icon]) => (
							<div key={name} className="flex w-16 items-center">
								<Icon icon={icon} size={size} />
							</div>
						))}
					</div>
				))}
			</div>

			<div className="flex items-center gap-4">
				<Label>framed</Label>
				{KINDS.map(([name, icon]) => (
					<Icon key={name} icon={icon} framed size="md" />
				))}
				<Icon icon="gricon:b8Rt" framed tone="accent" size="lg" />
				<Icon icon="emoji:🐱" framed tone="ok" size="lg" />
			</div>

			<div className="flex items-center gap-4">
				<Label>tone</Label>
				{(["accent", "ok", "danger"] as const).map((tone) =>
					KINDS.map(([name, icon]) => <Icon key={tone + name} icon={icon} tone={tone} />),
				)}
			</div>

			<div className="flex items-baseline gap-4">
				<Label>inline</Label>
				<p className="max-w-md text-lg">
					A <Icon icon={Rocket} inline /> launch, a <Icon icon="emoji:🌱" inline /> seedling and a{" "}
					<Icon icon="gricon:k3Xa9P" inline /> plane, each at the text's own size on its baseline.
				</p>
			</div>

			<div className="space-y-3">
				<Label>gricons</Label>
				{(["md", "lg", "xl"] as const).map((size) => (
					<div key={size} className="flex items-center gap-3">
						<Label>{size}</Label>
						{SEEDS.map((seed) => (
							<Icon key={seed} icon={`gricon:${seed}`} size={size} label={seed} />
						))}
					</div>
				))}
				<div className="space-y-1 pt-2 text-sm">
					{SEEDS.slice(0, 5).map((seed) => (
						<div key={seed} className="flex h-7 items-center gap-2">
							<Icon icon={`gricon:${seed}`} />
							<span>Plane {seed}</span>
						</div>
					))}
				</div>
			</div>
		</div>
	);
}

/** Every scheme at every size, in the toolbar's theme. */
export const Schemes: StoryObj = {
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
	title: "Media/Icon",
};

export default meta;
