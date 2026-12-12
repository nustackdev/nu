// Media: images, video, audio, files, avatars and icons, display only.

import type { NodeEntry } from "../../tree";
import { AudioNode } from "./audio";
import { AvatarNode } from "./avatar";
import { FileNode } from "./file";
import { IconNode } from "./icon";
import { ImageNode } from "./image";
import { VideoNode } from "./video";

export const mediaEntries: Record<string, NodeEntry> = {
	Image: ImageNode,
	Video: VideoNode,
	Audio: AudioNode,
	File: FileNode,
	Avatar: AvatarNode,
	Icon: IconNode,
};
