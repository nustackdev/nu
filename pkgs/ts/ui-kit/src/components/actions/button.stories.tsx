import type { Meta, StoryObj } from "@storybook/react-vite";
import { ArrowRight, Github, Plus, Search, Sparkles } from "lucide-react";
import { Fragment } from "react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../choice/select";
import { Input } from "../inputs/input";
import { Button } from "./button";
import { IconButton } from "./icon-button";
import { Toggle } from "./toggle";

const VARIANTS = ["default", "secondary", "ghost", "soft", "outline", "destructive", "link"] as const;
const SIZES = ["xs", "sm", "md", "lg"] as const;

export const Default: StoryObj = {
	render: () => (
		<Button>Button</Button>
	),
};

export const Matrix: StoryObj = {
	render: () => (
		<div className="p-8 space-y-8">
				<div>
					<div className="mb-3 font-mono text-xs uppercase tracking-widest text-text-muted">
						variants x sizes
					</div>
					<div className="grid grid-cols-[6rem_1fr] gap-4">
						<div />
						<div className="grid grid-flow-col auto-cols-fr gap-3">
							{SIZES.map((s) => (
								<div key={s} className="font-mono text-xs text-text-muted">
									{s}
								</div>
							))}
						</div>
						{VARIANTS.map((v) => (
							<Fragment key={v}>
								<div className="font-mono text-xs text-text-muted self-center">
									{v}
								</div>
								<div className="grid grid-flow-col auto-cols-fr gap-3 items-center">
									{SIZES.map((s) => (
										<div key={s}>
											<Button variant={v} size={s}>
												{v}
											</Button>
										</div>
									))}
								</div>
							</Fragment>
						))}
					</div>
				</div>

				<div>
					<div className="mb-3 font-mono text-xs uppercase tracking-widest text-text-muted">
						states
					</div>
					<div className="flex flex-wrap gap-3">
						<Button>Default</Button>
						<Button disabled>Disabled</Button>
						<Button loading>Saving</Button>
						<Button variant="secondary" loading>
							<Sparkles />
							Loading hides the icon
						</Button>
						<Button variant="ghost" ring="inset">
							Inset ring
						</Button>
					</div>
				</div>

				<div>
					<div className="mb-3 font-mono text-xs uppercase tracking-widest text-text-muted">
						with icons
					</div>
					<div className="flex flex-wrap gap-3">
						<Button>
							<Sparkles />
							Leading
						</Button>
						<Button>
							Trailing
							<ArrowRight />
						</Button>
						<Button variant="outline">
							<Github />
							Both
							<ArrowRight />
						</Button>
					</div>
				</div>
			</div>
	),
};

// The one control scale, a row per step: 20 / 24 / 32 / 44. Every control on
// a row is the same height, so a toolbar or a form row mixing them lines up.
// lg is the touch size: 44 tall, 16px text, 20px glyph.
const LADDER = [
	{ size: "xs", px: 20 },
	{ size: "sm", px: 24 },
	{ size: "md", px: 32 },
	{ size: "lg", px: 44 },
] as const;

export const Ladder: StoryObj = {
	render: () => (
		<div className="flex flex-col gap-4 p-8">
			{LADDER.map(({ size, px }) => {
				const field = size === "xs" ? null : size;
				return (
					<div key={size} className="flex items-center gap-3">
						<div className="w-16 font-mono text-xs text-text-muted">
							{size} {px}
						</div>
						<IconButton size={size} variant="secondary" aria-label="Add">
							<Plus />
						</IconButton>
						<Button size={size}>
							<Search />
							Search
						</Button>
						{field && (
							<>
								<Toggle size={field} aria-label="Pin" defaultPressed>
									<Sparkles />
								</Toggle>
								<Input size={field} placeholder="A field" className="w-40" />
								<Select defaultValue="week">
									<SelectTrigger size={field} className="w-32" aria-label="Range">
										<SelectValue />
									</SelectTrigger>
									<SelectContent>
										<SelectItem value="day">Day</SelectItem>
										<SelectItem value="week">Week</SelectItem>
									</SelectContent>
								</Select>
							</>
						)}
					</div>
				);
			})}
		</div>
	),
};

const meta: Meta = {
	title: "Actions/Button",
};

export default meta;
