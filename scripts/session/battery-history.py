#!/usr/bin/env python3
"""Display battery level history and charge/discharge analytics."""

from __future__ import annotations

import datetime as dt
import sys
import time

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from battery_analytics import (
    BatteryHistory,
    PERIOD_DAYS,
    day_bounds,
    downsample,
    period_start,
    read_batteries,
    summarize,
)


PERIOD_LABELS = {
    "day": "Day",
    "week": "Week",
    "month": "Month",
    "year": "Year",
}
PERIOD_TOOLTIPS = {
    "day": "Last 24 hours",
    "week": "Last 7 days",
    "month": "Last 30 days",
    "year": "Last 12 months",
}
COLORS = {
    "charging": (0.64, 0.75, 0.55),
    "discharging": (0.92, 0.72, 0.42),
    "full": (0.53, 0.72, 0.78),
    "default": (0.67, 0.67, 0.67),
}
CSS = b"""
window {
    background-color: #0c0d10;
    color: #d5d5d5;
}
.page-title { color: #eeeeee; font-size: 19px; font-weight: 600; }
.page-subtitle { color: #888888; font-size: 10px; }
.metric-label { color: #888888; font-size: 9px; }
.metric-value { color: #e5e5e5; font-size: 20px; font-weight: 500; }
.metric-detail { color: #999999; font-size: 9px; }
.chart-title { color: #d5d5d5; font-size: 12px; font-weight: 500; }
.footnote { color: #777777; font-size: 9px; }
"""
PERIOD_BUTTON_CSS = b"""
button.period-button,
button.period-button:focus,
button.period-button:active {
    background-color: #0c0d10;
    background-image: none;
    color: #aaaaaa;
    border: 1px solid transparent;
    border-radius: 4px;
    box-shadow: none;
    padding: 5px 9px;
}
button.period-button:hover {
    background-color: #17191f;
    background-image: none;
    color: #ffffff;
    border-color: #2a2c32;
}
button.period-button.selected,
button.period-button.selected:hover {
    background-color: #202126;
    background-image: none;
    color: #ffffff;
    border-color: #383a40;
}
button.period-button label { color: #aaaaaa; }
button.period-button:hover label,
button.period-button.selected label { color: #ffffff; }
"""


def format_duration(hours: float | None) -> str:
    if hours is None:
        return "Building estimate"
    minutes = max(0, round(hours * 60))
    days, minutes = divmod(minutes, 24 * 60)
    whole_hours, minutes = divmod(minutes, 60)
    if days:
        return f"{days}d {whole_hours}h"
    if whole_hours:
        return f"{whole_hours}h {minutes}m"
    return f"{minutes}m"


def _apply_style() -> None:
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen,
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )


class BatteryHistoryWindow(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(title="Battery History & Analytics")
        self.set_default_size(880, 600)
        self.set_size_request(640, 480)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.history = BatteryHistory()
        self.period = "day"
        self.selected_day = dt.date.today()
        self.graph_samples: list[dict[str, object]] = []
        self.hover_sample: dict[str, object] | None = None
        self.hover_position: tuple[float, float] | None = None
        self.metric_values: dict[str, Gtk.Label] = {}
        self.metric_details: dict[str, Gtk.Label] = {}
        self.metric_labels: dict[str, Gtk.Label] = {}

        self._record_current_sample()
        self._build_ui()
        self.refresh()
        GLib.timeout_add_seconds(60, self._refresh_timer)

    def _record_current_sample(self) -> None:
        self.history.record(read_batteries())

    def _build_ui(self) -> None:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=13)
        page.set_margin_start(20)
        page.set_margin_end(20)
        page.set_margin_top(16)
        page.set_margin_bottom(12)
        self.add(page)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        page.pack_start(header, False, False, 0)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        header.pack_start(title_box, True, True, 0)
        title = Gtk.Label(label="Battery history")
        title.set_xalign(0)
        title.get_style_context().add_class("page-title")
        title_box.pack_start(title, False, False, 0)
        subtitle = Gtk.Label(label="Charge, drain, and session estimates")
        subtitle.set_xalign(0)
        subtitle.get_style_context().add_class("page-subtitle")
        title_box.pack_start(subtitle, False, False, 0)

        period_selector = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.period_buttons: dict[str, Gtk.Button] = {}
        for key in PERIOD_DAYS:
            button = Gtk.Button(label=PERIOD_LABELS[key])
            button.set_tooltip_text(PERIOD_TOOLTIPS[key])
            style = button.get_style_context()
            style.add_class("period-button")
            button_provider = Gtk.CssProvider()
            button_provider.load_from_data(PERIOD_BUTTON_CSS)
            style.add_provider(button_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            if key == self.period:
                style.add_class("selected")
            button.connect("clicked", self._select_period, key)
            self.period_buttons[key] = button
            period_selector.pack_start(button, False, False, 0)
        self.date_button = Gtk.Button(label=self.selected_day.strftime("%d %b %Y"))
        self.date_button.set_tooltip_text("Select a calendar day")
        date_style = self.date_button.get_style_context()
        date_style.add_class("period-button")
        date_provider = Gtk.CssProvider()
        date_provider.load_from_data(PERIOD_BUTTON_CSS)
        date_style.add_provider(date_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.date_button.connect("clicked", self._show_day_picker)
        period_selector.pack_start(self.date_button, False, False, 0)
        self.day_popover = Gtk.Popover.new(self.date_button)
        self.day_calendar = Gtk.Calendar()
        self.day_calendar.select_month(self.selected_day.month - 1, self.selected_day.year)
        self.day_calendar.select_day(self.selected_day.day)
        day_picker = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        day_picker.set_margin_start(6)
        day_picker.set_margin_end(6)
        day_picker.set_margin_top(6)
        day_picker.set_margin_bottom(6)
        day_picker.pack_start(self.day_calendar, False, False, 0)
        view_day_button = Gtk.Button(label="View selected day")
        view_day_button.connect("clicked", self._select_day)
        day_picker.pack_start(view_day_button, False, False, 0)
        self.day_popover.add(day_picker)
        header.pack_end(period_selector, False, False, 0)

        metrics = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        page.pack_start(metrics, False, False, 0)
        metric_items = [
            ("level", "CURRENT LEVEL"),
            ("eta", "TIME TO EMPTY / FULL"),
            ("low", "TIME BELOW 20%"),
            ("sessions", "AVERAGE SESSION"),
        ]
        for key, label_text in metric_items:
            metric = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            label = Gtk.Label(label=label_text)
            label.set_xalign(0)
            label.get_style_context().add_class("metric-label")
            value = Gtk.Label(label="—")
            value.set_xalign(0)
            value.get_style_context().add_class("metric-value")
            detail = Gtk.Label(label="")
            detail.set_xalign(0)
            detail.get_style_context().add_class("metric-detail")
            metric.pack_start(label, False, False, 0)
            metric.pack_start(value, False, False, 0)
            metric.pack_start(detail, False, False, 0)
            metrics.pack_start(metric, True, True, 0)
            self.metric_labels[key] = label
            self.metric_values[key] = value
            self.metric_details[key] = detail

        chart_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        page.pack_start(chart_panel, True, True, 0)
        chart_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        chart_panel.pack_start(chart_header, False, False, 0)
        chart_title = Gtk.Label(label="Battery level")
        chart_title.set_xalign(0)
        chart_title.get_style_context().add_class("chart-title")
        chart_header.pack_start(chart_title, True, True, 0)
        self.chart_range = Gtk.Label(label="")
        self.chart_range.get_style_context().add_class("page-subtitle")
        chart_header.pack_end(self.chart_range, False, False, 0)

        legend = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        chart_panel.pack_start(legend, False, False, 0)
        for label_text, color in (
            ("Charging", "#A3BE8C"),
            ("Discharging", "#EBCB8B"),
            ("Full / idle", "#88B8C8"),
        ):
            label = Gtk.Label()
            label.set_markup(f'<span foreground="{color}">●</span> {label_text}')
            legend.pack_start(label, False, False, 0)

        self.chart = Gtk.DrawingArea()
        self.chart.set_size_request(-1, 300)
        self.chart.connect("draw", self._draw_chart)
        self.chart.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.chart.connect("motion-notify-event", self._chart_pointer_moved)
        self.chart.connect("leave-notify-event", self._chart_pointer_left)
        chart_panel.pack_start(self.chart, True, True, 0)

        self.status_line = Gtk.Label(label="")
        self.status_line.set_xalign(0)
        self.status_line.get_style_context().add_class("footnote")
        page.pack_start(self.status_line, False, False, 0)

    def _select_period(self, selected_button: Gtk.Button, period: str) -> None:
        if period == self.period:
            return
        self.period = period
        self.date_button.get_style_context().remove_class("selected")
        for key, button in self.period_buttons.items():
            style = button.get_style_context()
            if key == period:
                style.add_class("selected")
            else:
                style.remove_class("selected")
        self.refresh()

    def _show_day_picker(self, _button: Gtk.Button) -> None:
        self.day_popover.show_all()
        self.day_popover.popup()

    def _select_day(self, _button: Gtk.Button) -> None:
        year, month, day = self.day_calendar.get_date()
        selected_day = dt.date(year, month + 1, day)
        if selected_day == self.selected_day and self.period == "date":
            self.day_popover.popdown()
            return
        self.selected_day = selected_day
        self.period = "date"
        self.date_button.set_label(selected_day.strftime("%d %b %Y"))
        self.date_button.get_style_context().add_class("selected")
        for key, button in self.period_buttons.items():
            button.get_style_context().remove_class("selected")
        self.day_popover.popdown()
        self.refresh()

    def _refresh_timer(self) -> bool:
        self._record_current_sample()
        self.refresh()
        return True

    def refresh(self) -> None:
        now = int(time_now())
        if self.period == "date":
            start, day_end = day_bounds(self.selected_day)
            end = day_end if start > now else min(day_end, now)
            recent_end = end
            recent_start = max(start, recent_end - 6 * 60 * 60)
        else:
            start = period_start(self.period, now)
            end = now
            recent_start = now - 6 * 60 * 60
            recent_end = now
        period_samples = self.history.samples(start, end)
        self.graph_samples = downsample(period_samples)
        recent = self.history.samples(recent_start, recent_end)
        summary = summarize(period_samples, recent)

        self.metric_labels["level"].set_text(
            "LEVEL AT DAY END" if self.period == "date" else "CURRENT LEVEL"
        )
        current_percent = summary["current_percent"]
        current_status = summary["current_status"] or "No battery data"
        self.metric_values["level"].set_text(
            f"{current_percent:.0f}%" if current_percent is not None else "No data"
        )
        current_power = summary["current_power_w"]
        power_detail = f" · {current_power:.1f} W" if current_power is not None else ""
        self.metric_details["level"].set_text(f"{current_status}{power_detail}")

        eta = summary["time_to_empty_hours"]
        eta_basis = summary["time_to_empty_basis"]
        eta_label = "Time to empty"
        if current_status == "Charging":
            eta = summary["time_to_full_hours"]
            eta_basis = summary["time_to_full_basis"]
            eta_label = "Time to full"
        self.metric_values["eta"].set_text(format_duration(eta))
        self.metric_details["eta"].set_text(eta_basis or eta_label)

        low_hours = summary["low_battery_hours"]
        self.metric_values["low"].set_text(format_duration(low_hours))
        self.metric_details["low"].set_text(f"Observed below {int(20)}% in this period")

        charge_duration = format_duration(summary["average_charge_session_hours"])
        discharge_duration = format_duration(summary["average_discharge_session_hours"])
        self.metric_values["sessions"].set_text(charge_duration)
        self.metric_details["sessions"].set_text(f"Charge average · Drain {discharge_duration}")

        if self.period == "date":
            self.chart_range.set_text(self.selected_day.strftime("%A, %d %B %Y"))
        else:
            self.chart_range.set_text(
                f"{dt.datetime.fromtimestamp(start):%d %b %Y} – {dt.datetime.fromtimestamp(end):%d %b %Y}"
            )
        if self.graph_samples:
            status_text = (
                f"{len(self.graph_samples)} plotted samples · one-minute sampling · retained for 1 year"
            )
        elif self.period == "date":
            status_text = "No battery history for this day. History is collected from this login onward."
        else:
            status_text = "No battery history for this range. Tracking begins with this login."
        self.status_line.set_text(status_text)
        self.chart.queue_draw()

    def _chart_pointer_moved(self, _widget: Gtk.DrawingArea, event: Gdk.EventMotion) -> bool:
        allocation = self.chart.get_allocation()
        left, right, top, bottom = 48.0, 16.0, 16.0, 30.0
        plot_width = max(1.0, allocation.width - left - right)
        plot_height = max(1.0, allocation.height - top - bottom)
        now = int(time_now())
        if self.period == "date":
            start, day_end = day_bounds(self.selected_day)
            end = day_end if start > now else min(day_end, now)
        else:
            start, end = period_start(self.period, now), now
        span = max(1, end - start)
        x, y = float(event.x), float(event.y)
        if not self.graph_samples or not (left <= x <= allocation.width - right and top <= y <= top + plot_height):
            self.hover_sample = None
            self.hover_position = None
            self.chart.queue_draw()
            return False

        def point_distance(sample: dict[str, object]) -> tuple[float, float, float]:
            point_x = left + plot_width * (float(sample["timestamp"]) - start) / span
            point_y = top + plot_height * (100 - float(sample["percent"])) / 100
            return (point_x - x) ** 2 + (point_y - y) ** 2, point_x, point_y

        nearest = min(self.graph_samples, key=lambda sample: point_distance(sample)[0])
        distance_squared, point_x, point_y = point_distance(nearest)
        if distance_squared <= 15 ** 2:
            self.hover_sample = nearest
            self.hover_position = (point_x, point_y)
        else:
            self.hover_sample = None
            self.hover_position = None
        self.chart.queue_draw()
        return True

    def _chart_pointer_left(self, _widget: Gtk.DrawingArea, _event: Gdk.EventCrossing) -> bool:
        self.hover_sample = None
        self.hover_position = None
        self.chart.queue_draw()
        return False

    def _draw_chart(self, _widget: Gtk.DrawingArea, context: cairo.Context) -> bool:
        allocation = self.chart.get_allocation()
        width = allocation.width
        height = allocation.height
        context.set_source_rgb(0.047, 0.051, 0.063)
        context.paint()

        left, right, top, bottom = 48.0, 16.0, 16.0, 30.0
        plot_width = max(1.0, width - left - right)
        plot_height = max(1.0, height - top - bottom)
        context.select_font_face("JetBrainsMono Nerd Font", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        context.set_font_size(10)
        context.set_line_width(1)

        for percent in (0, 25, 50, 75, 100):
            y = top + plot_height * (100 - percent) / 100
            context.set_source_rgb(0.18, 0.19, 0.21)
            context.move_to(left, y)
            context.line_to(width - right, y)
            context.stroke()
            context.set_source_rgb(0.52, 0.53, 0.55)
            context.move_to(4, y + 3)
            context.show_text(f"{percent:>3}%")

        now = int(time_now())
        if self.period == "date":
            start, day_end = day_bounds(self.selected_day)
            end = day_end if start > now else min(day_end, now)
        else:
            start = period_start(self.period, now)
            end = now
        tick_count = 4
        for index in range(tick_count):
            fraction = index / (tick_count - 1)
            timestamp = start + (end - start) * fraction
            x = left + plot_width * fraction
            context.set_source_rgb(0.18, 0.19, 0.21)
            context.move_to(x, top)
            context.line_to(x, top + plot_height)
            context.stroke()
            tick_time = dt.datetime.fromtimestamp(timestamp)
            date_format = (
                "%H:%M"
                if self.period in ("day", "date")
                else "%d %b" if self.period != "year" else "%b"
            )
            label = tick_time.strftime(date_format)
            context.set_source_rgb(0.52, 0.53, 0.55)
            context.move_to(max(left, min(width - right - 46, x - 18)), height - 7)
            context.show_text(label)

        samples = self.graph_samples
        if not samples:
            context.set_source_rgb(0.56, 0.56, 0.56)
            context.set_font_size(12)
            context.move_to(left + 18, top + plot_height / 2)
            context.show_text("Battery history will appear after sampling starts")
            return False

        period_seconds = max(1, end - start)
        segment: list[tuple[float, float, str]] = []
        previous_timestamp: int | None = None
        previous_status: str | None = None
        for sample in samples:
            timestamp = int(sample["timestamp"])
            percent = float(sample["percent"])
            x = left + plot_width * (timestamp - start) / period_seconds
            y = top + plot_height * (100 - percent) / 100
            status = str(sample["status"]).lower()

            # The long views are downsampled and naturally have much larger
            # gaps between stored points. Keep those points connected so the
            # trend remains readable at week, month, and year scales.
            long_range = self.period not in ("day", "date")
            gap = (
                not long_range
                and previous_timestamp is not None
                and timestamp - previous_timestamp > 180
            )
            status_change = not long_range and previous_status is not None and status != previous_status
            if segment and (gap or status_change):
                draw_smooth_segment(context, segment, COLORS)
                segment = []
            segment.append((x, y, status))
            previous_timestamp = timestamp
            previous_status = status
        if segment:
            draw_smooth_segment(context, segment, COLORS)

        if self.hover_sample is not None and self.hover_position is not None:
            point_x, point_y = self.hover_position
            label = f"{float(self.hover_sample['percent']):.1f}%"
            context.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            context.set_font_size(12)
            text_extents = context.text_extents(label)
            box_width = text_extents.width + 14
            box_height = 25
            box_x = min(max(4, point_x + 10), width - box_width - 4)
            box_y = max(4, point_y - box_height - 8)
            context.set_source_rgba(0.04, 0.05, 0.07, 0.96)
            context.rectangle(box_x, box_y, box_width, box_height)
            context.fill()
            context.set_source_rgb(0.94, 0.95, 0.97)
            context.move_to(box_x + 7, box_y + 17)
            context.show_text(label)
        return False


def draw_smooth_segment(
    context: cairo.Context,
    points: list[tuple[float, float, str]],
    colors: dict[str, tuple[float, float, float]],
) -> None:
    if not points:
        return

    status = points[0][2]
    color = colors.get(status, colors["default"])
    context.set_source_rgb(*color)
    context.set_line_width(2.2)
    context.set_line_join(cairo.LINE_JOIN_ROUND)
    context.set_line_cap(cairo.LINE_CAP_ROUND)

    if len(points) == 1:
        x, y, _status = points[0]
        context.move_to(x, y)
        context.rel_line_to(0.01, 0)
        context.stroke()
        context.arc(x, y, 3.5, 0, 2 * 3.141592653589793)
        context.fill()
        return

    context.move_to(points[0][0], points[0][1])
    for index in range(1, len(points)):
        previous = points[index - 1]
        current = points[index]
        control_distance = (current[0] - previous[0]) * 0.5
        context.curve_to(
            previous[0] + control_distance,
            previous[1],
            current[0] - control_distance,
            current[1],
            current[0],
            current[1],
        )
    context.stroke()

    context.set_source_rgb(*color)
    for x, y, _status in points:
        context.arc(x, y, 3.5, 0, 2 * 3.141592653589793)
        context.fill()


def time_now() -> float:
    return time.time()


def main() -> int:
    _apply_style()
    window = BatteryHistoryWindow()
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
