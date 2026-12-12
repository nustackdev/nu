// The prose editor.
//
// A ProseMirror view over the schema in ./schema.ts, with markdown as the
// only value it ever exposes. One editor == one markdown string.
//
// ## Always live
//
// There is no edit mode. A textarea that swaps to rendered markdown on blur
// means a heading is heading-sized when you read it and 16px when you type in
// it, and clicking puts the caret at the start of whichever line string-matched.
// Both are gone by construction: the same styles apply whether the caret is in
// the document or not, and a contenteditable puts the caret where you clicked.
//
// ## Saving
//
// An always-live editor almost never blurs, so blur alone is not a save story:
// reload the page mid-paragraph and the paragraph is gone. A quiet moment is a
// save point instead. Safe to fire while the caret is here, because a commit
// that round-trips to the same markdown is dropped and an inbound value is
// ignored while the document is dirty.
//
// A code fence is an editor of its own inside this one (./fence.tsx), and
// focus in it is not focus on ProseMirror's element, so ProseMirror never
// hears a blur that starts there. So the host also watches focus leave it
// altogether, from wherever inside it focus was.
//
// A save goes out and may come back as the next inbound value, more than
// once and out of order with other saves. Telling such an echo from a real
// write is the owner's business, not this editor's: the owner sees the value
// go out and the frames come in (see ../../nodes/content/markdown.tsx). This
// editor adopts whatever inbound value it is handed while clean.
//
// ## Submit
//
// The send key is the deliberate send (`onSubmit`): it saves now, quiet
// moment or not, so the owner hears the latest text before the send, then
// submits. Shift+Enter by default, Enter breaking the line as ever; with
// `submitOn="enter"` the two swap, shift+Enter doing whatever Enter would.
// It sends from a paragraph, a list or a table alike; inside a code fence
// both keys stay the fence's own. Cmd+Enter is never a send: it leaves a
// table or a fence, and is otherwise the host's (`break`) to bind. Whatever the owner does with `value`
// in the send (puts the declared text back, say) lands in the document.
//
// ## Read-only
//
// The same view with editing off, which is how a document is displayed: one
// engine, so reading and typing can never disagree on what the markdown
// means. Read-only shows no hint, never commits, and an inbound value always
// lands, since nobody can be mid-edit.
//
// ## Touch
//
// In touch mode (../touch.ts) the editor types the same; what changes is what
// hover and the keyboard reached. The host's tail hint is a key to press
// ("Cmd+Enter for a new cell"), so it is not drawn; the blank document's
// placeholder still is, it says what goes here. A table's handles follow the
// caret (./table.tsx). Nothing changes size.
//
// ## What is deliberately not here
//
// Nothing about neighbours. No split, no merge-up, no arrow-out, no slash
// menu. Those only mean something to a host that owns a sequence of blocks,
// and this editor owns exactly one value. What it does have is a handle
// for such a host (./handle.ts): the keys it has no use for are reported
// as intents from a plugin placed last, after lists, tables, fences and the
// gap cursor have had their say, and a `MarkdownHandle` handed out through
// `onHandle` takes the commands back, for as long as the editor is
// editable: a read-only editor hands its handle to no host, since it would
// take none of them. With no host the handle is inert.
// (Inside the document the caret does arrow in and out of code fences, and
// Tab and Enter move through table cells; that is the fences' and the
// tables' own business, see ./fence.tsx and ./table.tsx.)

import { baseKeymap, chainCommands, toggleMark } from "prosemirror-commands";
import { gapCursor } from "prosemirror-gapcursor";
import { history, redo, undo } from "prosemirror-history";
import { keymap } from "prosemirror-keymap";
import { DOMSerializer, type Node as PMNode } from "prosemirror-model";
import { liftListItem, sinkListItem, splitListItem } from "prosemirror-schema-list";
import { type Command, EditorState, type Transaction } from "prosemirror-state";
import { EditorView, type NodeView } from "prosemirror-view";
import { useCallback, useEffect, useLayoutEffect, useReducer, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Checkbox } from "../../components/choice/checkbox";
import type { SubmitOn } from "../keyboard";
import { SAVE_DELAY } from "../save";
import { useTouch } from "../touch";
import { cn } from "../utils";
import { codeFences } from "./fence";
import { createHandle, type MarkdownHandle } from "./handle";
import { createMarkdown, type Markdown } from "./markdown";
import {
	fenceFromLine,
	paragraphFromEmpty,
	placeholder,
	proseInputRules,
	tableFromRow,
	tailHint,
} from "./rules";
import { type ProseSchema, proseSchema } from "./schema";
import { cellBelow, exitTable, leaveTable, nextCell, previousCell, proseTables } from "./table";

/** Marks a transaction as the inbound value landing, not an edit. */
const INBOUND = "nu-inbound";

/**
 * A checklist item: the schema's own `toDOM` for the layout, with the kit's
 * `Checkbox` mounted where the static one goes. The box is not document
 * content, so a click on it is an attribute flip, never a caret move, and it
 * saves like any other edit.
 */
function taskItemView(node: PMNode, view: EditorView, getPos: () => number | undefined): NodeView {
	const spec = node.type.spec.toDOM?.(node);
	if (!spec) throw new Error("task_item has no toDOM");
	const { dom, contentDOM } = DOMSerializer.renderSpec(document, spec);
	const li = dom as HTMLElement;
	const box = li.querySelector("[data-task-box]") as HTMLElement;
	box.replaceChildren();
	const root = createRoot(box);
	let current = node;

	const toggle = () => {
		const pos = getPos();
		if (pos === undefined || !view.editable) return;
		view.dispatch(
			view.state.tr.setNodeMarkup(pos, undefined, {
				...current.attrs,
				checked: !current.attrs.checked,
			}),
		);
	};

	const render = () => {
		li.setAttribute("data-checked", String(current.attrs.checked));
		root.render(
			<Checkbox
				size="sm"
				checked={current.attrs.checked as boolean}
				onCheckedChange={toggle}
				tabIndex={-1}
				aria-label={current.attrs.checked ? "Mark not done" : "Mark done"}
				// Keep the caret where it is: the box is not a place to type.
				onMouseDown={(e) => e.preventDefault()}
			/>,
		);
	};
	render();

	return {
		dom: li,
		contentDOM: contentDOM ?? undefined,
		update(next) {
			if (next.type !== current.type) return false;
			current = next;
			render();
			return true;
		},
		stopEvent: (e) => box.contains(e.target as Node),
		ignoreMutation: (m) =>
			m.type !== "selection" && !(contentDOM?.contains(m.target as Node) ?? false),
		// Unmounting inside a React commit warns; the view can be torn down in one.
		destroy: () => queueMicrotask(() => root.unmount()),
	};
}

export type ProseEditorProps = {
	/** The markdown source. Owned by whoever renders this. */
	value: string;
	placeholder?: string;
	readOnly?: boolean;
	/** Persist. Only fires when the document actually changed. */
	onCommit: (source: string) => void;
	/**
	 * Every edit, before any save. `read` gives the document as markdown; call
	 * it only when the text is wanted, it serializes the whole document.
	 */
	onEdit?: (read: () => string) => void;
	/** The deliberate send, after its commit. Editable only. */
	onSubmit?: () => void;
	/** Which key sends: shift+Enter (the default, Enter breaks the line) or Enter. */
	submitOn?: SubmitOn;
	/** Swap the document dialect. Defaults to the kit's own. */
	schema?: ProseSchema;
	className?: string;
	/**
	 * Handed the live view on mount and null on teardown. The escape hatch for
	 * a host that needs to run a ProseMirror command against this document.
	 */
	onView?: (view: EditorView | null) => void;
	/**
	 * Handed the editor's handle while the editor takes commands, that is
	 * while it is editable: the handle when the view is built editable or
	 * turns editable, null when it turns read-only or is torn down. The
	 * handle (./handle.ts) is for a host that owns a sequence of editors.
	 */
	onHandle?: (handle: MarkdownHandle | null) => void;
	/**
	 * How the owner of the value tells when the last committed text is in
	 * its store: `fn` at once if it already is, else when it lands; returns
	 * the unsubscribe. Without it a commit is the store (`saved` fires on
	 * commit). `lost`, when the value goes away before it lands.
	 */
	stored?: (fn: () => void, lost?: () => void) => () => void;
};

export function ProseEditor({
	value,
	placeholder: hint = "",
	readOnly = false,
	onCommit,
	onEdit,
	onSubmit,
	submitOn = "shift+enter",
	schema = proseSchema,
	className,
	onView,
	onHandle,
	stored,
}: ProseEditorProps) {
	const touch = useTouch();
	const hostRef = useRef<HTMLDivElement | null>(null);
	const viewRef = useRef<EditorView | null>(null);
	/** The document changed since the last commit. Gates every write. */
	const dirtyRef = useRef(false);
	/** Pending autosave. */
	const saveTimer = useRef<number | null>(null);
	/** Props change identity every render; the view binds once. */
	const cb = useRef({
		value,
		onCommit,
		onEdit,
		onSubmit,
		submitOn,
		readOnly,
		hint,
		onView,
		onHandle,
		stored,
	});
	cb.current = {
		value,
		onCommit,
		onEdit,
		onSubmit,
		submitOn,
		readOnly,
		hint,
		onView,
		onHandle,
		stored,
	};
	/** The handle, while the view is up; announced through `onHandle` only while editable. */
	const handleRef = useRef<MarkdownHandle | null>(null);
	const announcedRef = useRef(false);
	/** Hosts waiting for the next commit (see `saved`), each with what to call if it never comes. */
	const committedRef = useRef(new Map<() => void, (() => void) | undefined>());
	/** Open holds on saving (`MarkdownHandle.cut`): while any is, nothing commits. */
	const holdsRef = useRef(new Set<object>());

	/** The parser / serializer pair for the live schema. */
	const mdRef = useRef<{ schema: ProseSchema; md: Markdown } | null>(null);
	if (mdRef.current?.schema !== schema) {
		mdRef.current = { schema, md: createMarkdown(schema) };
	}
	const md = (): Markdown => (mdRef.current as { schema: ProseSchema; md: Markdown }).md;

	const commit = useCallback((): void => {
		if (saveTimer.current !== null) {
			window.clearTimeout(saveTimer.current);
			saveTimer.current = null;
		}
		// Held: the edits stay unsaved, and go out when the last hold lets go.
		if (holdsRef.current.size > 0) return;
		if (!dirtyRef.current) return;
		dirtyRef.current = false;
		if (cb.current.readOnly) return;
		const view = viewRef.current;
		if (!view) return;
		const next = md().serializeMarkdown(view.state.doc);
		if (next !== cb.current.value) cb.current.onCommit(next);
		// After the owner heard it, so what it holds unread is this save.
		const waiting = [...committedRef.current.keys()];
		committedRef.current.clear();
		for (const fn of waiting) fn();
	}, []);

	/**
	 * `MarkdownHandle.saved`: `fn` once the current text is in the store. With
	 * unsaved edits that is after the next commit; then it is the owner's
	 * call (`stored`), or at once when there is no owner. `lost` if the editor
	 * is torn down before the commit, or the owner's value before it lands.
	 */
	const saved = useCallback((fn: () => void, lost?: () => void): (() => void) => {
		let stop: (() => void) | null = null;
		const ask = () => {
			stop = cb.current.stored ? cb.current.stored(fn, lost) : null;
			if (!cb.current.stored) fn();
		};
		if (!dirtyRef.current) {
			ask();
			return () => stop?.();
		}
		committedRef.current.set(ask, lost);
		return () => {
			committedRef.current.delete(ask);
			stop?.();
		};
	}, []);

	/** `HandleSeams.hold`: no commits until the release, then what is unsaved goes out. */
	const hold = useCallback((): (() => void) => {
		const token = {};
		holdsRef.current.add(token);
		return () => {
			if (!holdsRef.current.delete(token)) return;
			if (holdsRef.current.size === 0 && dirtyRef.current) commit();
		};
	}, [commit]);

	/** Announce the handle to the host, or take it back, as editable says. */
	const announce = useCallback(() => {
		const handle = handleRef.current;
		const editable = handle !== null && !cb.current.readOnly;
		if (editable === announcedRef.current) return;
		announcedRef.current = editable;
		cb.current.onHandle?.(editable ? handle : null);
	}, []);

	// A send can put the value back (`clear_on_submit`) in the same tick that
	// its commit moved it, and the two land as one render where `value` never
	// changed, so the inbound effect below would not run and the typed text
	// would stay. The bump makes it look again once that render is in.
	const [submits, bump] = useReducer((n: number) => n + 1, 0);

	const submit = useCallback((): boolean => {
		const send = cb.current.onSubmit;
		if (!send || cb.current.readOnly) return false;
		commit();
		send();
		bump();
		return true;
	}, [commit]);

	const queueSave = useCallback(() => {
		if (saveTimer.current !== null) window.clearTimeout(saveTimer.current);
		saveTimer.current = window.setTimeout(() => {
			saveTimer.current = null;
			commit();
		}, SAVE_DELAY);
	}, [commit]);

	useLayoutEffect(() => {
		const host = hostRef.current;
		if (!host) return;

		const { nodeType, markType } = schema;

		const link: Command = (state, dispatch) => {
			const { from, to } = state.selection;
			if (from === to) return false;
			const href = window.prompt("Link to", "https://");
			if (!href) return true;
			dispatch?.(state.tr.addMark(from, to, markType.link.create({ href })));
			return true;
		};

		const enter = chainCommands(
			// `| a | b |` then Enter: that row becomes a table's header.
			tableFromRow(schema),
			// ```python then Enter: the line opens a fence.
			fenceFromLine(schema),
			cellBelow,
			splitListItem(nodeType.listItem),
			// A new checklist item starts undone, whatever the one above says.
			splitListItem(nodeType.taskItem, { checked: false }),
			baseKeymap.Enter,
		);

		// The send key, ahead of every other binding of Enter: in "enter" mode
		// Enter sends and shift+Enter does what Enter would (a new list item,
		// the cell below, a new paragraph). With no send to make (read-only,
		// nobody listening) the key falls through to its usual job.
		const send = keymap({
			Enter: () => cb.current.submitOn === "enter" && submit(),
			"Shift-Enter": (state, dispatch, view) =>
				cb.current.submitOn === "enter" ? enter(state, dispatch, view) : submit(),
		});

		const editing = keymap({
			Enter: enter,
			// An empty heading goes back to a paragraph before anything joins.
			Backspace: paragraphFromEmpty(schema),
			Tab: chainCommands(
				nextCell,
				sinkListItem(nodeType.listItem),
				sinkListItem(nodeType.taskItem),
			),
			"Shift-Tab": chainCommands(
				previousCell,
				liftListItem(nodeType.listItem),
				liftListItem(nodeType.taskItem),
			),
			"Mod-Enter": exitTable,
			ArrowDown: leaveTable(1),
			ArrowUp: leaveTable(-1),
			"Mod-b": toggleMark(markType.strong),
			"Mod-i": toggleMark(markType.em),
			"Mod-e": toggleMark(markType.code),
			"Mod-k": link,
			"Mod-z": undo,
			"Mod-y": redo,
			"Shift-Mod-z": redo,
		});

		// The fences report a leave from the document's edge to the same host
		// the intents plugin does; the document lands a caret in a fence through
		// the fences' own layout.
		const fences = codeFences(schema, (intent) => contract.report(intent));
		const tables = proseTables(schema, touch);
		const contract = createHandle({
			schema,
			md: md(),
			commit,
			saved,
			hold,
			enter,
			fenceAtX: fences.atX,
		});

		const state = EditorState.create({
			doc: md().parseMarkdown(cb.current.value).doc,
			plugins: [
				proseInputRules(schema),
				...fences.plugins,
				send,
				editing,
				keymap(baseKeymap),
				history(),
				// The document's own hint on a blank document, or the host's while it
				// has set one; and the host's hint on an empty last line.
				placeholder(
					() => (cb.current.readOnly ? "" : (contract.hints.blank() ?? cb.current.hint)),
					schema,
				),
				tailHint(() => (cb.current.readOnly || touch ? "" : (contract.hints.tail() ?? "")), schema),
				// The caret in the gap before or after a block it cannot enter, like a
				// table that ends the document. Ahead of the tables, which would
				// otherwise take the arrow.
				gapCursor(),
				// It handles arrows and clicks in tables broadly, after everyone else.
				...tables.plugins,
				// What nobody above wanted is the host's to hear.
				contract.plugin,
			],
		});

		const view = new EditorView(host, {
			state,
			editable: () => !cb.current.readOnly,
			attributes: () => ({
				class: "nu-prose-editor",
				spellcheck: cb.current.readOnly ? "false" : "true",
			}),
			nodeViews: {
				...fences.nodeViews,
				...tables.nodeViews,
				[nodeType.taskItem.name]: (node, v, getPos) => taskItemView(node, v, getPos),
			},
			dispatchTransaction(tr: Transaction) {
				const next = view.state.apply(tr);
				view.updateState(next);
				// The inbound value landing is not an edit: committing it back would
				// echo the server's write, normalized, as if someone had typed it.
				if (tr.docChanged && !tr.getMeta(INBOUND)) {
					dirtyRef.current = true;
					queueSave();
					cb.current.onEdit?.(() => md().serializeMarkdown(view.state.doc));
				}
			},
			handleDOMEvents: {
				blur: (_view, e) => {
					// Into a fence is still inside the editor, not a save point.
					if (!host.contains((e as FocusEvent).relatedTarget as Node | null)) commit();
					return false;
				},
			},
		});
		viewRef.current = view;
		cb.current.onView?.(view);
		handleRef.current = contract.handle(view);
		announce();

		// ProseMirror's blur covers its own element. This covers focus leaving
		// from inside a fence, which ProseMirror's element never sees.
		const leave = (e: FocusEvent) => {
			if (!host.contains(e.relatedTarget as Node | null)) commit();
		};
		host.addEventListener("focusout", leave);

		return () => {
			host.removeEventListener("focusout", leave);
			handleRef.current = null;
			announce();
			cb.current.onView?.(null);
			const lost = [...committedRef.current.values()];
			committedRef.current.clear();
			holdsRef.current.clear();
			for (const fn of lost) fn?.();
			if (saveTimer.current !== null) window.clearTimeout(saveTimer.current);
			saveTimer.current = null;
			viewRef.current = null;
			view.destroy();
		};
		// The view is built once per schema and driven imperatively from here on.
	}, [commit, saved, hold, announce, queueSave, submit, schema, touch]);

	// -- inbound value -----------------------------------------------------
	//
	// Last actor wins, but not mid-keystroke: an inbound value must never yank
	// text out from under someone who has uncommitted edits. Once the document
	// is clean the server's copy is the truth and gets adopted, caret or no
	// caret.
	// biome-ignore lint/correctness/useExhaustiveDependencies: a send asks for a fresh look.
	useEffect(() => {
		const view = viewRef.current;
		if (!view || dirtyRef.current) return;
		if (md().serializeMarkdown(view.state.doc) === value) return;
		const parsed = md().parseMarkdown(value);
		const tr = view.state.tr.replaceWith(0, view.state.doc.content.size, parsed.doc.content);
		tr.setMeta("addToHistory", false);
		tr.setMeta(INBOUND, true);
		view.dispatch(tr);
	}, [value, submits]);

	// `editable` and `attributes` read through `cb`, so a read-only flip only
	// needs a nudge to re-evaluate them and redraw the hint. The host hears
	// the flip too: a read-only editor takes no commands, so it has no handle.
	useEffect(() => {
		const view = viewRef.current;
		if (!view) return;
		view.setProps({ editable: () => !readOnly });
		view.dispatch(view.state.tr.setMeta(INBOUND, true));
		announce();
	}, [readOnly, announce]);

	return <div ref={hostRef} className={cn("nu-prose-host", className)} />;
}
