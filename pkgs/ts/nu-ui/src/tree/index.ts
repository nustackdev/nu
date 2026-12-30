// Barrel for the tree store bindings.
//
//   store.ts    : the store instance, and inspectReaders (dev only)
//   hooks.ts    : useNodeSelect / useNode / useChildren / useChildWindow / useChildCount /
//                 useChildFold / useChildMax / useSend / ...
//   events.ts   : EVENTS, the shared event names
//   emit.ts     : useEmit / emit, how a node sends `{event, ...fields}`
//   watch.ts    : isWatched, which events the server listens for
//   counted.ts  : countedKeys / useHeldKey, keys counted per user, told on and off
//   outbox.ts   : enqueue / flushOutbox / unbatch, where an emitted event waits for its frame
//   registry.ts : register(type, { component, handlers, reads, dispose, fill })
//   NodeView.tsx: type lookup and recursion
//   windowed.tsx: WindowedChildren, a long child list drawn by its window
//   flow.tsx    : the flow a container hands its children, and `useFill`
//   history.ts  : History, the one writer of browser history and the one
//                 source of where the page is (useEntry, usePathname), the
//                 back trail (useCanGoBack) and marks (useMark)
//   history-model.ts : the trail and mark decisions, pure
//   query.ts    : the query string encoding, shared with the Python side
//   navigation.ts : History as the router of softstone's components
//   router.ts   : matchRoute / useRoute, branch matching on the entry
//   anchors.tsx : AnchorCatcher, plain in-app <a> clicks into History moves
//
// Registering a type = drop a module under ../nodes/ and add one line to
// ../nodes/index.ts.

export type { AnchorRule, Gesture } from "./anchors";
export { AnchorCatcher, catchAnchors, defaultAnchorRule, useAnchorCatcher } from "./anchors";
export type { CountedKeys, KeyMove } from "./counted";
export { COUNTED_WAIT_MS, countedKeys, useHeldKey } from "./counted";
export type { Emit, EventFields } from "./emit";
export { emit, emitEach, useEmit } from "./emit";
export { EVENTS } from "./events";
export type { Flow } from "./flow";
export { FlowProvider, useFill, useFlow } from "./flow";
export type { Entry, Move, MoveKind, MoveOptions } from "./history";
export {
	History,
	matchesPath,
	TRAVERSE_WINDOW_MS,
	trimSlash,
	useCanGoBack,
	useEntry,
	useMark,
	usePathname,
} from "./history";
export { markOf } from "./history-model";
export {
	nodeAt,
	pathKey,
	shallowEqual,
	useBoolProp,
	useChildCount,
	useChildFold,
	useChildMax,
	useChildren,
	useChildWindow,
	useEnumProp,
	useExists,
	useHasChild,
	useHidden,
	useListProp,
	useNode,
	useNodeSelect,
	useNumberProp,
	useProp,
	useProps,
	useSend,
	useSetProps,
	useSetValue,
	useStringProp,
	useValue,
} from "./hooks";
export type { CellProps } from "./NodeView";
export {
	ACTIONS_SLOT,
	BareCell,
	BlockCell,
	ChildView,
	indexedOrder,
	NodeChildren,
	NodeView,
	SlotView,
} from "./NodeView";
export { historyNavigation } from "./navigation";
export { enqueue, enqueueAll, FLUSH_MS, flushOutbox, unbatch } from "./outbox";
export type { Query, QueryValue } from "./query";
export { mergeQuery, parseQuery, queryValue, serializeQuery } from "./query";
export type { InputSpec, NodeEntry, NodeProps, Reads } from "./registry";
export {
	componentFor,
	isFill,
	isGrow,
	mainRead,
	readOf,
	register,
	registry,
	resolve,
} from "./registry";
export type { RouteBranch, RouteMatch, RouteParams } from "./router";
export { matchRoute, useRoute } from "./router";
export { inspectReaders, tree } from "./store";
export { ANY, isWatched } from "./watch";
export type { WindowedChildrenProps } from "./windowed";
export { WindowedChildren } from "./windowed";
