import { expect, it } from "vitest";
import { History, restartTrail } from "./history";
import { historyNavigation as navigation } from "./navigation";

it("lets softstone keep a mark on an entry of History", async () => {
	restartTrail();
	let moves = 0;
	const stop = navigation.subscribe(() => moves++);
	navigation.pushMark("menu");
	expect(navigation.hasMark("menu")).toBe(true);
	expect(History.mark("menu")).toBe(true);
	expect(navigation.canGoBack()).toBe(true);
	const popped = new Promise((resolve) =>
		window.addEventListener("popstate", resolve, { once: true }),
	);
	navigation.dropMark("menu");
	await popped;
	expect(navigation.hasMark("menu")).toBe(false);
	expect(navigation.path()).toBe(History.current().path);
	expect(moves).toBe(2);
	stop();
});
