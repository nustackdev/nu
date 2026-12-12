// Touch-only parts of @nustackdev/ui-kit, imported as `@nustackdev/ui-kit/touch`.
//
// Tier 2 of the overlay hierarchy: what the root overlays turn into on a
// phone, plus the phone's chrome. Everything in the root entry works on
// desktop and phone alike; what lives here only makes sense under a finger,
// and the import line says so.
//   surface     BottomSheet, the phone's one floating surface. Dialog,
//               Popover, the menus, the pickers and CommandPalette already
//               render into it, so a phone app reaches for it only for
//               custom bottom content
//   navigation  Screen, a level pushed on top (back leaves it); Pager,
//               sibling pages
//   chrome      AppFrame (safe areas, bar slots, the tray bar's room),
//               AppBar on top, BottomBar under the thumb

// surface

export {
	BottomSheet,
	BottomSheetClose,
	BottomSheetContent,
	type BottomSheetContentProps,
	BottomSheetDescription,
	BottomSheetFooter,
	BottomSheetHeader,
	type BottomSheetProps,
	BottomSheetTitle,
	BottomSheetTitleBox,
	BottomSheetTrigger,
} from "./components/touch/bottom-sheet";

// navigation

export { Pager, PagerPage, type PagerProps } from "./components/touch/pager";
export {
	Screen,
	ScreenClose,
	ScreenContent,
	type ScreenContentProps,
	type ScreenProps,
	type ScreenSide,
	ScreenTrigger,
} from "./components/touch/screen";

// chrome

export {
	AppBar,
	AppBarAction,
	type AppBarActionProps,
	AppBarBack,
	type AppBarBackProps,
	type AppBarProps,
} from "./components/touch/app-bar";
export { AppFrame, AppFrameBody, type AppFrameProps } from "./components/touch/app-frame";
export {
	BottomBar,
	BottomBarItem,
	type BottomBarItemProps,
	type BottomBarProps,
} from "./components/touch/bottom-bar";
