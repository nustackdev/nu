// @nustackdev/nu-ui, the main entry: what connects a browser to `nustd.ui`,
// without a single node type.
//
//   core/  the wire protocol and the tree store. No React
//   tree/  the page's one store, the hooks over it, the node registry,
//          NodeView and the browser's history
//
// The other entries:
//   ./nodes       every `ui.*Ref` as a node type, registered on import
//   ./styles.css  the classes only nodes use, on top of @softstone/ui/styles.css

export * from "./core";
export * from "./tree";
