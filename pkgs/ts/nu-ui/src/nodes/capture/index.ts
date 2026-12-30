// Capture: files, takes and drawings made in the browser, read on demand.

import type { NodeEntry } from "../../tree";
import { CameraCaptureNode } from "./camera-capture";
import { MicCaptureNode } from "./mic-capture";
import { SketchBoardNode } from "./sketch-board";
import { UploadFileNode, UploadFilesNode } from "./upload";

export const captureEntries: Record<string, NodeEntry> = {
	UploadFile: UploadFileNode,
	UploadFiles: UploadFilesNode,
	MicCapture: MicCaptureNode,
	CameraCapture: CameraCaptureNode,
	SketchBoard: SketchBoardNode,
};
