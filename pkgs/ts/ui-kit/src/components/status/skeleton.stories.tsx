import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { Button } from "../actions/button";
import { Skeleton } from "./skeleton";

export const Default: StoryObj = {
	render: () => (
		<div className="p-8 max-w-md">
			<Skeleton className="h-6 w-40" />
		</div>
	),
};

export const Matrix: StoryObj = {
	render: () => (
		<div className="p-8 max-w-md space-y-6">
			<div>
				<div className="mb-2 font-mono text-xs uppercase tracking-widest text-text-muted">
					shapes
				</div>
				<div className="flex items-center gap-3">
					<Skeleton className="h-8 w-8" shape="circle" />
					<div className="flex-1 space-y-1.5">
						<Skeleton shape="text" className="w-3/4" />
						<Skeleton shape="text" className="w-1/2" />
					</div>
				</div>
			</div>

			<div>
				<div className="mb-2 font-mono text-xs uppercase tracking-widest text-text-muted">
					card placeholder
				</div>
				<div className="rounded-md border border-border-subtle bg-bg-surface p-4 space-y-2">
					<Skeleton className="h-4 w-3/4" />
					<Skeleton className="h-3 w-1/2" />
					<Skeleton className="h-24 w-full" />
				</div>
			</div>
		</div>
	),
};

// A load of a chosen length. The delayed skeleton keeps its room unseen
// for the kit's wait (300ms), so the quick load never flashes it.
function DelayDemo() {
	const [loading, setLoading] = useState<number | null>(null);
	const load = (ms: number) => {
		setLoading(ms);
		setTimeout(() => setLoading(null), ms);
	};
	return (
		<div className="max-w-md space-y-4 p-8">
			<div className="flex gap-2">
				<Button variant="secondary" onClick={() => load(150)}>
					Quick load
				</Button>
				<Button variant="secondary" onClick={() => load(1500)}>
					Slow load
				</Button>
			</div>
			<div className="rounded-md border border-border-subtle bg-bg-surface p-4 space-y-2">
				{loading !== null ? (
					<>
						<Skeleton delay className="h-4 w-3/4" />
						<Skeleton delay className="h-3 w-1/2" />
					</>
				) : (
					<>
						<p className="text-sm text-text-primary">deploy-api</p>
						<p className="text-xs text-text-secondary">Running</p>
					</>
				)}
			</div>
		</div>
	);
}

export const Delay: StoryObj = {
	render: () => <DelayDemo />,
};

const meta: Meta = {
	title: "Status/Skeleton",
};

export default meta;
