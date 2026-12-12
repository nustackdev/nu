// Data: tables, trees, time views and charts. `Chart` is an ECharts
// option; the typed charts (line, bar, pie, ...) are Python builders over it.

import type { NodeEntry } from "../../tree";
import { CalendarHeatmapNode } from "./calendar-heatmap";
import { ChartNode } from "./chart";
import { DataTableNode } from "./data-table";
import { LensNode } from "./lens";
import { TableNode, TableRowNode } from "./table";
import { TimelineNode } from "./timeline";
import { TreeNode } from "./tree";
import { WaterfallNode } from "./waterfall";

export const dataEntries: Record<string, NodeEntry> = {
	Table: TableNode,
	TableRow: TableRowNode,
	DataTable: DataTableNode,
	Lens: LensNode,
	Tree: TreeNode,
	Timeline: TimelineNode,
	Waterfall: WaterfallNode,
	CalendarHeatmap: CalendarHeatmapNode,
	Chart: ChartNode,
};
