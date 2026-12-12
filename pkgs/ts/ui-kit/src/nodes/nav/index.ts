// Nav: links, tabs and the nodes bound to the tab's place. History is the
// server's handle on History, Title the document title, and NavLink reads
// the location to know when it is active.

import type { NodeEntry } from "../../tree";
import { BreadcrumbNode } from "./breadcrumb";
import { HistoryNode } from "./history";
import { LinkNode } from "./link";
import { NavLinkNode } from "./nav-link";
import { NavListNode } from "./nav-list";
import { PageLinkNode } from "./page-link";
import { TabsNode } from "./tabs";
import { TitleNode } from "./title";

export const navEntries: Record<string, NodeEntry> = {
	Link: LinkNode,
	NavLink: NavLinkNode,
	NavList: NavListNode,
	PageLink: PageLinkNode,
	Breadcrumb: BreadcrumbNode,
	Tabs: TabsNode,
	Title: TitleNode,
	History: HistoryNode,
};
