// The kit's tree store instance, wired to the type registry.
//
// The store itself is react-free and lives in core. This is the single
// browser-wide instance; the React bindings over it are in hooks.ts.

import { createTreeStore } from "@nustackdev/ui-core";
import { resolve } from "./registry";

export const tree = createTreeStore({ resolve });
