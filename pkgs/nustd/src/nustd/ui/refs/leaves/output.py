"""Output leaves -- server-owned sinks that render into the body.

Server pushes values via `write` / `append`; the browser only renders,
never reads back. Every Ref here is a ``LeafRef``: it draws one thing from
its own props and never has children. A write is a partial merge of props,
so each setter sends just the keys it names.

Content (Heading, Text, Html, Link, Kbd, Shortcut, RelativeTime, JsonView),
status and measures (Alert, Badge, StatusDot, StatusPill, StatusSquares,
EmptyState, Skeleton, Spinner, Progress, Gauge, Stat), data (CalendarHeatmap),
layout (Separator), and identity and place (Avatar, Breadcrumb).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from typing_extensions import Self

import nu
from nu.lang.sentinels import UNSET
from nustd.ui.core import ACTION, DISMISS, Changed, Emits, Write

from ..vocab import HeadingTone, StatusTone, Target, TextAlign, Tone, one_of, spelled
from ..vocab import set_href as _set_href
from .base import LeafRef


if TYPE_CHECKING:
    from nu.lang import Nu
    from nu.lang.args import Arg, BoolArg, DictArg, FloatArg, IntArg, ListArg, NoneArg, StrArg
    from nu.lang.sentinels import Unset


Variant = Literal["neutral", "info", "warn", "ok", "danger"]


class AlertRef(Emits, LeafRef):
    """Display banner ref. `write` carries partial updates; `notify` fires on user dismiss.

    Variant maps to the Alert primitive's `tone` (5 tones per kit): `neutral`
    picks the plain elevated surface, the rest attach the matching status
    wash / line / fg + auto icon. The renderer falls back to `neutral` for
    unmapped values.
    """

    _wire_type = "Alert"

    @classmethod
    def slot(
        cls,
        *,
        variant: Variant = "info",
        title: str = "",
        body: str = "",
        dismissible: bool = False,
    ) -> Self:
        variant = one_of("AlertRef", "variant", variant, Variant)  # type: ignore[assignment]
        return super().slot(variant=variant, title=title, body=body, dismissible=dismissible)

    def set_variant(self, name: Variant | StrArg) -> Nu:
        from nu.forms import Dict

        return spelled("AlertRef", "variant", name, Variant) >> Write(self, Dict.of(variant=name))

    def set_title(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(title=text))

    def set_body(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(body=text))

    def set_dismissible(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(dismissible=flag))

    def set(
        self,
        title: StrArg,
        body: StrArg = UNSET,
        variant: Variant | StrArg = UNSET,
        dismissible: BoolArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"title": title}
        if body is not UNSET:
            payload["body"] = body
        if variant is not UNSET:
            payload["variant"] = variant
        if dismissible is not UNSET:
            payload["dismissible"] = dismissible
        write = Write(self, Dict.of(**payload))
        if variant is UNSET:
            return write
        return spelled("AlertRef", "variant", variant, Variant) >> write

    def on_dismiss(self) -> Changed:
        """``{event: "dismiss"}``: the person closed the banner."""
        return Changed(self, DISMISS)


BadgeVariant = Literal["info", "warn", "ok", "danger", "neutral", "dashed", "brand", "secondary"]
BadgeSize = Literal["sm", "md", "lg"]


class BadgeRef(LeafRef):
    """Display-only badge ref. One `write` op carries every mutation.

    Variant maps to the Badge primitive's status tones; `neutral` becomes the
    kit `outline` (transparent bg, muted border). `dashed` is the unfilled
    chip for a value that is not there, like "empty" or "none". `brand` is
    the Afterglow identity chip and `secondary` the Starlight one, for a
    label that is not a status ("New", "Beta", a plan name).
    """

    _wire_type = "Badge"

    @classmethod
    def slot(
        cls, *, label: str = "", variant: BadgeVariant = "neutral", size: BadgeSize = "md"
    ) -> Self:
        variant = one_of("BadgeRef", "variant", variant, BadgeVariant)  # type: ignore[assignment]
        return super().slot(label=label, variant=variant, size=size)

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_variant(self, name: BadgeVariant | StrArg) -> Nu:
        from nu.forms import Dict

        return spelled("BadgeRef", "variant", name, BadgeVariant) >> Write(
            self, Dict.of(variant=name)
        )

    def set_size(self, name: BadgeSize | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set(
        self,
        label: StrArg,
        variant: BadgeVariant | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"label": label}
        if variant is not UNSET:
            payload["variant"] = variant
        write = Write(self, Dict.of(**payload))
        if variant is UNSET:
            return write
        return spelled("BadgeRef", "variant", variant, BadgeVariant) >> write


class SeparatorRef(LeafRef):
    """Display-only divider ref. One `write` op carries every mutation.

    `align` places the label along the rule.
    """

    _wire_type = "Separator"

    @classmethod
    def slot(cls, *, label: str = "", align: TextAlign = "center") -> Self:
        return super().slot(label=label, align=align)

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_align(self, side: TextAlign | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(align=side))

    def set(
        self,
        label: StrArg,
        align: TextAlign | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"label": label}
        if align is not UNSET:
            payload["align"] = align
        return Write(self, Dict.of(**payload))


EmptySize = Literal["sm", "md"]


class EmptyStateRef(Emits, LeafRef):
    """What a region says while it has nothing to show.

    `label` is the one line that says what is missing, `description` a smaller
    line under it. `sm` fits a sidebar, `md` a page section. `icon` is a
    lucide name (see `ButtonRef`) drawn above. `action` labels the way
    out, a small button under the text that `.on_action()` hears; with
    `action_href` it is a link that looks like that button, and still notifies;
    `action_target` opens it in this tab or a new one.
    """

    _wire_type = "EmptyState"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        description: str = "",
        size: EmptySize = "md",
        icon: str = "",
        action: str = "",
        action_href: str = "",
        action_target: Target = "_self",
    ) -> Self:
        return super().slot(
            label=label,
            description=description,
            size=size,
            icon=icon,
            action=action,
            action_href=action_href,
            action_target=action_target,
        )

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_description(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(description=text))

    def set_size(self, name: EmptySize | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set_icon(self, name: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(icon=name))

    def set_action(
        self, label: StrArg, href: StrArg = UNSET, target: Target | StrArg = UNSET
    ) -> Nu:
        """Relabel the way out; an empty label hides it."""
        from nu.forms import Dict

        payload: dict[str, object] = {"action": label}
        if href is not UNSET:
            payload["action_href"] = href
        if target is not UNSET:
            payload["action_target"] = target
        return Write(self, Dict.of(**payload))

    def set(
        self,
        label: StrArg,
        description: StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"label": label}
        if description is not UNSET:
            payload["description"] = description
        return Write(self, Dict.of(**payload))

    def on_action(self) -> Changed:
        """``{event: "action"}``: the person took the way out."""
        return Changed(self, ACTION)


GaugeVariant = Literal["neutral", "ok", "warn", "danger"]


class GaugeRef(LeafRef):
    """Display-only gauge ref. One `write` op carries every mutation.

    Variant is the tone the arc reads with. `neutral` maps to the kit Gauge
    `accent` tone (brand purple); the other three map 1:1 to status tokens.
    """

    _wire_type = "Gauge"

    @classmethod
    def slot(
        cls,
        *,
        value: float = 0.0,
        caption: str = "",
        variant: GaugeVariant = "neutral",
    ) -> Self:
        variant = one_of("GaugeRef", "variant", variant, GaugeVariant)  # type: ignore[assignment]
        return super().slot(value=value, caption=caption, variant=variant)

    def set_value(self, value: FloatArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(value=value))

    def set_caption(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(caption=text))

    def set_variant(self, variant: GaugeVariant | StrArg) -> Nu:
        from nu.forms import Dict

        return spelled("GaugeRef", "variant", variant, GaugeVariant) >> Write(
            self, Dict.of(variant=variant)
        )

    def set(
        self,
        value: FloatArg,
        caption: StrArg = UNSET,
        variant: GaugeVariant | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"value": value}
        if caption is not UNSET:
            payload["caption"] = caption
        if variant is not UNSET:
            payload["variant"] = variant
        write = Write(self, Dict.of(**payload))
        if variant is UNSET:
            return write
        return spelled("GaugeRef", "variant", variant, GaugeVariant) >> write


CalendarTone = Literal["accent", "accent-2"]
WeekStart = Literal["mon", "sun"]


class CalendarHeatmapRef(LeafRef):
    """A year of days as a grid of shaded squares, contribution-map style.

    `values` maps a day (``"2026-11-10"``) to a count, or to named counts
    (``{"jobs": 2, "builds": 7}``): the shade is the sum, the tooltip names
    each part, and a part key is a plural noun (one of it drops the s). For
    plain counts `unit` names them (``"commits"``). Shade steps are the
    quartiles of the window's non-zero days. The grid is `weeks` columns
    ending with the week of `end` (``""`` is today). `suffix` follows a day's
    counts (``"finished"``); `peak_label` leads the busiest-day line, empty
    hides it. `tone` is ``accent`` (Afterglow, people acting) or
    ``accent-2`` (Starlight, system data).

    A write replaces `values` whole: send the full window each time.
    """

    _wire_type = "CalendarHeatmap"

    @classmethod
    def slot(
        cls,
        *,
        values: dict[str, Any] | None = None,
        end: str = "",
        weeks: int = 53,
        week_start: WeekStart = "mon",
        tone: CalendarTone = "accent",
        title: str = "",
        unit: str = "",
        suffix: str = "",
        peak_label: str = "Busiest",
        show_totals: bool = True,
        show_legend: bool = True,
    ) -> Self:
        return super().slot(
            values=dict(values or {}),
            end=end,
            weeks=int(weeks),
            week_start=week_start,
            tone=tone,
            title=title,
            unit=unit,
            suffix=suffix,
            peak_label=peak_label,
            show_totals=show_totals,
            show_legend=show_legend,
        )

    def set_end(self, day: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(end=day))

    def set_title(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(title=text))

    def set_tone(self, tone: CalendarTone | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(tone=tone))

    def set(
        self,
        values: DictArg[str, Any],
        end: StrArg = UNSET,
        title: StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"values": values}
        if end is not UNSET:
            payload["end"] = end
        if title is not UNSET:
            payload["title"] = title
        return Write(self, Dict.of(**payload))


HeadingSize = Literal["display", "3xl", "2xl", "xl", "lg"]


class HeadingRef(LeafRef):
    """Display-only heading ref. One `write` op carries every mutation.

    `level` is the tag (h1..h4) and, by default, the size. `size` sets the
    look apart from the tag: `display` is the hero step past h1, so a landing
    title stays an h1 for the outline while it reads larger. None follows the
    level. `eyebrow` is a small accent label above, `subtitle` a secondary
    line under; both take the heading's align.
    """

    _wire_type = "Heading"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        level: int = 1,
        align: TextAlign = "start",
        size: HeadingSize | None = None,
        tone: HeadingTone = "primary",
        eyebrow: str = "",
        subtitle: str = "",
    ) -> Self:
        return super().slot(
            label=label,
            level=level,
            align=align,
            size=size,
            tone=tone,
            eyebrow=eyebrow,
            subtitle=subtitle,
        )

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_level(self, n: IntArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(level=n))

    def set_align(self, side: TextAlign | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(align=side))

    def set_size(self, name: HeadingSize | StrArg | None) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set_tone(self, name: HeadingTone | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(tone=name))

    def set_eyebrow(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(eyebrow=text))

    def set_subtitle(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(subtitle=text))

    def set(
        self,
        label: StrArg,
        level: IntArg = UNSET,
        align: TextAlign | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"label": label}
        if level is not UNSET:
            payload["level"] = level
        if align is not UNSET:
            payload["align"] = align
        return Write(self, Dict.of(**payload))


class HtmlRef(LeafRef):
    """Display-only html document, drawn in a sandboxed frame. One `write` op carries every mutation.

    Scripts in the document run, but the frame is its own origin: it cannot
    reach the page around it. With no ``height`` the frame follows its content.
    """

    _wire_type = "Html"

    @classmethod
    def slot(
        cls,
        *,
        html: str = "",
        title: str = "",
        height: int | None = None,
        bordered: bool = True,
    ) -> Self:
        return super().slot(html=html, title=title, height=height, bordered=bordered)

    def set_html(self, doc: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(html=doc))

    def set_title(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(title=text))

    def set_height(self, px: IntArg | None) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(height=px))

    def set_bordered(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(bordered=flag))

    def set(
        self,
        html: StrArg,
        title: StrArg = UNSET,
        height: IntArg = UNSET,
        bordered: BoolArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"html": html}
        if title is not UNSET:
            payload["title"] = title
        if height is not UNSET:
            payload["height"] = height
        if bordered is not UNSET:
            payload["bordered"] = bordered
        return Write(self, Dict.of(**payload))


Theme = Literal["light", "dark"]


class JsonViewRef(LeafRef):
    """Display-only json viewer ref. One `write` op carries every mutation via partial-merge."""

    _wire_type = "JsonView"

    @classmethod
    def slot(
        cls,
        *,
        value: object = None,
        expand_depth: int = 1,
        theme: Theme = "light",
        copyable: bool = False,
        sortable: bool = False,
        max_height: int | None = None,
    ) -> Self:
        return super().slot(
            value=value,
            expand_depth=expand_depth,
            theme=theme,
            copyable=copyable,
            sortable=sortable,
            max_height=max_height,
        )

    def set_value(self, value: Arg[Any]) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(value=value))

    def set_expand_depth(self, depth: IntArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(expand_depth=depth))

    def set_theme(self, name: Theme | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(theme=name))

    def set_copyable(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(copyable=flag))

    def set_sortable(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(sortable=flag))

    def set_max_height(self, px: IntArg | None) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(max_height=px))

    def set(
        self,
        value: Arg[Any],
        expand_depth: IntArg = UNSET,
        theme: Theme | StrArg = UNSET,
        copyable: BoolArg = UNSET,
        sortable: BoolArg = UNSET,
        max_height: IntArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"value": value}
        if expand_depth is not UNSET:
            payload["expand_depth"] = expand_depth
        if theme is not UNSET:
            payload["theme"] = theme
        if copyable is not UNSET:
            payload["copyable"] = copyable
        if sortable is not UNSET:
            payload["sortable"] = sortable
        if max_height is not UNSET:
            payload["max_height"] = max_height
        return Write(self, Dict.of(**payload))


LinkVariant = Literal["text", "muted"]


class LinkRef(LeafRef):
    """A text link: a real anchor, href and target. One `write` op carries every mutation.

    `variant` is the ink. `text` is a link in prose and `muted` the same in
    the secondary ink; both run inline in a Line. A link that looks like a
    button is a `ButtonRef` with an `href`. `icon` is a lucide name
    (see `ButtonRef`) drawn before the label, `arrow` a trailing arrow; the
    arrow replaces the external glyph. A same-origin link opening in this tab
    is routed by the host without a page load; the rest are the browser's.
    """

    _wire_type = "Link"

    @classmethod
    def slot(
        cls,
        *,
        href: str = "",
        label: str = "",
        target: Target = "_self",
        external: bool | None = None,
        variant: LinkVariant = "text",
        icon: str = "",
        arrow: bool = False,
    ) -> Self:
        return super().slot(
            href=href,
            label=label,
            target=target,
            external=external,
            variant=variant,
            icon=icon,
            arrow=arrow,
        )

    def set_href(self, url: StrArg, target: Target | StrArg = UNSET) -> Nu:
        """Point the link at ``url``; ``target`` too when given, else it keeps its own."""
        return _set_href(self, url, target)

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_target(self, name: Target | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(target=name))

    def set_external(self, flag: BoolArg | None) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(external=flag))

    def set_variant(self, name: LinkVariant | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(variant=name))

    def set_icon(self, name: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(icon=name))

    def set_arrow(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(arrow=flag))

    def set(
        self,
        href: StrArg | Unset = UNSET,
        label: StrArg | Unset = UNSET,
        target: Target | StrArg | Unset = UNSET,
        external: BoolArg | NoneArg | Unset = UNSET,
    ) -> Nu:
        # Sentinel-based kwargs so callers can pass `external=None` (auto)
        # without conflating it with "do not touch this field".
        from nu.forms import Dict

        payload: dict[str, object] = {}
        if href is not UNSET:
            payload["href"] = href
        if label is not UNSET:
            payload["label"] = label
        if target is not UNSET:
            payload["target"] = target
        if external is not UNSET:
            payload["external"] = external
        return Write(self, Dict.of(**payload))


class ProgressRef(LeafRef):
    """Display-only progress ref. One `write` op carries every mutation."""

    _wire_type = "Progress"

    @classmethod
    def slot(
        cls,
        *,
        value: float = 0.0,
        caption: str = "",
        indeterminate: bool = False,
    ) -> Self:
        return super().slot(value=value, caption=caption, indeterminate=indeterminate)

    def set_value(self, value: FloatArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(value=value))

    def set_caption(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(caption=text))

    def set_indeterminate(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(indeterminate=flag))

    def set(
        self,
        value: FloatArg,
        caption: StrArg = UNSET,
        indeterminate: BoolArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"value": value}
        if caption is not UNSET:
            payload["caption"] = caption
        if indeterminate is not UNSET:
            payload["indeterminate"] = indeterminate
        return Write(self, Dict.of(**payload))


Trend = Literal["up", "down", "flat"]


class StatRef(LeafRef):
    """Display-only stat ref. Server-owned, single `write` op carries partial updates."""

    _wire_type = "Stat"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        value: str = "",
        delta: str = "",
        trend: Trend = "flat",
    ) -> Self:
        return super().slot(label=label, value=value, delta=delta, trend=trend)

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_value(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(value=text))

    def set_delta(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(delta=text))

    def set_trend(self, name: Trend | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(trend=name))

    def set(
        self,
        value: StrArg,
        label: StrArg = UNSET,
        delta: StrArg = UNSET,
        trend: Trend | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"value": value}
        if label is not UNSET:
            payload["label"] = label
        if delta is not UNSET:
            payload["delta"] = delta
        if trend is not UNSET:
            payload["trend"] = trend
        return Write(self, Dict.of(**payload))


class StatusDotRef(LeafRef):
    """A tone dot for a live state (connected, running, failing).

    A dot is color only, so give it a `label` unless text next to it already
    says the state: the label is what a screen reader announces. `pulse`
    animates it, for a state still in motion.
    """

    _wire_type = "StatusDot"

    @classmethod
    def slot(cls, *, tone: StatusTone = "neutral", label: str = "", pulse: bool = False) -> Self:
        tone = one_of("StatusDotRef", "tone", tone, StatusTone)  # type: ignore[assignment]
        return super().slot(tone=tone, label=label, pulse=pulse)

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_pulse(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(pulse=flag))

    def set(
        self,
        tone: StatusTone | StrArg,
        label: StrArg = UNSET,
        pulse: BoolArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"tone": tone}
        if label is not UNSET:
            payload["label"] = label
        if pulse is not UNSET:
            payload["pulse"] = pulse
        return spelled("StatusDotRef", "tone", tone, StatusTone) >> Write(self, Dict.of(**payload))


SquareTone = Literal["danger", "warn", "info", "ok", "neutral", "empty"]
SquaresTotal = Literal["overflow", "always", "never"]


class StatusSquaresRef(LeafRef):
    """A strip of status squares, one per item, for many items at a glance.

    `counts` maps a tone to how many items hold it (``{"ok": 994, "danger":
    3}``), so a thousand items ship as a few numbers. At most `max_items` squares
    draw, in severity order (danger, warn, info, ok, neutral, then `empty`,
    an outlined square for an idle item), so a problem never hides past the
    cap. Past it an ellipsis and the full count follow. `labels` words each
    tone for screen readers and the hover title (``{"danger": "failed"}``).
    `total` says when the count shows: past the cap, always, or never (for a
    caller that puts the count in its own column).

    A write replaces `counts` whole: send every tone each time.
    """

    _wire_type = "StatusSquares"

    @classmethod
    def slot(
        cls,
        *,
        counts: dict[str, int] | None = None,
        max_items: int = 10,
        labels: dict[str, str] | None = None,
        total: SquaresTotal = "overflow",
    ) -> Self:
        return super().slot(
            counts=dict(counts or {}),
            max_items=int(max_items),
            labels=dict(labels or {}),
            total=total,
        )

    def set_max_items(self, n: IntArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(max_items=n))

    def set_labels(self, labels: DictArg[str, str]) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(labels=labels))

    def set_total(self, when: SquaresTotal | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(total=when))

    def set(
        self,
        counts: DictArg[str, int],
        max_items: IntArg = UNSET,
        total: SquaresTotal | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"counts": counts}
        if max_items is not UNSET:
            payload["max_items"] = max_items
        if total is not UNSET:
            payload["total"] = total
        return Write(self, Dict.of(**payload))


RelativeTimeMode = Literal["ago", "duration"]


def _epoch_ms(ts: float | datetime | None) -> float | None:
    if isinstance(ts, datetime):
        return ts.timestamp() * 1000
    return None if ts is None else float(ts)


class RelativeTimeRef(LeafRef):
    """A stamp drawn as time from now, kept live in the browser.

    `ts` is the stamp in epoch ms (a ``datetime`` works too); send it once and
    the browser moves the text with the clock, so the server never writes
    again for time passing. `mode` ``ago`` reads ``"just now"``, ``"4m ago"``,
    ``"3d ago"``; ``duration`` reads the time since the stamp in two units
    (``"3m 12s"``, ``"2h 4m"``), for uptime or a running job. Hovering shows
    the absolute time. No stamp draws a muted dash.
    """

    _wire_type = "RelativeTime"

    @classmethod
    def slot(cls, *, ts: float | datetime | None = None, mode: RelativeTimeMode = "ago") -> Self:
        return super().slot(ts=_epoch_ms(ts), mode=mode)

    def set_mode(self, mode: RelativeTimeMode | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(mode=mode))

    def set(self, ts: FloatArg, mode: RelativeTimeMode | StrArg = UNSET) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"ts": ts}
        if mode is not UNSET:
            payload["mode"] = mode
        return Write(self, Dict.of(**payload))


KbdVariant = Literal["default", "ghost"]
KbdSize = Literal["sm", "md"]


class KbdRef(LeafRef):
    """One key cap, display only: a `K`, a `⌘`, an `Esc`.

    Draws its label as given, on any platform. For a combination that should
    read right on every platform (command on a Mac, control elsewhere), use
    `ShortcutRef`. `default` sits on a well, for a hint on its own; `ghost`
    drops it, for a hint inside something that already has a box.
    """

    _wire_type = "Kbd"

    @classmethod
    def slot(
        cls, *, label: str = "", variant: KbdVariant = "default", size: KbdSize = "md"
    ) -> Self:
        return super().slot(label=label, variant=variant, size=size)

    def set_variant(self, name: KbdVariant | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(variant=name))

    def set_size(self, name: KbdSize | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set(
        self,
        label: StrArg,
        variant: KbdVariant | StrArg = UNSET,
        size: KbdSize | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"label": label}
        if variant is not UNSET:
            payload["variant"] = variant
        if size is not UNSET:
            payload["size"] = size
        return Write(self, Dict.of(**payload))


class ShortcutRef(LeafRef):
    """A key combination by key name, display only: `["mod", "K"]`.

    The browser spells it for the reader's platform, one cap per key: `mod`
    is command on a Mac and control elsewhere, and `shift`, `alt`, `enter`,
    `esc`, `tab`, `backspace`, `delete`, `space` and the arrows (`up`,
    `down`, `left`, `right`) get their glyphs. Any other name is the key as
    typed. Modifiers first, in the order they are held.
    """

    _wire_type = "Shortcut"

    @classmethod
    def slot(
        cls,
        *,
        keys: list[str] | None = None,
        variant: KbdVariant = "default",
        size: KbdSize = "md",
    ) -> Self:
        return super().slot(keys=list(keys or []), variant=variant, size=size)

    def set_variant(self, name: KbdVariant | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(variant=name))

    def set_size(self, name: KbdSize | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set(
        self,
        keys: ListArg[str],
        variant: KbdVariant | StrArg = UNSET,
        size: KbdSize | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"keys": keys}
        if variant is not UNSET:
            payload["variant"] = variant
        if size is not UNSET:
            payload["size"] = size
        return Write(self, Dict.of(**payload))


TextSize = Literal["xs", "sm", "base", "lg", "xl"]
TextWeight = Literal["regular", "medium", "semibold", "bold"]


class TextRef(LeafRef):
    """Display-only string ref. Body copy.

    `tone` is the ink: `secondary` and `muted` step back for a caption or a
    hint, `accent` and the status tones call a line out. `lines` clamps the
    paragraph: 0 wraps freely, 1 is one line cut with an ellipsis, n stops
    after n lines. In a Line the text is a run that keeps the Line's type
    where it sets nothing of its own.

    Only the style props that differ from the default are seeded, so the
    chain of a plain body text, the most common node on a page, stays
    ``{value}``. The browser reads a missing one as its default.
    """

    _wire_type = "Text"

    @classmethod
    def slot(
        cls,
        *,
        value: str = "",
        tone: Tone = "primary",
        size: TextSize = "base",
        weight: TextWeight = "regular",
        align: TextAlign = "start",
        mono: bool = False,
        lines: int = 0,
    ) -> Self:
        style = {
            "tone": (tone, "primary"),
            "size": (size, "base"),
            "weight": (weight, "regular"),
            "align": (align, "start"),
            "mono": (mono, False),
            "lines": (lines, 0),
        }
        props = {k: v for k, (v, default) in style.items() if v != default}
        return super().slot(value=value, **props)

    def set(self, value: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(value=value))

    def set_tone(self, name: Tone | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(tone=name))

    def set_size(self, name: TextSize | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set_weight(self, name: TextWeight | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(weight=name))

    def set_align(self, side: TextAlign | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(align=side))

    def set_mono(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(mono=flag))

    def set_lines(self, n: IntArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(lines=n))


MarkSize = Literal["sm", "md", "lg", "xl"]


class AvatarRef(LeafRef):
    """An image for a person or thing, initials from `name` when it has none.

    `src` is the image url; while it loads, or when it fails, the avatar
    shows up to two initials from `name`. `name` is also what a screen reader
    announces. `size` runs 24, 32, 40 and 48 px.
    """

    _wire_type = "Avatar"

    @classmethod
    def slot(cls, *, src: str = "", name: str = "", size: MarkSize = "md") -> Self:
        return super().slot(src=src, name=name, size=size)

    def set_src(self, url: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(src=url))

    def set_name(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(name=text))

    def set_size(self, name: MarkSize | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set(
        self,
        src: StrArg,
        *,
        name: StrArg = UNSET,
        size: MarkSize | StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"src": src}
        if name is not UNSET:
            payload["name"] = name
        if size is not UNSET:
            payload["size"] = size
        return Write(self, Dict.of(**payload))


def _normalize_crumbs(items: object) -> list[dict[str, str]]:
    """Accept ["Home", "Docs"] or [{"label": "Home", "href": "/"}] and return the dict form.

    A crumb's ``target`` rides along only when it names one, so a trail with
    none keeps its two-key crumbs.
    """
    if not isinstance(items, (list, tuple)):
        return []
    out: list[dict[str, str]] = []
    for item in items:
        if isinstance(item, str):
            out.append({"label": item, "href": ""})
        elif isinstance(item, dict):
            label = "" if item.get("label") is None else str(item["label"])
            href = "" if item.get("href") is None else str(item["href"])
            crumb = {"label": label, "href": href}
            if item.get("target") is not None:
                crumb["target"] = str(item["target"])
            out.append(crumb)
    return out


NormalizeCrumbs = nu.host(_normalize_crumbs, name="NormalizeCrumbs")


class BreadcrumbRef(LeafRef):
    """The trail to here, as crumbs of `{label, href}`, and `target` per crumb.

    The last crumb is the current page and is not a link; a crumb with no
    `href` reads as plain text. A plain string is a crumb with that label and
    no link. An href on another host gets the external mark, like `LinkRef`.
    A crumb opens in this tab unless its `target` is "_blank".
    """

    _wire_type = "Breadcrumb"

    @classmethod
    def slot(cls, *, items: list[str] | list[dict[str, str]] | None = None) -> Self:
        return super().slot(items=_normalize_crumbs(items or []))

    def set(self, items: ListArg[str] | ListArg[dict[str, str]]) -> Nu:
        # Normalized when it runs, so a literal and a computed list ship alike.
        from nu.forms import Dict

        return Write(self, Dict.of(items=NormalizeCrumbs(items)))


SkeletonShape = Literal["text", "rect", "circle"]


class SkeletonRef(LeafRef):
    """A pulsing placeholder where content is still loading.

    `text` draws `lines` bars of text height, the last one shorter. `rect` is
    one block `height` px tall (96 when 0). `circle` is a disc `height` px
    across (40 when 0), for an avatar to come. Text and rect take the width
    they are given; a circle keeps its size. No primary value, so no `set()`.
    """

    _wire_type = "Skeleton"

    @classmethod
    def slot(cls, *, lines: int = 1, shape: SkeletonShape = "text", height: int = 0) -> Self:
        return super().slot(lines=int(lines), shape=shape, height=int(height))

    def set_lines(self, n: IntArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(lines=n))

    def set_shape(self, name: SkeletonShape | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(shape=name))

    def set_height(self, px: IntArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(height=px))


class SpinnerRef(LeafRef):
    """Busy with no known progress; `ProgressRef` covers known progress.

    `label` says what it is busy with, next to the spinner and as its
    accessible name ("Loading" when empty). `size` runs 14, 16, 20 and 24 px.
    """

    _wire_type = "Spinner"

    @classmethod
    def slot(cls, *, size: MarkSize = "md", label: str = "") -> Self:
        return super().slot(size=size, label=label)

    def set_size(self, name: MarkSize | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set(self, label: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=label))


class StatusPillRef(LeafRef):
    """A state as icon + label, so it reads without color.

    Each tone draws its own icon (a triangle for `danger`, a check for `ok`,
    an info mark for `warn` and `info`, a ring for `neutral`), so the state
    survives color blindness and grayscale. Unlike `BadgeRef`, which tags,
    a pill says what state something is in.
    """

    _wire_type = "StatusPill"

    @classmethod
    def slot(cls, *, tone: StatusTone = "neutral", label: str = "") -> Self:
        tone = one_of("StatusPillRef", "tone", tone, StatusTone)  # type: ignore[assignment]
        return super().slot(tone=tone, label=label)

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_tone(self, name: StatusTone | StrArg) -> Nu:
        from nu.forms import Dict

        return spelled("StatusPillRef", "tone", name, StatusTone) >> Write(self, Dict.of(tone=name))

    def set(self, label: StrArg, *, tone: StatusTone | StrArg = UNSET) -> Nu:
        # Tone first in the payload when given, as `StatusDotRef` ships it.
        from nu.forms import Dict

        payload: dict[str, object] = {}
        if tone is not UNSET:
            payload["tone"] = tone
        payload["label"] = label
        write = Write(self, Dict.of(**payload))
        if tone is UNSET:
            return write
        return spelled("StatusPillRef", "tone", tone, StatusTone) >> write


__all__ = [
    "AlertRef",
    "AvatarRef",
    "BadgeRef",
    "BreadcrumbRef",
    "CalendarHeatmapRef",
    "EmptyStateRef",
    "GaugeRef",
    "HeadingRef",
    "JsonViewRef",
    "KbdRef",
    "LinkRef",
    "ProgressRef",
    "RelativeTimeRef",
    "SeparatorRef",
    "ShortcutRef",
    "SkeletonRef",
    "SpinnerRef",
    "StatRef",
    "StatusDotRef",
    "StatusPillRef",
    "StatusSquaresRef",
    "TextRef",
]
