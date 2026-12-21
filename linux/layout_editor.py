"""GTK 4 editor for the shared display coordinate space."""
import gi
import threading
from pathlib import Path
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib
import layout_config


def topology(entries):
    return sorted((item["device"], item["id"], item["native_x"], item["native_y"],
                   item["width"], item["height"]) for item in entries)


def open_editor(parent, local, remote, path, saved):
    defaults = layout_config.default_layout(local, remote)
    try:
        previous = layout_config.load(path)
        entries = previous if topology(previous) == topology(defaults) else defaults
    except (OSError, ValueError):
        entries = defaults
    window = Gtk.Window(title="ScreenWeave — Ekran düzeni", transient_for=parent, modal=True)
    window.set_default_size(760, 680)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    for setter in (outer.set_margin_top, outer.set_margin_bottom, outer.set_margin_start, outer.set_margin_end):
        setter(18)
    window.set_child(outer)
    outer.append(Gtk.Label(label="Ekranları fiziksel yerleşime göre sürükleyin veya X/Y konumlarını girin. Komşu kenarlar birbirine tutunur.", wrap=True, xalign=0))
    drawing = Gtk.DrawingArea(content_width=650, content_height=260)
    drawing.set_vexpand(True)
    outer.append(drawing)
    outer.append(Gtk.Label(label="Mavi: Linux · Turuncu: Windows · Numaralar aşağıdaki ekran sırasına karşılık gelir", wrap=True, xalign=0))
    scroll = Gtk.ScrolledWindow(vexpand=True, min_content_height=130)
    outer.append(scroll)
    grid = Gtk.Grid(column_spacing=12, row_spacing=8)
    scroll.set_child(grid)
    for col, name in enumerate(("Ekran", "Boyut", "X", "Y")):
        grid.attach(Gtk.Label(label=name, xalign=0), col, 0, 1, 1)
    controls = []
    for index, item in enumerate(entries, 1):
        grid.attach(Gtk.Label(label=str(index) + " · " + item["device"] + " · " + item["id"], xalign=0), 0, index, 1, 1)
        grid.attach(Gtk.Label(label="{} × {}".format(item["width"], item["height"]), xalign=0), 1, index, 1, 1)
        x = Gtk.SpinButton.new_with_range(-100000, 100000, 1)
        y = Gtk.SpinButton.new_with_range(-100000, 100000, 1)
        x.set_value(item["x"]); y.set_value(item["y"])
        grid.attach(x, 2, index, 1, 1); grid.attach(y, 3, index, 1, 1)
        controls.append((item, x, y))
        x.connect("value-changed", lambda _spin: drawing.queue_draw())
        y.connect("value-changed", lambda _spin: drawing.queue_draw())

    def current_entries():
        return [dict(item, x=x.get_value_as_int(), y=y.get_value_as_int()) for item, x, y in controls]

    drag_state = {"index": None, "view": None, "origin": None}

    def draw(_area, cr, width, height):
        current = current_entries()
        scale, ox, oy = drag_state["view"] or layout_config.viewport(current, width, height)
        cr.set_source_rgb(0.10, 0.12, 0.16)
        cr.paint()
        for index, item in enumerate(current):
            x, y = item["x"] * scale + ox, item["y"] * scale + oy
            w, h = item["width"] * scale, item["height"] * scale
            cr.set_source_rgb(*( (0.20, 0.49, 0.84) if item["device"] == "linux" else (0.91, 0.53, 0.20) ))
            cr.rectangle(x, y, w, h)
            cr.fill_preserve()
            cr.set_line_width(2 if drag_state["index"] == index else 1)
            cr.set_source_rgb(0.92, 0.94, 0.98)
            cr.stroke()
            cr.set_source_rgb(1, 1, 1)
            cr.select_font_face("Sans")
            cr.set_font_size(max(10, min(20, h * 0.25)))
            cr.move_to(x + 6, y + min(h - 3, 22))
            cr.show_text(str(index + 1))

    drawing.set_draw_func(draw)
    gesture = Gtk.GestureDrag.new()

    def drag_begin(_gesture, x, y):
        current = current_entries()
        view = layout_config.viewport(current, drawing.get_width(), drawing.get_height())
        scale, ox, oy = view
        for index in range(len(current) - 1, -1, -1):
            item = current[index]
            if (item["x"] * scale + ox <= x <= (item["x"] + item["width"]) * scale + ox and
                    item["y"] * scale + oy <= y <= (item["y"] + item["height"]) * scale + oy):
                drag_state.update(index=index, view=view, origin=(item["x"], item["y"]))
                drawing.queue_draw()
                return

    def drag_update(_gesture, dx, dy):
        index = drag_state["index"]
        if index is None:
            return
        scale = drag_state["view"][0]
        origin = drag_state["origin"]
        x, y = layout_config.snap_position(current_entries(), index,
                                            origin[0] + dx / scale, origin[1] + dy / scale,
                                            12 / scale)
        controls[index][1].set_value(x)
        controls[index][2].set_value(y)

    def drag_end(_gesture, _dx, _dy):
        drag_state.update(index=None, view=None, origin=None)
        drawing.queue_draw()

    gesture.connect("drag-begin", drag_begin)
    gesture.connect("drag-update", drag_update)
    gesture.connect("drag-end", drag_end)
    drawing.add_controller(gesture)
    status = Gtk.Label(wrap=True, xalign=0)
    outer.append(status)
    buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    outer.append(buttons)
    button = Gtk.Button(label="Düzeni kaydet")
    sync = Gtk.Button(label="Kaydet ve Windows'a gönder")
    buttons.append(button)
    buttons.append(sync)
    alive = [True]

    def closed(*_args):
        alive[0] = False
        return False

    window.connect("close-request", closed)

    def save(_button):
        new_entries = current_entries()
        try:
            layout_config.save(path, new_entries)
        except (OSError, ValueError) as error:
            status.set_text(str(error))
            return
        saved(new_entries)
        window.close()

    button.connect("clicked", save)

    def save_and_send(_button):
        new_entries = current_entries()
        try:
            layout_config.save(path, new_entries)
        except (OSError, ValueError) as error:
            status.set_text(str(error))
            return
        button.set_sensitive(False)
        sync.set_sensitive(False)
        drawing.set_sensitive(False)
        scroll.set_sensitive(False)
        status.set_text("Windows'a gönderiliyor…")

        def work():
            try:
                from layout_sync import send_to_windows
                send_to_windows(Path.home() / ".local/share/ekran-karart/pair.txt", new_entries)
                error = None
            except Exception as exc:
                error = str(exc)

            def finish():
                if not alive[0]:
                    return GLib.SOURCE_REMOVE
                button.set_sensitive(True)
                sync.set_sensitive(True)
                drawing.set_sensitive(True)
                scroll.set_sensitive(True)
                if error:
                    status.set_text("Yerel kayıt yapıldı; gönderilemedi: " + error)
                else:
                    saved(new_entries)
                    window.close()
                return GLib.SOURCE_REMOVE
            GLib.idle_add(finish)

        threading.Thread(target=work, daemon=True).start()

    sync.connect("clicked", save_and_send)
    window.present()
