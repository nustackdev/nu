// Status: marks, notices and measures.

import type { NodeEntry } from "../../tree";
import { AlertNode } from "./alert";
import { BadgeNode } from "./badge";
import { EmptyStateNode } from "./empty-state";
import { GaugeNode } from "./gauge";
import { ProgressNode } from "./progress";
import { SkeletonNode } from "./skeleton";
import { SpinnerNode } from "./spinner";
import { StatNode } from "./stat";
import { StatusDotNode } from "./status-dot";
import { StatusPillNode } from "./status-pill";
import { StatusSquaresNode } from "./status-squares";

export const statusEntries: Record<string, NodeEntry> = {
	Badge: BadgeNode,
	StatusDot: StatusDotNode,
	StatusPill: StatusPillNode,
	StatusSquares: StatusSquaresNode,
	Alert: AlertNode,
	EmptyState: EmptyStateNode,
	Skeleton: SkeletonNode,
	Spinner: SpinnerNode,
	Progress: ProgressNode,
	Gauge: GaugeNode,
	Stat: StatNode,
};
