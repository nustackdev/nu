// A menu row acts on a click that starts and ends on it, never on the
// release of the press that opened the menu (./dropdown-menu.tsx
// `pressedHere`). In a real browser, as only layout puts a row under the
// pointer: a dropdown flipped above its trigger near the window's bottom
// grows as its facts land, and until the popper places it again its last
// row covers the trigger, where the opening click is let go.

import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it } from "vitest";
import {
	ContextMenu,
	ContextMenuContent,
	ContextMenuItem,
	ContextMenuTrigger,
} from "./context-menu";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuTrigger,
} from "./dropdown-menu";

const ROWS = ["Copy link", "Open", "Rename"];

let host: HTMLDivElement;
let root: Root;
let picked: string[];
let land: () => void;

beforeEach(() => {
	host = document.createElement("div");
	document.body.append(host);
	root = createRoot(host);
	picked = [];
	land = () => {};
});

afterEach(() => {
	act(() => root.unmount());
	host.remove();
});

/** A menu whose head is a short placeholder until its facts land, a tall block then. */
function Facts() {
	const [landed, setLanded] = useState(false);
	land = () => setLanded(true);
	return <div style={{ height: landed ? 50 : 20 }} />;
}

function Dropdown() {
	return (
		<DropdownMenu>
			<DropdownMenuTrigger asChild>
				<button
					id="trigger"
					type="button"
					style={{ position: "fixed", left: 200, bottom: 30, width: 24, height: 24 }}
				/>
			</DropdownMenuTrigger>
			<DropdownMenuContent align="start" style={{ width: 200 }}>
				<Facts />
				{ROWS.map((r) => (
					<DropdownMenuItem key={r} onSelect={() => picked.push(r)}>
						{r}
					</DropdownMenuItem>
				))}
				<DropdownMenuItem variant="danger" onSelect={() => picked.push("Delete")}>
					Delete
				</DropdownMenuItem>
			</DropdownMenuContent>
		</DropdownMenu>
	);
}

const pointer = (type: string, x: number, y: number, button = 0) =>
	new PointerEvent(type, {
		bubbles: true,
		cancelable: true,
		button,
		pointerType: "mouse",
		clientX: x,
		clientY: y,
	});

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Press the trigger, the menu opens above it; its facts land; the press is let go where it was. */
async function pressThenRelease(): Promise<HTMLElement | null> {
	await act(async () => root.render(<Dropdown />));
	const trigger = document.getElementById("trigger") as HTMLElement;
	const r = trigger.getBoundingClientRect();
	const x = r.left + r.width / 2;
	const y = r.top + r.height / 2;
	await act(async () => {
		trigger.dispatchEvent(pointer("pointerdown", x, y));
	});
	await wait(50);
	expect(
		document.querySelector("[data-slot=dropdown-menu-content]")?.getAttribute("data-side"),
	).toBe("top");
	// The facts land: the content grows down over the trigger before it is placed again.
	act(() => land());
	const under = document.elementFromPoint(x, y) as HTMLElement | null;
	under?.dispatchEvent(pointer("pointerup", x, y));
	await wait(50);
	return under?.closest("[role=menuitem]") as HTMLElement | null;
}

it("lets go of the opening press over the row the menu slid under it, and picks nothing", async () => {
	const row = await pressThenRelease();
	// The row really was under the pointer: the release had something to pick.
	expect(row?.textContent).toBe("Delete");
	expect(picked).toEqual([]);
});

it("still picks a row clicked on it", async () => {
	await pressThenRelease();
	await wait(50);
	const del = [...document.querySelectorAll<HTMLElement>("[role=menuitem]")].find(
		(el) => el.textContent === "Delete",
	);
	const r = (del as HTMLElement).getBoundingClientRect();
	const x = r.left + 5;
	const y = r.top + r.height / 2;
	act(() => {
		del?.dispatchEvent(pointer("pointerdown", x, y));
		del?.dispatchEvent(pointer("pointerup", x, y));
		del?.click();
	});
	expect(picked).toEqual(["Delete"]);
});

it("lets go of a right-click over a context menu row, and picks nothing", async () => {
	await act(async () =>
		root.render(
			<ContextMenu>
				<ContextMenuTrigger asChild>
					<div id="region" style={{ position: "fixed", inset: 0 }} />
				</ContextMenuTrigger>
				<ContextMenuContent style={{ width: 200 }}>
					{ROWS.map((r) => (
						<ContextMenuItem key={r} onSelect={() => picked.push(r)}>
							{r}
						</ContextMenuItem>
					))}
					<ContextMenuItem onSelect={() => picked.push("Delete")}>Delete</ContextMenuItem>
				</ContextMenuContent>
			</ContextMenu>,
		),
	);
	const region = document.getElementById("region") as HTMLElement;
	// Near the bottom: the menu is shifted up beside the pointer, its last row level with it.
	const x = 100;
	const y = window.innerHeight - 20;
	await act(async () => {
		region.dispatchEvent(pointer("pointerdown", x, y, 2));
		region.dispatchEvent(
			new MouseEvent("contextmenu", {
				bubbles: true,
				cancelable: true,
				button: 2,
				clientX: x,
				clientY: y,
			}),
		);
	});
	await wait(50);
	// The pointer drifts a few px as the button comes up, onto the last row.
	const under = document.elementFromPoint(x + 6, y) as HTMLElement | null;
	expect(under?.closest("[role=menuitem]")?.textContent).toBe("Delete");
	under?.dispatchEvent(pointer("pointerup", x + 6, y, 2));
	await wait(50);
	expect(picked).toEqual([]);
});
