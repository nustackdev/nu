// Pickers: a value picked on a track or a surface (number, color, icon,
// date, time).

import type { NodeEntry } from "../../tree";
import { ColorPickerNode } from "./color-picker";
import { DatePickerNode } from "./date-picker";
import { DateRangePickerNode } from "./date-range-picker";
import { DateTimePickerNode } from "./date-time-picker";
import { IconPickerNode } from "./icon-picker";
import { RangeSliderNode } from "./range-slider";
import { SliderNode } from "./slider";
import { TimePickerNode } from "./time-picker";

export const pickersEntries: Record<string, NodeEntry> = {
	Slider: SliderNode,
	RangeSlider: RangeSliderNode,
	ColorPicker: ColorPickerNode,
	IconPicker: IconPickerNode,
	DatePicker: DatePickerNode,
	DateRangePicker: DateRangePickerNode,
	DateTimePicker: DateTimePickerNode,
	TimePicker: TimePickerNode,
};
