// Content: text, rich text and code, inline marks, List and Quote.

import type { NodeEntry } from "../../tree";
import { CodeNode } from "./code";
import { HeadingNode } from "./heading";
import { HtmlNode } from "./html";
import { JsonViewNode } from "./json-view";
import { KbdNode } from "./kbd";
import { ListNode } from "./list";
import { MarkdownNode } from "./markdown";
import { QuoteNode } from "./quote";
import { RelativeTimeNode } from "./relative-time";
import { ShortcutNode } from "./shortcut";
import { TextNode } from "./text";

export const contentEntries: Record<string, NodeEntry> = {
	Heading: HeadingNode,
	Text: TextNode,
	Html: HtmlNode,
	Markdown: MarkdownNode,
	Code: CodeNode,
	Kbd: KbdNode,
	Shortcut: ShortcutNode,
	RelativeTime: RelativeTimeNode,
	JsonView: JsonViewNode,
	List: ListNode,
	Quote: QuoteNode,
};
