from copy import deepcopy
from pathlib import Path
import time
import os
import psutil
from uuid import uuid4
from datetime import datetime
from .portable import LocalServer
from .comfy import options as server_options

from PySide6.QtCore import QFileSystemWatcher, Qt, QTimer, Slot
from PySide6.QtGui import QKeySequence, QShortcut, QColor, QPixmap, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QTabBar,
    QSplitter,
    QMenu,
    QFileDialog,
    QLineEdit,
    QComboBox,
    QListWidget,
    QListWidgetItem,
    QButtonGroup,
    QProgressBar,
    QStackedWidget,
    QSizePolicy,
    QInputDialog,
    QWidget,
)

from . import design as d, studio, audit
from .regions import AREAS
from . import semantic
from . import __version__, projects
from .design import tr, label, button, row, panel, combo, scroll, icon, INK
from .catalog import HOME, CATALOG, location
from .canvas import Canvas, Histogram
from .dialogs import Models, Output, ask, report
from .effects import palette, recommend
from .files import EXT, details, read_image, load_json, write_json
from .hardware import adapters, preferred, usage
from .inspector import Inspector, GROUPS, TOOLS
from .jobs import Job, batch
from .pipeline import Pipeline, PROFILES


class Resources(Job):
    def __init__(self):
        super().__init__(lambda _: usage())


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.config = HOME / "settings.json"
        self.settings = {}
        if self.config.is_file():
            try:
                data = load_json(self.config)
                if isinstance(data, dict):
                    self.settings = data
            except Exception:
                pass
        if self.settings.get("device") not in ("auto", "gpu", "cpu"):
            self.settings["device"] = "auto"
        if not isinstance(self.settings.get("recent"), list):
            self.settings["recent"] = []
        self.settings["recent"] = [p for p in self.settings["recent"] if isinstance(p, str)][:10]
        d.EN = self.settings.get("en", False)
        d.theme(self.settings.get("light", False))
        for group in ("recent_tools", "favorites"):
            items = self.settings.get(group, [])
            self.settings[group] = (
                list(dict.fromkeys(k for k in items if isinstance(k, str) and k in TOOLS))
                if isinstance(items, list)
                else []
            )
        if not isinstance(self.settings.get("fold"), list):
            self.settings["fold"] = []
        self.setWindowTitle(f"PixForge {__version__}")
        self.setWindowIcon(icon("logo"))
        self.setAcceptDrops(True)
        self.resize(
            min(1480, self.screen().availableGeometry().width() - 48),
            min(940, self.screen().availableGeometry().height() - 65),
        )
        self.setMinimumSize(800, 527)
        self.pipe = Pipeline(self.settings.get("device", "auto"))
        self.recovery = HOME / f"recovery-{os.getpid()}-{uuid4().hex}.pixforge"
        self.recovered = None
        self.server = LocalServer()
        self.paths = []
        self.individual = {}
        self.drafts = {}
        self.tab_cache = projects.TabCache()
        self.source_stat = None
        self.dependencies_watcher = QFileSystemWatcher(self)
        self.dependencies_watcher.fileChanged.connect(self.render_inputs_changed)
        self.variants = []
        self.separate = False
        self.snapshot = None
        self.draft_timer = QTimer(self)
        self.draft_timer.setSingleShot(True)
        self.draft_timer.timeout.connect(lambda: self.checkpoint(True))
        self.steps, self.redo_steps = [], []
        self.source = self.original = self.result = None
        self.preview = self.pin = None
        self.edit_index = None
        self.op = "up"
        self.worker = self.meter = self.retry = None
        self.full = False
        self.dirty = False
        self.changed_fields = False
        self.project = None
        self.last_out = {}
        self.shortcuts = []
        self.live = QTimer(self)
        self.live.setSingleShot(True)
        self.live.timeout.connect(self.live_preview)
        for key, fn in [
            ("Ctrl+Tab", lambda: self.switch_tab(1)),
            ("Ctrl+Shift+Tab", lambda: self.switch_tab(-1)),
            ("F6", self.toggle_sides),
            ("F7", self.next_variant),
            ("F8", self.compare_models),
            *((f"Alt+{i+1}", lambda i=i: self.quick_open(i)) for i in range(9)),
            ("Ctrl+O", self.pick),
            ("Ctrl+Shift+O", self.folder),
            ("Ctrl+S", self.save_project),
            ("Ctrl+E", self.export),
            ("Ctrl+Z", self.undo),
            ("Ctrl+Y", self.redo),
            ("Ctrl+Shift+Z", self.redo),
            ("F11", self.fullscreen),
            ("Ctrl+Return", lambda: self.process(True)),
            ("Ctrl+P", lambda: self.process(False)),
            ("Ctrl+0", lambda: self.canvas.fit()),
            ("Ctrl+1", lambda: self.canvas.zoom()),
            ("Esc", self.escape),
        ]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda func=fn: self.safe(func))
            self.shortcuts.append(shortcut)
        self.build()
        self.resourceTimer = QTimer(self)
        self.resourceTimer.timeout.connect(self.poll_resources)
        self.resourceTimer.start(4000)
        self.poll_resources()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.elapsed)
        self.clock.start(300)
        if self.recoveries():
            self.msg(
                tr(
                    "Kurtarılabilir çalışma bulundu. Dosya menüsünden açabilirsin.|Recovery available in the file menu."
                )
            )

    def safe(self, fn):
        if not self.worker:
            fn()
        elif fn == self.escape:
            self.cancel()

    def build(self):
        self.shell, root = panel(role="base", gap=1)
        self.setCentralWidget(self.shell)
        self.header, top = panel(False, "header", 10, 7)
        root.addWidget(self.header)
        brand = label("PixForge", "brand")
        mark = label("")
        mark.setPixmap(icon("logo").pixmap(32, 32))
        top.addWidget(mark)
        top.addWidget(brand)
        top.addSpacing(11)
        self.openb = button("Aç|Open", self.pick, "open", tip="Ctrl+O")
        top.addWidget(self.openb)
        self.menu = button(symbol="menu", role="ghost", tip="Dosya ve projeler|Files and projects")
        top.addWidget(self.menu)
        self.file_menu()
        self.profiles = button("Profiller|Profiles", symbol="depth", role="ghost")
        self.profile_menu()
        top.addWidget(self.profiles)
        top.addStretch()
        self.undob = button("", self.undo, "undo", "ghost", "Geri al · Ctrl+Z|Undo · Ctrl+Z")
        self.redob = button("", self.redo, "redo", "ghost", "Yinele · Ctrl+Y|Redo · Ctrl+Y")
        self.modelb = button("Modeller|Models", self.models, "model", "ghost")
        self.exb = button("Dışa aktar|Export", self.export, "export", "primary", "Ctrl+E")
        self.exb.setMinimumHeight(35)
        for b in [
            self.undob,
            self.redob,
            self.modelb,
            button("TR" if d.EN else "EN", self.language, role="ghost"),
            button("", self.theme, "moon" if d.LIGHT else "sun", "ghost", "Temayı değiştir|Switch theme"),
            self.exb,
        ]:
            top.addWidget(b)
        self.body = body = QSplitter(Qt.Horizontal)
        body.setChildrenCollapsible(False)
        body.setHandleWidth(4)
        root.addWidget(self.body, 1)
        self.left, rail = panel(role="pane", margin=10)
        self.left.setMinimumWidth(178)
        self.left.setMaximumWidth(355)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Araç veya ayar ara|Tools or settings"))
        rail.addWidget(self.search)
        self.quick = button("Hızlı erişim|Quick access", symbol="pin", role="ghost")
        rail.addWidget(self.quick)
        self.quick_menu()
        inner, l = panel(gap=2)
        self.tools = {}
        self.toolGroup = QButtonGroup(self.left)
        self.cats = []
        for group, items in GROUPS.items():
            head = button(tr(group), lambda g=group: self.fold(g), role="category")
            head.setProperty("groupname", group)
            self.cats.append((head, items))
            l.addWidget(head)
            for key, title in items.items():
                b = button("  " + tr(title), lambda k=key: self.use_tool(k), key, "tool")
                b.setCheckable(True)
                b.setToolTip(
                    tr(title)
                    + "  ·  "
                    + tr("Sağ tık ile favorilere ekle veya çıkar|Right-click to toggle favorite")
                )
                b.setContextMenuPolicy(Qt.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda _, k=key: self.favorite(k))
                b.setMinimumHeight(33)
                self.toolGroup.addButton(b)
                self.tools[key] = b
                l.addWidget(b)
        l.addStretch(1)
        rail.addWidget(scroll(inner), 1)
        self.search.textChanged.connect(self.search_tools)
        self.search_tools("")
        self.device = combo(
            {"auto": "Otomatik · GPU|Auto · GPU", "gpu": "GPU · DirectML", "cpu": "CPU"},
            self.pipe.engine.device,
        )
        self.device.setMinimumWidth(140)
        self.device.setToolTip(adapters().get(preferred(), ("CPU",))[0])
        self.device.currentIndexChanged.connect(self.device_changed)
        rail.addWidget(self.device)
        body.addWidget(self.left)
        center, mid = panel(role="stage", gap=0)
        body.addWidget(center)
        self.docs = QTabBar()
        self.docs.setDocumentMode(True)
        self.docs.setExpanding(False)
        self.docs.setElideMode(Qt.ElideMiddle)
        self.docs.setUsesScrollButtons(True)
        self.docs.currentChanged.connect(self.filelist_changed)
        mid.addWidget(self.docs)
        self.viewbar, v = panel(False, "pane", 6, 4)
        self.view = combo(
            {
                "after": "Sonuç|Result",
                "before": "Önce|Before",
                "split": "Sürgü|Split",
                "side": "Yan yana|Side by side",
            }
        )
        self.view.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.view.setFixedWidth(120)
        self.view.currentIndexChanged.connect(self.change_view)
        self.pinb = button(
            "",
            self.pin_result,
            "pin",
            "ghost",
            "Sonucu A olarak sabitle veya bırak|Pin or release this result as A",
        )
        self.pinb.setCheckable(True)
        self.pinb.setContextMenuPolicy(Qt.CustomContextMenu)
        self.pinb.customContextMenuRequested.connect(self.variant_menu)
        self.pinb.setToolTip(
            tr(
                "A olarak sabitle · Sağ tık geçmiş sonuçlar · F7 geçiş|Pin A · Right-click for results · F7 cycles"
            )
        )
        self.scale = button("100%", lambda: self.canvas.zoom(), role="ghost", tip="1:1 · Ctrl+1")
        self.scale.setMinimumWidth(62)
        for w in [
            self.view,
            self.pinb,
            button("Karşılaştır|Compare", self.compare_models, role="ghost", tip="F8 · 2–4"),
            None,
            button("", lambda: self.canvas.zoom(0.8), "minus", "ghost", "Uzaklaş|Zoom out"),
            self.scale,
            button("", lambda: self.canvas.zoom(1.25), "add", "ghost", "Yaklaş|Zoom in"),
            button("", lambda: self.canvas.fit(), "fit", "ghost", "Sığdır · Ctrl+0|Fit · Ctrl+0"),
            button("", self.fullscreen, "full", "ghost", "Tam ekran · F11|Full screen · F11"),
        ]:
            v.addWidget(w) if w else v.addStretch()
        mid.addWidget(self.viewbar)
        self.canvas = Canvas()
        self.canvas.zoomed.connect(self.scale.setText)
        self.canvas.inspected.connect(self.pixel)
        self.canvas.painted.connect(self.fields_changed)
        self.canvas.openFiles.connect(self.pick)
        mid.addWidget(self.canvas, 1)
        self.meta, m = panel(False, "pane", 6)
        self.sizes = label("", "muted")
        self.pixel_value = label("", "muted")
        self.sizes.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        m.addWidget(self.sizes, 1)
        m.addWidget(self.pixel_value)
        m.addWidget(button("", self.pick, "add", "ghost", "Görsel ekle|Add images"))
        m.addWidget(button("", self.inspect, "info", "ghost", "Dosya bilgisi|File info"))
        mid.addWidget(self.meta)
        self.tray, l = panel(role="pane", margin=8, gap=4)
        self.filelist = QListWidget()
        self.filelist.setMaximumHeight(80)
        self.filelist.setMinimumHeight(50)
        self.filelist.currentRowChanged.connect(self.select_row)
        self.filelist.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.count = label("", "strong")
        self.retryb = button("Yeniden dene|Retry", self.retry_failed, "redo", "ghost")
        l.addWidget(
            row(
                self.count,
                None,
                self.retryb,
                button("", self.folder, "open", "ghost", "Klasör ekle|Add folder"),
                button("", self.pick, "add", "ghost", "Ekle|Add"),
                button("", self.drop_selected, "minus", "ghost", "Listeden çıkar|Remove from queue"),
            )
        )
        l.addWidget(self.filelist)
        mid.addWidget(self.tray)
        self.right, side = panel(role="pane", gap=4)
        self.right.setMinimumWidth(278)
        self.right.setMaximumWidth(540)
        nav, n = panel(False, margin=7, gap=3)
        self.tabs = QButtonGroup(nav)
        for i, t in enumerate(("Araç|Tool", "Katmanlar|Layers", "Analiz|Inspect")):
            b = button(t, lambda k=i: self.tab(k), role="ghost")
            b.setCheckable(True)
            self.tabs.addButton(b, i)
            n.addWidget(b)
        side.addWidget(nav)
        self.stack = QStackedWidget()
        side.addWidget(self.stack, 1)
        self.formwrap = scroll(QWidget())
        self.stack.addWidget(self.formwrap)
        history, h = panel(margin=10)
        self.history = QListWidget()
        self.history.itemDoubleClicked.connect(self.rewind)
        self.history.currentRowChanged.connect(self.history_selection)
        h.addWidget(label("İşlem zinciri|Pipeline", "title"))
        h.addWidget(
            label(
                "Çift tıkla bir adıma dön. Dosya menüsünden ayrı zincir açabilirsin.|Double-click to rewind. For separate pipelines use the file menu.",
                "muted",
                True,
            )
        )
        h.addWidget(self.history, 1)
        self.step_info = label("", "muted", True)
        h.addWidget(self.step_info)
        self.copy_settings = button("Ayarları araca kopyala|Reuse tool settings", self.reuse_settings, "redo")
        h.addWidget(self.copy_settings)
        self.hist_actions = [
            button("↑", lambda: self.move_step(-1), tip="Yukarı|Move up"),
            button("↓", lambda: self.move_step(1), tip="Aşağı|Move down"),
            button("Kaldır|Remove", lambda: self.move_step(0)),
        ]
        h.addWidget(row(*self.hist_actions))
        self.layer_edit = button("Düzenle|Edit", self.edit_selected)
        self.layer_show = button("Gizle|Hide", lambda: self.change_layer("hidden"))
        self.layer_lock = button("Kilitle|Lock", lambda: self.change_layer("locked"))
        self.layer_export = button("Etki maskesi|Effect mask", lambda: studio.save_mask(self, True))
        h.addWidget(row(self.layer_edit, self.layer_show, self.layer_lock))
        h.addWidget(self.layer_export)
        h.addWidget(
            row(
                button("Sıfırla|Reset", lambda: self.rebuild([], self.steps + self.redo_steps), "undo"),
                button("Kaydet|Save", self.save_profile, "save"),
            )
        )
        self.stack.addWidget(history)
        analysis, a = panel(margin=12)
        self.hist = Histogram()
        a.addWidget(label("RGB histogramı|RGB histogram", "title"))
        a.addWidget(self.hist)
        self.quality = label("", "muted", True)
        a.addWidget(self.quality)
        a.addWidget(label("Renk paleti|Color palette", "section"))
        self.swatches, swatches = panel(gap=2)
        a.addWidget(self.swatches)
        a.addWidget(button("Dosya bilgisi|Metadata", self.inspect, "info"))
        a.addStretch()
        self.stack.addWidget(scroll(analysis))
        self.actions, act = panel(role="footer", margin=10)
        self.tryb = button("Önizle|Preview", lambda: self.process(False), tip="Ctrl+P")
        self.applyb = button("Uygula|Apply", lambda: self.process(True), "check", "primary", "Ctrl+Enter")
        self.applyb.setMinimumHeight(37)
        self.cancel_preview = button("Önizlemeyi bırak|Discard preview", self.discard, role="ghost")
        act.addWidget(self.cancel_preview)
        act.addWidget(row(self.tryb, self.applyb))
        side.addWidget(self.actions)
        body.addWidget(self.right)
        body.setStretchFactor(1, 1)
        body.setSizes([208, max(360, self.width() - 530), 310])
        self.busybar, busy = panel(False, "pane", 8)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.timer = label("")
        self.pauseb = button("", self.pause, "pause", "ghost", "Duraklat / sürdür|Pause / resume")
        busy.addWidget(self.progress, 1)
        busy.addWidget(self.timer)
        busy.addWidget(self.pauseb)
        busy.addWidget(button("", self.cancel, "stop", "ghost", "İptal|Cancel"))
        root.addWidget(self.busybar)
        self.busybar.hide()
        self.footer, foot = panel(False, "footer", 6)
        self.message = label(tr("Hazır · Yerel çalışma|Ready · Local processing"), "muted")
        self.message.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.usage = label("", "muted")
        foot.addWidget(self.message, 1)
        foot.addWidget(self.usage)
        root.addWidget(self.footer)
        self.form = None
        self.queue()
        self.choose(self.op, keep=True)
        self.display()
        self.buttons()

    def pixel(self, text):
        self.pixel_value.setText(text)

    def msg(self, text):
        self.message.setText(text)
        self.message.setToolTip(text)

    def recoveries(self):
        records = []
        for file in HOME.glob("recovery-*-*.pixforge"):
            pid = file.stem.split("-")[1]
            if not pid.isdigit() or psutil.pid_exists(int(pid)) or file.is_symlink():
                continue
            try:
                records.append((file.stat().st_mtime, file))
            except OSError:
                continue
        return sorted(records, reverse=True)

    def signature(self, path, steps):
        return projects.dependencies(path, steps, self.pipe.engine.device)

    def observe_render_inputs(self):
        if not self.source or not self.source_stat:
            return
        files = {self.source}
        for step in self.steps:
            files.update(step[field] for field in projects.PATH_FIELDS if step.get(field))
            for key in projects.stamp(step)["weights"]:
                try:
                    files.add(str(location(key)))
                except (KeyError, ValueError):
                    pass
        before = set(self.dependencies_watcher.files())
        if before - files:
            self.dependencies_watcher.removePaths(sorted(before - files))
        changed = [file for file in files - before if Path(file).is_file()]
        if changed:
            self.dependencies_watcher.addPaths(changed)

    def render_inputs_changed(self, _):
        if self.worker or not self.source:
            return
        if self.source_stat == self.signature(self.source, self.steps):
            self.observe_render_inputs()
            return
        self.source_stat = self.snapshot = self.preview = self.pin = None
        self.variants.clear()
        self.canvas.set_images(None, None)
        self.msg(tr("Girdiler değişti. Sonucu yeniden hesapla.|Inputs changed. Rebuild the render."))

    def require_fresh(self):
        if not self.source or not self.source_stat or self.signature(self.source, self.steps) != self.source_stat:
            self.source_stat = self.snapshot = self.preview = self.pin = None
            self.variants.clear()
            self.canvas.set_images(None, None)
            self.pipe.engine.reset()
            raise ValueError(tr(
                "Kaynak, maske, model veya aygıt değişti. Dosya menüsünden sonucu yeniden hesapla."
                "|Source, mask, model or device changed. Rebuild the render from the File menu."
            ))

    def require_fresh_for_worker(self):
        if not self.source_stat or self.signature(self.source, self.steps) != self.source_stat:
            raise ValueError("Kaynak, maske veya model değişti / Render inputs changed")

    def reload_render(self):
        if self.source and not self.worker:
            self.pipe.engine.reset()
            self.load_source(self.source, deepcopy(self.steps), saved={"redo": self.redo_steps})

    def preview_chain(self, step, index):
        chain = deepcopy(self.steps)
        if index is None:
            chain.append(step)
        else:
            chain[index] = step
        return chain

    def remember_document(self):
        if self.separate and self.source in self.paths:
            self.individual[self.source] = dict(
                steps=deepcopy(self.steps), redo=deepcopy(self.redo_steps), snapshot=self.snapshot,
                weights=projects.model_versions(self.steps), redo_weights=projects.model_versions(self.redo_steps),
            )

    def set_separate(self, on):
        self.remember_document()
        self.separate = on
        if on:
            self.remember_document()
        if self.source:
            self.dirty = True
            self.checkpoint()
        self.msg(
            tr("Sekmeler bağımsız.|Independent tabs.")
            if on
            else tr("Ortak zincir etkin.|Shared pipeline enabled.")
        )

    def state(self):
        self.remember_document()
        return dict(
            app=__version__,
            snapshot=self.snapshot,
            separate=self.separate,
            individual={
                str(i): self.individual[path] for i, path in enumerate(self.paths) if path in self.individual
            },
            weights=projects.model_versions(self.steps),
            redo_weights=projects.model_versions(self.redo_steps),
            version=1,
            steps=self.steps,
            redo=self.redo_steps,
            paths=self.paths,
            index=self.paths.index(self.source),
        )

    def checkpoint(self, draft=False):
        self.draft_timer.stop()
        pending = draft and (self.preview or self.changed_fields or self.canvas.strokes)
        if self.source in self.paths and (self.dirty or pending):
            try:
                data = self.state()
                if pending:
                    data["edit_index"] = self.edit_index
                    data["draft"] = self.form.step()
                    data["preview"] = bool(self.preview)
                    if self.preview and getattr(self, "preview_key", None):
                        data["preview_key"] = getattr(self, "preview_key", None)
                write_json(self.recovery, data)
            except (ValueError, OSError) as e:
                report(self, "Kurtarma kaydı yazılamadı|Recovery save failed", str(e))

    def clean_recovery(self, saved=False):
        self.draft_timer.stop()
        try:
            self.recovery.unlink(missing_ok=True)
            if saved and self.recovered:
                self.recovered.unlink(missing_ok=True)
        except OSError as e:
            self.msg(str(e))
        self.recovered = None

    def file_menu(self):
        if self.menu.menu():
            self.menu.menu().deleteLater()
        menu = QMenu(self.menu)

        def add(name, fn):
            menu.addAction(tr(name), fn)

        add("Klasör ekle    Ctrl+Shift+O|Add folder    Ctrl+Shift+O", self.folder)
        add("Projeyi aç…|Open project…", self.open_project)
        add("Sonucu yeniden hesapla|Rebuild render", self.reload_render)
        add("Projeyi kaydet…    Ctrl+S|Save project…    Ctrl+S", self.save_project)
        add("Taşınabilir paket kaydet…|Save portable package…", self.pack_project)
        add("16 bit PNG · kaynaktan boyutlandır…|16-bit PNG · resize source…", self.native_png)
        add("Alt klasörleri ekle…|Add recursively…", self.tree_folder)
        add("Benzer ve yinelenenler|Similar and duplicate images", self.similar)
        individual = menu.addAction(tr("Her görsel için ayrı zincir|Per-image pipelines"))
        individual.setCheckable(True)
        individual.setChecked(self.separate)
        individual.toggled.connect(self.set_separate)
        add("Kuyruğu temizle|Clear queue", self.clear)
        copies = self.recoveries()
        if copies:
            sub = menu.addMenu(tr("Otomatik kurtarma|Recover session"))
            for stamp, path in copies:
                action = sub.addAction(
                    datetime.fromtimestamp(stamp).strftime("%d.%m.%Y   %H:%M:%S") + "   " + path.stem[-6:]
                )
                action.triggered.connect(lambda checked=False, p=str(path): self.open_project(p))
        recent = [x for x in self.settings.get("recent", []) if Path(x).is_file()]
        if recent:
            menu.addSeparator()
            sub = menu.addMenu(tr("Son kullanılanlar|Recent"))
            for x in recent:
                a = sub.addAction(Path(x).name)
                a.setToolTip(x)
                a.triggered.connect(lambda checked=False, path=x: self.add_paths([path]))
        menu.addSeparator()
        add("İlk kurulum…|First-run setup…", self.first_run)
        add("Disk önbelleği sınırı…|Disk cache limit…", self.cache_limit)
        add("Tanılama raporu…|Diagnostics…", self.diagnostics)
        add("Başlangıç rehberi|Getting started", self.guide)
        add("Yan paneller   F6|Side panels   F6", self.toggle_sides)
        add("Kısayollar|Shortcuts", self.keys)
        self.menu.setMenu(menu)

    def first_run(self):
        from .setup import Setup

        Setup(self).exec()

    def cache_limit(self):
        size, ok = QInputDialog.getInt(
            self, "PixForge", tr("Disk önbelleği (MiB)|Disk cache (MiB)"),
            projects.cache_mb(self.settings), 0, 32768, 128,
        )
        if ok:
            self.settings["cache_mb"] = size
            self.save_settings()
            state = deepcopy(dict(paths=self.paths, steps=self.steps, redo=self.redo_steps,
                                  individual=self.individual))
            assets = set()

            def protect(path, _):
                assets.add(path)
                return path

            projects.map_paths(state, protect)
            try:
                used = projects.prune(size, assets)
                self.msg(tr("Render önbelleği: |Render cache: ") + f"{used / 2**20:.1f} / {size} MiB")
            except (OSError, ValueError) as exc:
                self.msg(str(exc))

    def diagnostics(self):
        from .hardware import adapters
        import platform
        import onnxruntime as ort

        path, _ = QFileDialog.getSaveFileName(self, tr("Tanılama|Diagnostics"), "PixForge-diagnostics.json", "JSON (*.json)")
        if path:
            write_json(path, dict(
                version=__version__, os=platform.system(), release=platform.release(),
                ram_mib=psutil.virtual_memory().total // 2**20, adapters=list(adapters().values()),
                available_providers=ort.get_available_providers(), requested_device=self.pipe.engine.device,
                setup_inference=self.settings.get("setup_inference"), backend=self.pipe.engine.backend,
                catalogue_models=[key for key in CATALOG if location(key).is_file()],
            ))

    def native_png(self):
        from .files import native_png, depth_bits
        from PySide6.QtWidgets import QInputDialog

        if not self.source or depth_bits(self.source) != 16 or Path(self.source).suffix.lower() != ".png":
            self.msg(tr("Önce 16 bit PNG aç.|Open a 16-bit PNG first."))
            return
        width, ok = QInputDialog.getInt(
            self,
            "PNG · 16 bit",
            tr(
                "Kaynak genişliği (px). Katmanlar ve EXIF dahil edilmez. ICC korunur.|Source width (px). Layers and EXIF excluded. ICC retained."
            ),
            self.original.width,
            1,
            65500,
        )
        if not ok:
            return
        folder = QFileDialog.getExistingDirectory(self, "16 bit PNG", str(Path(self.source).parent))
        if folder:
            self.start(
                lambda job: native_png(self.source, width, folder, job.tick), lambda f: self.msg(str(f))
            )

    def profile_menu(self):
        m = QMenu(self.profiles)
        m.setToolTipsVisible(True)
        for title, steps in PROFILES.items():
            a = m.addAction(tr(title))
            from .catalog import DESCRIPTIONS

            descriptions = [tr(DESCRIPTIONS[s.get("model", s.get("first", ""))])
                            for s in steps if s.get("model", s.get("first", "")) in DESCRIPTIONS]
            if descriptions:
                a.setToolTip("\n".join(descriptions))
            a.triggered.connect(lambda checked=False, s=steps: self.safe(lambda: self.apply_profile(s)))
        m.addSeparator()
        m.addAction(tr("Zinciri aç…|Open pipeline…"), self.load_profile)
        m.addAction(tr("Zinciri kaydet…|Save pipeline…"), self.save_profile)
        self.profiles.setMenu(m)

    def apply_profile(self, steps):
        if not self.source or self.worker:
            return
        from .model_store import download_many

        keys = tuple(dict.fromkeys(k for step in steps if (k := self.missing(step))))
        if not keys:
            self.rebuild(deepcopy(steps), [])
        elif ask(self, "PixForge", tr(
            "Profil için gereken modeller indirilsin mi?|Download the models required by this profile?"
        ) + "\\n" + ", ".join(CATALOG[k].label for k in keys)):
            self.start(lambda job: download_many(keys, job.tick),
                       lambda _: self.safe(lambda: self.apply_profile(steps)))

    def keys(self):
        report(
            self,
            "Kısayollar|Shortcuts",
            "\n\n".join(
                tr(s)
                for s in [
                    "Ctrl+O      Görsel aç|Ctrl+O      Open image",
                    "Ctrl+Shift+O      Klasör ekle|Ctrl+Shift+O      Add folder",
                    "Ctrl+P      Önizle|Ctrl+P      Preview",
                    "Ctrl+Enter      Zincire uygula|Ctrl+Enter      Apply to pipeline",
                    "Ctrl+Z / Ctrl+Y      Geri al / yinele|Ctrl+Z / Ctrl+Y      Undo / redo",
                    "Ctrl+0 / Ctrl+1      Sığdır / gerçek boyut|Ctrl+0 / Ctrl+1      Fit / actual size",
                    "F8      Kesitte karşılaştır|F8      Compare a crop",
                    "F11      Tam ekran|F11      Full screen",
                    "F6     Panelleri göster veya gizle|F6     Toggle panels",
                    "F7   Son önizlemeler arasında geçiş · iğneye sağ tıkla seç|F7   Cycle recent previews · right-click pin to choose",
                    "Ctrl+Tab / Ctrl+Shift+Tab     Sekme değiştir|Ctrl+Tab / Ctrl+Shift+Tab     Switch tab",
                    "Alt+1…9    Favoriler · sağ tıkla ata|Alt+1…9    Favorites · right-click to assign",
                    "Çift tık      1:1 veya sığdır. Sürgüye çift tık ortalar.|Double-click      Actual size or fit. Double-click divider to center.",
                    "Fırça      Sol ekler, sağ siler. Orta tuş taşır.|Brush      Left adds, right erases. Middle pans.",
                    "Ctrl+S      Proje kaydet|Ctrl+S      Save project",
                    "Ctrl+E      Dışa aktar|Ctrl+E      Export",
                    "Esc      Önizlemeyi bırak veya iptal et|Esc      Discard preview or cancel",
                    "İğne      A sonucunu sabitle, B için başka model dene.|Pin      Freeze result A, then try another model for B.",
                ]
            ),
        )

    def guide(self):
        report(
            self,
            "Başlangıç rehberi|Getting started",
            "\n\n".join(
                tr(s)
                for s in (
                    "01   Bir dosya sürükle. Akıllı analiz → İncele ile önerileri ve nedenlerini gör.|01   Drop an image. Use Smart analysis to see the recommendations and their reasons.",
                    "02   Önizle ve iğneye bas. Başka bir model seçip sürgüyle karşılaştır. Analiz sekmesi farkları ölçer.|02   Preview, then pin. Try a second model and compare with the slider. Inspect measures differences.",
                    "03   Maske aracında seçimi boya. Bölgesel karışım için korumak istediğin yerleri ayrı bir maske dosyasıyla kilitle.|03   Paint a selection in Mask. For regional blending protect areas with a separate mask file.",
                    "04   Uygula adımı zincire ekler. Varsayılan olarak tüm dosyalar zinciri paylaşır. Dosya menüsünden bağımsız sekmeleri açabilirsin.|04   Apply adds a step. All files share one pipeline by default. Enable per-image pipelines in the file menu.",
                    "05   Ctrl+S ile proje, Ctrl+E ile görsel kaydet. Taşımak için PixPack kullan. Ek modelleri yalnız ihtiyaç duyduğunda indir.|05   Ctrl+S saves the project, Ctrl+E exports the image. Use PixPack to move it. Download optional models as needed.",
                )
            ),
        )

    def toggle_sides(self):
        if not self.full:
            show = self.left.isHidden() or self.right.isHidden()
            for side in (self.left, self.right):
                side.setVisible(show)

    def switch_tab(self, delta):
        if len(self.paths) > 1:
            self.filelist.setCurrentRow((self.filelist.currentRow() + delta) % len(self.paths))

    def filelist_changed(self, i):
        if i >= 0 and not self.worker:
            self.filelist.setCurrentRow(i)

    def quick_menu(self):
        previous = self.quick.menu()
        menu = QMenu(self.quick)
        for name, key in (("Favoriler|Favorites", "favorites"), ("Son araçlar|Recent tools", "recent_tools")):
            menu.addSection(tr(name))
            for n, tool in enumerate(self.settings[key]):
                shortcut = f"    Alt+{n+1}" if key == "favorites" and n < 9 else ""
                menu.addAction(tr(TOOLS[tool]) + shortcut, lambda checked=False, k=tool: self.use_tool(k))
        menu.addSeparator()
        menu.addAction(
            tr("Seçili aracı ekle / çıkar|Toggle current favorite"), lambda: self.favorite(self.op)
        )
        menu.addAction(tr("Başlangıç rehberi|Getting started"), self.guide)
        self.quick.setMenu(menu)
        if previous:
            previous.deleteLater()

    def quick_open(self, i):
        if i < len(self.settings["favorites"]):
            self.use_tool(self.settings["favorites"][i])

    def use_tool(self, key):
        self.settings["recent_tools"] = [key] + [t for t in self.settings["recent_tools"] if t != key][:5]
        self.save_settings()
        self.quick_menu()
        self.choose(key)

    def favorite(self, key):
        seq = self.settings["favorites"]
        if key in seq:
            seq.remove(key)
        else:
            seq.append(key)
        self.quick_menu()
        self.save_settings()
        self.search_tools(self.search.text())
        self.msg(tr("Favoriler|Favorites") + "  ·  " + "  ·  ".join(tr(TOOLS[k]) for k in seq))

    def fold(self, group):
        seq = self.settings["fold"]
        if group in seq:
            seq.remove(group)
        else:
            seq.append(group)
        self.save_settings()
        self.search_tools(self.search.text())

    def search_tools(self, text):
        convert = lambda s: s.replace("İ", "i").casefold()
        needle = convert(text.strip())
        related = {
            "mask": "fırça brush hair saç alan point face skin cilt arka plan background hibrit hybrid remove object sil inpaint lama",
            "up": "scale pixel anime span swinir hedef boyut resolution",
            "adjust": "parlaklık brightness saturation gamma sıcaklık temperature pozlama exposure",
            "grade": "lut cube palette palet curve eğri seçici selective",
            "optics": "fringe aberration kromatik sapma",
            "light": "gölge ışık glare düşük sis pus dehaze relight çizik shadow leke",
            "repair": "denoise gürültü deblur jpeg blur",
            "pbr": "height normal roughness ao orm",
            "letters": "yazı tesseract sil replace",
            "comfy": "seed prompt üretken inpaint outpaint generative",
            "depth": "parallax derinlik",
            "alpha": "trim kırp şeffaflık",
        }
        for heading, items in self.cats:
            group = heading.property("groupname")
            folded = group in self.settings["fold"] and not needle
            heading.setText(("+   " if folded else "–   ") + tr(group).upper().replace("&", "&&"))
            for key, name in items.items():
                self.tools[key].setText(
                    ("• " if key in self.settings["favorites"] else "  ") + tr(name).replace("&", "&&")
                )
                self.tools[key].setVisible(
                    not folded and needle in convert(name + " " + group + " " + related.get(key, ""))
                )
            heading.setVisible(folded or any(not self.tools[k].isHidden() for k in items))

    def change_view(self):
        was_fit = self.canvas.factor == 1 and self.canvas.pan.isNull()
        scale = self.canvas.factor * self.canvas.base()
        self.canvas.mode = self.view.currentData()
        if was_fit:
            self.canvas.fit()
        else:
            self.canvas.factor = scale / self.canvas.base()
            self.canvas.update()

    def remember_variant(self):
        step, img = self.preview
        self.variants = [r for r in self.variants if r[0] != step]
        self.variants.insert(0, (deepcopy(step), img, (
            getattr(self, "preview_key", None), getattr(self, "preview_signature", None)
        )))
        while (
            len(self.variants) > 4 or sum(r[1].width * r[1].height * 4 for r in self.variants) > 128 * 2**20
        ):
            self.variants.pop()

    def compare_models(self):
        from .compare import compare

        compare(self)

    def variant_menu(self, pos):
        menu = QMenu(self.pinb)
        for i, (step, im, _) in enumerate(self.variants):
            k = step.get("model", step.get("first", step.get("task", "")))
            name = CATALOG[k].label if k in CATALOG else str(k)[:30]
            if step.get("op") == "comfy":
                name = str(step.get("seed", step["recipe"]))
            title = f"{i+1}   {tr(TOOLS[step['op']])}   {name}    {im.width} × {im.height}"
            menu.addAction(title, lambda checked=False, i=i: self.restore_variant(i))
        if self.variants:
            menu.addSeparator()
            menu.addAction(tr("Karşılaştırma listesini temizle|Clear comparison list"), self.variants.clear)
            menu.exec(self.pinb.mapToGlobal(pos))
        else:
            self.msg(tr("En fazla 4 önizleme saklanır · 128 MiB|Up to 4 previews · 128 MiB"))
        menu.deleteLater()

    def next_variant(self):
        if not self.variants:
            return
        i = next((i for i, r in enumerate(self.variants) if self.preview and r[1] is self.preview[1]), -1)
        self.restore_variant((i + 1) % len(self.variants))

    def restore_variant(self, i):
        step, out, (self.preview_key, self.preview_signature) = self.variants[i]
        self.require_fresh()
        if not self.preview_signature or self.preview_signature != self.signature(self.source, self.preview_chain(step, None)):
            self.variants.pop(i)
            self.msg(tr("Önizleme girdileri değişti.|Preview inputs changed."))
            return
        self.canvas.strokes = deepcopy(step.get("strokes", []))
        self.canvas.undone = []
        self.choose(step["op"], step, True)
        self.preview = deepcopy(step), out
        self.display(False)
        self.checkpoint(True)
        self.msg(tr("Önizleme|Preview") + f"   {i+1} / {len(self.variants)}")

    def pin_result(self):
        self.pin = self.shown() if self.pinb.isChecked() else None
        self.display(False)
        if self.pin:
            self.view.setCurrentIndex(2)
            self.msg(tr("A sabitlendi. Farklı bir ayarla önizle.|A pinned. Preview a different setting."))

    def shown(self):
        if self.source and not self.source_stat:
            return None
        return self.preview[1] if self.preview else self.result

    def display(self, fit=True):
        self.observe_render_inputs()
        im = self.shown()
        self.canvas.pinned = bool(self.pin)
        self.canvas.overlay = not self.preview
        self.pinb.setChecked(bool(self.pin))
        self.canvas.set_images(self.pin or self.original, im, fit)
        self.viewbar.setVisible(bool(im))
        self.meta.setVisible(bool(im) and not self.full)
        if im:
            self.docs.blockSignals(True)
            self.docs.setCurrentIndex(self.filelist.currentRow())
            self.docs.blockSignals(False)
            src = self.original
            try:
                size = f" · {Path(self.source).stat().st_size/1048576:.2f} MiB"
            except OSError:
                size = ""
            title = f"{src.width}×{src.height} → {im.width}×{im.height}  ·  {im.width/src.width:.2f}× {size}  ·  {Path(self.source).name}"
            if self.preview:
                title = tr("Önizleme  ·  |Preview  ·  ") + title
            self.sizes.setText(title)
            self.sizes.setToolTip(title)
        self.cancel_preview.setVisible(bool(self.preview))
        if self.stack.currentIndex() == 2:
            self.analyze()
        self.buttons()

    def buttons(self):
        valid = self.result is not None
        self.exb.setEnabled(valid)
        self.tryb.setEnabled(valid)
        self.applyb.setEnabled(valid)
        self.undob.setEnabled(bool(self.steps or self.preview) and valid)
        self.redob.setEnabled(bool(self.redo_steps) and valid)
        self.profiles.setEnabled(valid)
        self.retryb.setVisible(bool(self.retry))
        self.history.clear()
        self.history.addItem(tr("Özgün|Original"))
        for step in self.steps + self.redo_steps:
            name = step.get("layer_name") or tr(TOOLS[step["op"]])
            marker = ("○  " if step.get("hidden") else "") + ("◆  " if step.get("locked") else "")
            entry = QListWidgetItem(
                marker + name + (f"   {step['opacity']}%" if step.get("opacity", 100) < 100 else "")
            )
            entry.setToolTip(tr(TOOLS[step["op"]]))
            entry.setIcon(icon(step["op"]))
            if self.history.count() > len(self.steps):
                entry.setForeground(QColor(INK["sub"]))
            self.history.addItem(entry)
        self.history.setCurrentRow(len(self.steps))

    def history_selection(self, index):
        if not hasattr(self, "step_info"):
            return
        items = self.steps + self.redo_steps
        self.copy_settings.setEnabled(0 < index <= len(items))
        for b, enabled in zip(
            self.hist_actions,
            (1 < index <= len(self.steps), 0 < index < len(self.steps), 0 < index <= len(self.steps)),
        ):
            b.setEnabled(enabled)
        active = 0 < index <= len(self.steps)
        current = self.steps[index - 1] if active else {}
        locked = current.get("locked", False)
        self.layer_edit.setEnabled(active and not locked and not current.get("hidden"))
        self.layer_show.setEnabled(active and not locked)
        self.layer_show.setText(tr("Göster|Show" if current.get("hidden") else "Gizle|Hide"))
        self.layer_lock.setEnabled(active)
        self.layer_lock.setText(tr("Kilidi aç|Unlock" if locked else "Kilitle|Lock"))
        self.layer_export.setEnabled(
            active
            and not current.get("hidden")
            and (
                current.get("op") == "mask"
                or bool(
                    current.get("layer_file")
                    or current.get("guard_file")
                    or current.get("guard_face")
                    or "opacity" in current
                )
            )
        )
        for b, delta in zip(self.hist_actions, (-1, 1, 0)):
            if locked or (
                active
                and 0 < index + delta <= len(self.steps)
                and self.steps[index + delta - 1].get("locked")
            ):
                b.setEnabled(False)
        parts = []
        if 0 < index <= len(items):
            p = items[index - 1]
            for k in ("task", "method", "model", "source", "recipe", "mode", "ratio"):
                v = p.get(k)
                if v:
                    parts.append(CATALOG[v].label if v in CATALOG else str(v))
            if "scale" in p:
                parts.append(str(p["scale"]) + "×")
            if "strength" in p:
                parts.append(tr("Yoğunluk|Strength") + f" {p['strength']}%")
            if p.get("strokes"):
                parts.append(str(len(p["strokes"])) + tr(" çizgi| strokes"))
        self.step_info.setText("   ·   ".join(parts))

    def edit_selected(self):
        i = self.history.currentRow() - 1
        if not 0 <= i < len(self.steps) or self.steps[i].get("locked") or self.steps[i].get("hidden"):
            return
        self.reuse_settings()
        self.variants.clear()
        self.set_edit_index(i)
        self.msg(
            tr(
                "Uygula, seçili katmanı değiştirir. Yeni işlem için aracı yeniden seç.|Apply replaces this layer. Reselect a tool to append."
            )
        )

    def set_edit_index(self, i):
        self.edit_index = i
        self.applyb.setText(tr("Uygula|Apply") if i is None else tr("Güncelle|Update") + f" · {i+1}")

    def change_layer(self, key):
        i = self.history.currentRow() - 1
        if not 0 <= i < len(self.steps):
            return
        chain = deepcopy(self.steps)
        if key == "locked":
            chain[i][key] = not chain[i].get(key, False)
            self.steps = chain
            if self.edit_index == i:
                self.choose(self.op)
            self.dirty = True
            self.checkpoint()
            self.buttons()
            self.history.setCurrentRow(i + 1)
        elif not chain[i].get("locked"):
            chain[i]["hidden"] = not chain[i].get("hidden", False)
            self.rebuild(chain, [], i + 1)

    def move_step(self, delta):
        i = self.history.currentRow() - 1
        if 0 <= i < len(self.steps) and 0 <= i + delta < len(self.steps):
            chain = deepcopy(self.steps)
            if chain[i].get("locked") or chain[i + delta].get("locked"):
                return
            item = chain.pop(i)
            if delta:
                chain.insert(i + delta, item)
            self.rebuild(chain, [], i + delta + 1)

    def reuse_settings(self):
        i = self.history.currentRow()
        if i > 0:
            step = deepcopy((self.steps + self.redo_steps)[i - 1])
            self.choose(step["op"], step)
            if self.op == "mask":
                self.canvas.strokes = step.get("strokes", [])
                self.canvas.update()
            self.changed_fields = True
            self.msg(
                tr(
                    "Ayarlar kopyalandı. Uygula ile yeni adım eklenir.|Settings copied. Apply creates a new step."
                )
            )

    def tab(self, i):
        self.stack.setCurrentIndex(i)
        self.tabs.button(i).setChecked(True)
        self.actions.setVisible(i == 0)
        if i != 0:
            self.live.stop()
        self.canvas.brush = self.form.inputs["brush"].value() / 1000 if i == 0 and self.op == "mask" else 0
        self.canvas.update()
        if i == 2:
            self.analyze()

    def analyze(self):
        self.hist.image(self.shown())
        self.quality.setText(studio.summary(self.original, self.shown()) if self.shown() else "")
        box = self.swatches.layout()
        while box.count():
            box.takeAt(0).widget().deleteLater()
        if not self.shown():
            return
        for code in palette(self.shown()):
            b = button(
                code, lambda x=code: QApplication.clipboard().setText(x), role="tool", tip="Kopyala|Copy"
            )
            pix = QPixmap(20, 20)
            pix.fill(QColor(code))
            b.setIcon(QIcon(pix))
            box.addWidget(b)

    def choose(self, key, initial=None, keep=False):
        self.live.stop()
        if not keep and self.preview:
            self.discard()
        if not keep:
            if self.edit_index is not None:
                self.variants.clear()
            self.set_edit_index(None)
        self.op = key
        self.tools[key].setChecked(True)
        if not keep:
            self.canvas.strokes = []
            self.canvas.undone = []
            self.canvas.erase = False
            self.canvas.drag = ""
        if key == "mask":
            self.view.setCurrentIndex(0)
        if key == "comfy" and self.server.port:
            initial = {**(initial or {}), "port": self.server.port}
        self.form = Inspector(key, self.result, self.canvas, initial)
        self.form.start_server.connect(lambda: self.connect_comfy(True))
        self.form.query_server.connect(lambda: self.connect_comfy(False))
        self.form.stop_server.connect(self.stop_comfy)
        if key == "comfy":
            self.form.stop_button.setEnabled(bool(self.server.port))
            self.form.inputs["port"].setEnabled(not self.server.port)
        self.form.inspect_image.connect(lambda: studio.inspect(self))
        self.form.expand_analysis.connect(self.expand_analysis)
        self.form.save_mask.connect(lambda: studio.save_mask(self))
        self.form.edited.connect(self.fields_changed)
        self.form.show_models.connect(lambda k: self.models(k))
        self.formwrap.setWidget(self.form)
        self.changed_fields = False
        self.tab(0)

    def stop_comfy(self):
        if self.server.port:

            def done(_):
                self.pipe.managed_port = None
                self.form.inputs["port"].setEnabled(True)
                self.form.inputs["port"].setValue(8188)
                self.form.stop_button.setEnabled(False)
                self.msg(tr("PixForge sunucusu kapandı.|PixForge server closed."))

            self.start(lambda job: self.server.close(), done)

    def connect_comfy(self, launch):
        root = None
        if os.getenv("PIXFORGE_SAFE_MODE") == "1":
            raise ValueError(tr("Güvenli mod · üretken AI kapalı|Safe mode · generative AI disabled"))
        if launch and not self.server.port:
            root = QFileDialog.getExistingDirectory(
                self,
                tr(
                    "Güvendiğin ComfyUI_windows_portable klasörünü seç|Select a trusted ComfyUI_windows_portable folder"
                ),
                    self.settings.get("comfy_folder", str(Path.home())),
            )
            if not root:
                return
        port = self.form.inputs["port"].value()

        def run(job):
            try:
                self.pipe.engine.reset()
                actual = self.server.start(root, job.tick) if root else port
                return actual, server_options(actual)
            except Exception:
                if root:
                    self.server.close()
                raise

        def done(data):
            port, (version, checkpoints, upscalers) = data
            self.pipe.managed_port = self.server.port
            if root:
                self.settings["comfy_folder"] = root
                self.save_settings()
            self.form.inputs["port"].setValue(port)
            self.form.inputs["port"].setEnabled(not self.server.port)
            self.form.stop_button.setEnabled(bool(self.server.port))
            for key, names in (("checkpoint", checkpoints), ("upscaler", upscalers)):
                if not names:
                    continue
                w = self.form.inputs[key]
                value = w.currentText() if isinstance(w, QComboBox) else w.text()
                if isinstance(w, QComboBox):
                    w.clear()
                else:
                    box = d.Select()
                    box.setEditable(True)
                    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                    box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
                    self.form.groups[key].layout().replaceWidget(w, box)
                    w.deleteLater()
                    self.form.inputs[key] = w = box
                    w.currentTextChanged.connect(self.fields_changed)
                w.addItems(names)
                if value in names:
                    w.setCurrentText(value)
            self.msg(f"ComfyUI {version}  ·  127.0.0.1:{port}  ·  {len(checkpoints)} + {len(upscalers)}")

        self.start(run, done)

    def expand_analysis(self):
        steps = getattr(self.form, "proposed", [])
        if not steps or self.worker or not self.source:
            return
        if len(self.steps) + len(steps) > 128:
            raise ValueError("128")
        for step in steps:
            missing = self.missing(step)
            if missing:
                self.models(missing)
                return

        def run(job):
            chain = self.steps + steps
            self.require_fresh_for_worker()
            out, sig = projects.checked(
                self.source, chain, self.pipe.engine.device, lambda: self.pipe.run(self.result, steps, job.tick)
            )
            return out, projects.checkpoint_key(out, chain, sig, self.pipe.engine.used), sig

        def done(pair):
            self.result, self.snapshot, self.source_stat = pair
            self.variants.clear()
            self.drafts.pop(self.source, None)
            self.steps.extend(deepcopy(steps))
            self.redo_steps.clear()
            self.retry = self.preview = None
            self.dirty = True
            self.choose("smart")
            self.display()
            self.checkpoint()
            self.tab(1)

        self.start(run, done)

    def fields_changed(self):
        if self.preview:
            self.discard()
        self.changed_fields = True
        if self.op == "smart":
            self.form.explanation.clear()
            self.form.expand_button.hide()
            self.form.proposed = []
        if self.source:
            self.draft_timer.start(500)
        if self.op == "mask":
            self.undob.setEnabled(bool(self.steps or self.canvas.strokes))
            self.redob.setEnabled(bool(self.redo_steps or self.canvas.undone))
        if (
            self.result
            and self.op in ("adjust", "filter", "alpha")
            and self.result.width * self.result.height <= 2_500_000
        ):
            self.live.start(370)

    def live_preview(self):
        if self.worker or not self.result or QApplication.activeModalWidget():
            return
        if QApplication.mouseButtons():
            self.live.start(140)
            return
        self.safe(lambda: self.process(False, offer=False))

    def discard(self):
        self.live.stop()
        self.preview = None
        if self.source:
            if self.dirty or self.changed_fields:
                self.checkpoint(self.changed_fields)
            else:
                self.clean_recovery()
        self.msg(tr("Uygulanan sonuç gösteriliyor.|Showing applied result."))
        self.display(False)

    def theme(self):
        d.theme(not d.LIGHT)
        self.settings["light"] = d.LIGHT
        self.redraw()

    def language(self):
        d.EN = not d.EN
        self.settings["en"] = d.EN
        self.redraw()

    def redraw(self):
        fields, strokes = self.form.values(), self.canvas.strokes
        mode, changed = self.view.currentData(), self.changed_fields
        self.build()
        self.canvas.strokes = strokes
        self.choose(self.op, fields, True)
        self.set_edit_index(self.edit_index)
        self.changed_fields = changed
        self.view.setCurrentIndex(self.view.findData(mode))
        self.save_settings()

    def device_changed(self):
        engine = self.pipe.engine
        self.tab_cache.entries.clear()
        engine.reset()
        engine.device = self.device.currentData()
        if self.source and self.steps:
            self.canvas.set_images(None, None)
            self.preview = self.pin = None
            self.variants.clear()
            self.reload_render()
        elif self.source:
            self.source_stat = self.signature(self.source, self.steps)
        self.settings["device"] = engine.device
        self.save_settings()

    def models(self, key=None):
        self.pipe.engine.reset()
        self.tab_cache.entries.clear()
        manager = Models(self)
        if isinstance(key, str):
            manager.refresh(key)
        manager.exec()
        manager.deleteLater()
        self.choose(self.op, self.form.values(), True)

    def inspect(self):
        if self.source:
            report(self, "Dosya bilgisi|File info", details(self.source))

    def save_settings(self):
        try:
            write_json(self.config, self.settings)
        except OSError as e:
            self.msg(str(e))

    def recent(self, path):
        self.settings["recent"] = [path] + [p for p in self.settings.get("recent", []) if p != path][:9]
        self.save_settings()
        self.file_menu()

    def queue(self):
        self.filelist.blockSignals(True)
        self.filelist.clear()
        self.docs.blockSignals(True)
        while self.docs.count():
            self.docs.removeTab(self.docs.count() - 1)
        self.docs.setVisible(1 < len(self.paths) <= 150 and not self.full)
        for path in self.paths:
            if 1 < len(self.paths) <= 150:
                self.docs.setTabToolTip(self.docs.addTab(Path(path).name.replace("&", "&&")), path)
            item = QListWidgetItem(Path(path).name)
            item.setToolTip(path)
            self.filelist.addItem(item)
        if self.source in self.paths:
            self.filelist.setCurrentRow(self.paths.index(self.source))
        self.docs.setCurrentIndex(self.filelist.currentRow())
        self.docs.blockSignals(False)
        self.filelist.blockSignals(False)
        self.count.setText(tr("Kuyruk|Queue") + f"   {len(self.paths)}")
        self.tray.setVisible(len(self.paths) > 1 and not self.full)

    def pick(self):
        types = " ".join("*" + s for s in sorted(EXT))
        paths = QFileDialog.getOpenFileNames(self, tr("Görseller|Images"), "", f"PixForge ({types})")[0]
        self.add_paths(paths)

    def folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Klasör ekle|Add folder"))
        if path:
            self.add_paths([path])

    def tree_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Alt klasörlerle ekle|Include subfolders"))
        if not path:
            return

        def run(job):
            out = []
            for entry in Path(path).rglob("*"):
                if entry.suffix.lower() in EXT and entry.is_file() and not entry.is_symlink():
                    out.append(str(entry))
                    if len(out) > 50000:
                        raise ValueError("≤ 50 000")
                    job.tick(0, entry.name)
            return sorted(out)

        self.start(run, self.add_paths)

    def similar(self):
        self.start(
            lambda job: projects.duplicates(self.paths, job.tick),
            lambda pairs: report(
                self,
                "Aynı =  ·  Benzer ≈  ·  Okunamadı !|Exact =  ·  Similar ≈  ·  Unreadable !",
                "\n\n".join(f"{a}  {k}  {b}" for k, a, b in pairs) or tr("Eşleşme bulunamadı.|No matches."),
            ),
        )

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and not self.worker:
            e.acceptProposedAction()

    def dropEvent(self, e):
        if not self.worker:
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            self.add_paths(paths)

    def add_paths(self, paths):
        if not paths:
            return
        if len(paths) == 1 and Path(paths[0]).suffix.lower() in (".pixforge", ".pixpack"):
            self.open_project(paths[0])
            return
        valid = []
        for path in paths:
            p = Path(path)
            entries = sorted(p.iterdir()) if p.is_dir() else [p]
            valid.extend(str(x.absolute()) for x in entries if x.suffix.lower() in EXT and x.is_file())
        if not valid:
            self.msg(tr("Desteklenen görsel bulunamadı.|No supported image found."))
            return
        old_count = len(self.paths)
        self.paths = list(dict.fromkeys(self.paths + valid))
        if self.project and len(self.paths) != old_count:
            self.dirty = True
        self.retry = None
        self.queue()
        self.checkpoint()
        self.filelist.setCurrentRow(self.paths.index(valid[0]))
        if not self.source and not self.worker:
            self.select_row(self.filelist.currentRow())

    def drop_selected(self):
        i = self.filelist.currentRow()
        if i < 0:
            return
        if len(self.paths) == 1:
            self.clear()
            return
        self.tab_cache.entries.pop(self.paths[i], None)
        self.drafts.pop(self.paths[i], None)
        self.individual.pop(self.paths.pop(i), None)
        if self.project:
            self.dirty = True
        self.retry = None
        self.queue()
        self.checkpoint()
        if self.source not in self.paths:
            self.source = self.original = self.result = self.pin = self.preview = None
            self.display()
            self.filelist.setCurrentRow(min(i, len(self.paths) - 1))

    def clear(self):
        if not self.can_replace():
            return
        self.clean_recovery()
        self.individual.clear()
        self.variants.clear()
        self.drafts.clear()
        self.tab_cache.entries.clear()
        self.snapshot = None
        self.paths = []
        self.steps, self.redo_steps = [], []
        self.source = self.original = self.result = self.preview = self.pin = self.retry = self.project = None
        self.dirty = False
        self.pipe.engine.reset()
        self.queue()
        self.display()
        self.choose("up")

    def can_replace(self):
        return not (self.dirty or self.preview) or ask(
            self, "PixForge", "Kaydedilmemiş düzenlemeler kapatılsın mı?|Close unsaved edits?"
        )

    def select_row(self, i):
        if not self.worker and 0 <= i < len(self.paths):
            self.remember_document()
            if self.source in self.paths:
                if self.separate and self.source_stat:
                    self.tab_cache.store(self.source, self.steps, self.result, self.source_stat, self.pipe.engine.device)
                if self.changed_fields or self.preview or self.canvas.strokes:
                    self.drafts[self.source] = dict(
                        edit_index=self.edit_index,
                        draft=self.form.step(),
                        preview=bool(self.preview),
                        preview_key=getattr(self, "preview_key", None) if self.preview else None,
                    )
                else:
                    self.drafts.pop(self.source, None)
            saved = dict(self.individual.get(self.paths[i], {})) if self.separate else {}
            saved.update(self.drafts.get(self.paths[i], {}))
            self.load_source(
                self.paths[i], saved.get("steps", [] if self.separate else self.steps), saved=saved
            )

    def load_source(self, path, steps, project=None, saved=None, render=None, after=None):
        data = saved or {}
        draft = data.get("draft")
        index = data.get("edit_index") if draft else None
        if index is not None and (
            type(index) != int
            or not 0 <= index < len(steps)
            or steps[index]["op"] != draft["op"]
            or steps[index].get("locked")
        ):
            index = None

        def run(job):
            from .assets import adapt

            self.pipe.engine.reset()
            job.tick(0, Path(path).name)
            device = self.pipe.engine.device

            def read_and_render():
                original = read_image(path)
                actual = self.signature(path, steps)
                packed = data.get("render_inputs")
                cached = render if actual and actual == packed and not any(x["op"] == "comfy" for x in steps) else None
                if cached is None:
                    cached = projects.stored_render(data.get("snapshot"), path, steps, device)
                if cached is None and self.separate and not project:
                    cached = self.tab_cache.get(path, steps, device)
                return original, cached if cached is not None else self.pipe.run(original, adapt(path, steps), job.tick)

            (original, result), signature = projects.checked(path, steps, device, read_and_render)
            preview, preview_sig = None, None
            if draft and data.get("preview"):
                chain = list(steps)
                if index is None:
                    chain.append(draft)
                else:
                    chain[index] = draft
                try:
                    prior, preview_sig = projects.checked(
                        path, chain, device,
                        lambda: self.pipe.run(original, adapt(path, chain), job.tick),
                    ) if draft["op"] != "comfy" else (None, None)
                    if prior is not None:
                        preview = draft, prior
                except (OSError, ValueError, RuntimeError, MemoryError):
                    pass
            key = projects.checkpoint_key(result, steps, signature, self.pipe.engine.used)
            return original, result, preview, key, signature, preview_sig

        def done(value):
            self.original, self.result, self.preview, self.snapshot, self.source_stat, self.preview_signature = value
            self.variants.clear()
            self.source = path
            self.pin = None
            self.draft_timer.stop()
            if project:
                self.clean_recovery()
                self.drafts.clear()
                self.tab_cache.entries.clear()
                self.project, self.paths, redo, self.recovered = project
                self.separate = bool(data.get("separate"))
                self.individual = {self.paths[int(k)]: v for k, v in data.get("individual", {}).items()}
                self.steps, self.redo_steps = steps, redo
                self.dirty = bool(self.recovered)
                self.retry = None
                self.queue()
            elif self.separate:
                self.steps, self.redo_steps = deepcopy(steps), deepcopy(data.get("redo", []))
            self.recent(self.project or path)
            if draft:
                self.canvas.strokes = deepcopy(draft.get("strokes", []))
                self.canvas.undone = []
                self.choose(draft["op"], draft, True)
                self.set_edit_index(index)
                self.changed_fields = True
                self.preview_key = None
            else:
                self.choose(self.op)
            self.checkpoint(bool(draft))
            self.display()
            from .files import depth_bits

            high = depth_bits(path) > 8
            self.msg(
                f"{Path(path).name}   ·   {self.original.width} × {self.original.height}   ·   RGBA 8 bit"
                + (
                    tr(
                        " · Yüksek bit derinliği düzenlemede 8 bite iner.| · Editing reduces source precision to 8 bits."
                    )
                    if high
                    else ""
                )
            )

            if after:
                after()

        self.start(run, done)

    def read_steps(self, data):
        if data.get("version") != 1 or not isinstance(data.get("steps"), list) or len(data["steps"]) > 128:
            raise ValueError("PixForge · JSON v1 · ≤ 128")
        for step in data["steps"]:
            if not isinstance(step, dict) or step.get("op") not in TOOLS:
                raise ValueError(tr("Bilinmeyen işlem|Unknown step"))
            self.validate_step(step)
        if any(x["op"] == "comfy" for x in data["steps"]) and not self.allow_comfy():
            return None
        return data["steps"]

    @staticmethod
    def validate_step(step):
        from math import isfinite

        limits = {
            "candidate": (0, 2),
            "opacity": (0, 100),
            "layer_blur": (0, 60),
            "softness": (5, 100),
            "distance": (0, 100),
            "intensity": (0, 200),
            "seed": (0, 2147483647),
            "transition": (0, 96),
            "fill_strength": (5, 100),
            "border": (1, 45),
            "fidelity": (0, 100),
            "tile": (0, 256),
            "width": (1, 65500),
            "height": (1, 65500),
            "mix": (0, 100),
            "amount": (0, 100),
            "smooth_depth": (0, 40),
            "tolerance": (1, 85),
            "levels": (0, 32),
            "vertical": (-75, 75),
            "horizontal": (-75, 75),
            "azimuth": (0, 359),
            "pad": (0, 64),
            "grow": (-15, 15),
            "smooth": (1, 80),
            "blur": (1, 80),
            "feather": (0, 35),
            "strength": (0, 150),
            "gamma": (10, 300),
            "angle": (-180, 180),
            "scale": (2, 8),
            "ev": (-300, 300),
            "port": (1024, 65535),
            "x": (0, 75),
            "y": (0, 75),
        }
        limits.update({k: (0, 99) for k in ("left", "right", "top", "bottom")})
        for key, v in step.items():
            if key == "strokes":
                for erase, width, points in v:
                    if not 0.001 <= width <= 0.4 or any(
                        not (-100 <= x <= 100 and -100 <= y <= 100) for x, y in points
                    ):
                        raise ValueError("Brush")
            elif key in limits:
                lo, hi = limits[key]
                if type(v) is not int or not lo <= v <= hi:
                    raise ValueError(key)
            elif key in ("locked", "hidden") and type(v) != bool:
                raise ValueError(key)
            elif key == "layer_name" and (not isinstance(v, str) or len(v) > 180):
                raise ValueError(key)
            elif isinstance(v, str):
                if key in (
                    "bg",
                    "file",
                    "workflow",
                    "shield",
                    "reference",
                    "depthmap",
                    "lut",
                    "generation_mask",
                ) or key.endswith("_file"):
                    if v.startswith(("\\\\", "//")) or "://" in v:
                        raise ValueError("Yerel dosya gerekli / Local file required")
            elif not isinstance(v, (int, float)) or not isfinite(v) or abs(v) > 65500:
                raise ValueError(key)
        if step.get("op") == "mask" and step.get("source", "brush") not in (
            "brush",
            "file",
            "alpha",
            "portrait",
            "u2netp",
            "u2net",
            "biref",
            *semantic.LABELS,
            *AREAS,
        ):
            raise ValueError("Mask")
        if step.get("op") == "face" and step.get("method", "gentle") not in ("gentle", "gfpgan"):
            raise ValueError("Face")
        if (
            step.get("op") in ("up", "enhance")
            and step.get("model") in CATALOG
            and CATALOG[step["model"]].kind != "sr"
        ):
            raise ValueError("Model")
        if step.get("op") == "geometry" and step.get("ratio", "free") not in (
            "free",
            "1:1",
            "4:5",
            "3:2",
            "4:3",
            "16:9",
            "9:16",
            "21:9",
        ):
            raise ValueError("Aspect")
        if step.get("op") != "color" and step.get("strength", 0) > 100:
            raise ValueError("Strength")
        if step.get("op") == "up" and step.get("scale", 2) not in (2, 4, 8):
            raise ValueError("Scale")
        if step.get("tile", 0) not in (0, 64, 128, 192, 256):
            raise ValueError("Tile")

    def open_project(self, path=None):
        if not isinstance(path, str):
            path = QFileDialog.getOpenFileName(self, "PixForge", "", "PixForge (*.pixforge *.pixpack)")[0]
        if not path or not self.can_replace():
            return
        if Path(path).suffix.lower() == ".pixpack":
            self.start(
                lambda job: projects.unpack(path, job.tick), lambda pair: self.restore_data(path, *pair)
            )
        else:
            self.restore_data(path, load_json(path))

    def restore_data(self, path, data, render=None):
        paths = data["paths"]
        if (
            not isinstance(paths, list)
            or not paths
            or len(paths) > 50000
            or any(not isinstance(x, str) or Path(x).suffix.lower() not in EXT for x in paths)
        ):
            raise ValueError(tr("Proje kaynakları geçersiz.|Invalid project sources."))
        if any(x.startswith(("\\\\", "//")) or "://" in x for x in paths):
            raise ValueError(tr("Yerel dosya gerekli|Local file required"))
        steps = self.read_steps(data)
        if steps is None:
            return
        index = data.get("index", 0)
        if type(index) != int or not 0 <= index < len(paths) or len(set(paths)) != len(paths):
            raise ValueError("Index")
        redo = self.read_steps(dict(version=1, steps=data.get("redo", [])))
        if redo is None:
            return
        if len(steps) + len(redo) > 128:
            raise ValueError("128")
        recovery = next((p for _, p in self.recoveries() if str(p) == path), None)
        docs = data.get("individual", {})
        if not isinstance(docs, dict) or len(docs) > len(paths):
            raise ValueError("Project tabs")
        for k, state in docs.items():
            if not k.isdigit() or not 0 <= int(k) < len(paths):
                raise ValueError("Tab")
            stack = state["steps"] + state.get("redo", [])
            if self.read_steps(dict(version=1, steps=stack)) is None:
                return
        if data.get("draft"):
            if not recovery:
                data.pop("draft")
            elif self.read_steps(dict(version=1, steps=[data["draft"]])) is None:
                return
        if not Path(paths[index]).is_file():
            replacement = QFileDialog.getOpenFileName(
                self,
                tr("Eksik kaynağı bul|Locate missing source") + " · " + Path(paths[index]).name,
                str(Path(path).parent),
            )[0]
            if not replacement or Path(replacement).suffix.lower() not in EXT or replacement in paths:
                return
            paths[index] = replacement
            data.pop("snapshot", None)
            data.pop("render_inputs", None)
        changed = projects.changed_model_versions(dict(data, steps=steps, redo=redo))
        for state in docs.values():
            changed.update(projects.changed_model_versions(state))
        if changed:
            report(self, "Model sürümü|Model version", tr(
                "Katalog sürümü değişti. Proje mevcut ağırlıklarla yeniden hesaplanacak.|The catalogue version has changed. The project will be recalculated with current weights."
            ) + "\n" + ", ".join(sorted(changed)))
        self.load_source(
            paths[index], steps, (None if recovery else path, paths, redo, recovery), data, render
        )

    def pack_project(self):
        if not self.source:
            return
        self.require_fresh()
        filename = QFileDialog.getSaveFileName(
            self, "PixPack", str(Path(self.source).with_suffix(".pixpack")), "PixForge (*.pixpack)"
        )[0]
        if not filename:
            return
        if not filename.lower().endswith(".pixpack"):
            filename += ".pixpack"
            if Path(filename).exists() and not ask(self, "PixPack", "Üzerine yazılsın mı?|Overwrite?"):
                return
        if not ask(
            self,
            "PixPack",
            "Orijinal dosyalar ve metadata pakete dahil edilir. Model ağırlıkları hariçtir. Yalnız uygulanan adımlar ve etkin sonuç kaydedilir.|Includes originals and metadata. Model weights are excluded. Only applied steps and the active render are saved.",
        ):
            return
        state = deepcopy(self.state())
        if not any(step["op"] == "comfy" for step in self.steps):
            state["render_inputs"] = self.source_stat

        def done(file):
            self.recent(file)
            self.msg(tr("Paket kaydedildi · |Package saved · ") + file)

        self.start(lambda job: projects.pack(filename, state, self.result, job.tick), done)

    def save_data(self, project):
        if not self.source:
            self.msg(tr("Önce bir görsel aç.|Open an image first."))
            return
        ext = ".pixforge" if project else ".pixchain"
        file = QFileDialog.getSaveFileName(
            self, tr("Kaydet|Save"), str(Path(self.source).with_suffix(ext)), f"PixForge (*{ext})"
        )[0]
        if not file:
            return
        if not file.lower().endswith(ext):
            file += ext
            if Path(file).exists() and not ask(self, "PixForge", "Üzerine yazılsın mı?|Overwrite?"):
                return
        if Path(file).is_symlink() or (
            Path(file).exists() and any(Path(p).is_file() and Path(p).samefile(file) for p in self.paths)
        ):
            raise ValueError("Kaynak / Source")
        if self.preview:
            if not ask(
                self, "PixForge", "Önizleme zincire eklensin mi?|Apply preview to pipeline before saving?"
            ):
                return
            self.commit(*self.preview)
        data = dict(version=1, steps=self.steps)
        if project:
            data = self.state()
        write_json(file, data)
        if project:
            self.clean_recovery(saved=True)
            self.project = file
            self.recent(file)
            self.dirty = False
        self.msg(tr("Kaydedildi  ·  |Saved  ·  ") + file)

    def save_project(self):
        self.save_data(True)

    def save_profile(self):
        self.save_data(False)

    def load_profile(self):
        path = QFileDialog.getOpenFileName(self, tr("Zinciri aç|Open pipeline"), "", "PixForge (*.pixchain)")[
            0
        ]
        if path:
            steps = self.read_steps(load_json(path))
            if steps is not None:
                self.rebuild(steps, [])

    def allow_comfy(self):
        if os.getenv("PIXFORGE_SAFE_MODE") == "1":
            return False
        return ask(
            self,
            "ComfyUI",
            "İş akışı 127.0.0.1 üzerindeki ComfyUI sunucusunda çalışacak. Yerel girdi arşivlenebilir. Güvendiğin bir sunucuyla devam et.|Runs on your local 127.0.0.1 ComfyUI server. Input may persist. Use a trusted server.",
        )

    def missing(self, step):
        op = step["op"]
        keys = []
        if op in ("up", "enhance") and step.get("strength", 100):
            key = step.get("model", "general")
            keys = [recommend(self.result, step.get("style", "auto")) if key == "auto" else key]
        elif op == "light" and step.get("mode") == "pixl":
            keys = ["pixlrelight_renderer_int4", "pixldata"]
        elif op == "repair":
            keys = [step["task"]]
        elif op == "face":
            keys = ["yunet", "face" if step["method"] == "gfpgan" else "general"]
        elif op == "color":
            keys = [op]
        elif (
            op == "depth" and not step.get("existing") or op == "light" and step.get("mode") == "relight"
        ) and not step.get("depthmap"):
            keys = ["depth"]
        elif op == "letters" and step.get("method") == "lama" and step.get("mode") != "mask":
            keys = ["lama"]
        elif op == "geometry" and step.get("ratio") != "free" and step.get("smart"):
            keys = ["u2netp"]
        elif op in ("mask", "extend"):
            keys = semantic.required(step.get("source")) or (
                [step.get("source")] if step.get("shape") != "point" else []
            )
            if step.get("mode") == "hybrid":
                keys += [step.get("first"), step.get("second") if step.get("mix") else None]
            if step.get("mode") == "lama":
                keys.append("lama")
        if (
            op == "comfy"
            and step.get("recipe") == "detail"
            and step.get("zone") == "expand"
            and step.get("guide_fill")
        ):
            keys.append("lama")
        if op == "mask" and step.get("shape") != "point":
            if step.get("source") == "background":
                keys.append("u2netp")
            if step.get("source") in ("hair", "clothes"):
                keys.append("portrait")
        if step.get("protect_faces") or step.get("source") in ("skin", "hair", "faces", "clothes"):
            keys.append("yunet")
        if step.get("guard_face"):
            keys.append("parse")
        from .model_store import verified

        return next((k for k in keys if k in CATALOG and not verified(k)), None)

    def process(self, commit, offer=True):
        if self.result is None:
            return
        self.require_fresh()
        step = self.form.step()
        if step["op"] == "smart":
            step["generated"] = audit.generated(self.source)
        index = self.edit_index
        self.validate_step(step)
        if index is not None and self.steps[index].get("locked"):
            raise ValueError(tr("Katman kilitli|Layer locked"))
        chain = self.preview_chain(step, index)
        if (commit and self.preview and step == self.preview[0]
            and getattr(self, "preview_signature", None) == self.signature(self.source, chain)
            and self.preview_signature is not None):
            self.commit(*self.preview)
            return
        needed = self.missing(step)
        if needed:
            self.msg(tr("Model gerekli · |Model needed · ") + CATALOG[needed].label)
            if offer and ask(self, "PixForge", tr(
                "Modeli indirip işleme devam et?|Download the model and resume processing?"
            ) + "\n" + CATALOG[needed].label):
                from .model_store import download_many
                self.start(
                    lambda job: download_many([needed], job.tick),
                    lambda _: self.safe(lambda: self.process_after_download(commit, step, index)),
                )
            return
        if self.op == "comfy" and not self.allow_comfy():
            return
        if index is None and len(self.steps) >= 128:
            raise ValueError("128")
        src = self.result

        def done(pair):
            out, self.preview_key, self.preview_signature = pair
            if commit:
                self.commit(step, out)
            else:
                self.preview = (step, out)
                if index is None:
                    self.remember_variant()
                self.checkpoint(True)
                self.display(False)
                self.msg(
                    tr(
                        "Önizleme · Katmanı güncelle.|Preview · Update layer."
                        if index is not None
                        else "Önizleme · Uygula ile zincire ekle.|Preview · Apply to add to pipeline."
                    )
                    + "   "
                    + (
                        self.pipe.engine.backend
                        if self.pipe.engine.used
                        else "ComfyUI"
                        if step["op"] == "comfy"
                        else "CPU"
                    )
                )

        def do(job):
            from .assets import adapt

            def render():
                if self.signature(self.source, self.steps) != self.source_stat:
                    raise ValueError("Render inputs changed")
                original = self.original if index is not None else src
                selected = chain if index is not None else [step]
                return self.pipe.run(original, adapt(self.source, selected), job.tick)

            out, signature = projects.checked(self.source, chain, self.pipe.engine.device, render)
            return out, projects.checkpoint_key(out, chain, signature, self.pipe.engine.used), signature

        self.start(do, done)

    def process_after_download(self, commit, step, index):
        if self.edit_index != index or self.form.step()["op"] != step["op"]:
            return
        if self.source_stat == self.signature(self.source, self.steps):
            self.process(commit)
        else:
            self.load_source(
                self.source, deepcopy(self.steps),
                saved={"redo": self.redo_steps, "draft": step, "edit_index": index},
                after=lambda: self.safe(lambda: self.process(commit)),
            )

    def commit(self, step, out):
        self.variants.clear()
        self.drafts.pop(self.source, None)
        self.snapshot = getattr(self, "preview_key", None)
        if self.edit_index is None:
            self.steps.append(step)
        else:
            self.steps[self.edit_index] = step
        self.source_stat = self.preview_signature
        self.redo_steps.clear()
        self.result = out
        self.preview = None
        self.dirty = True
        self.checkpoint()
        self.retry = None
        self.choose(self.op)
        self.display(False)
        self.msg(f"{len(self.steps)}   ·   {tr(TOOLS[step['op']])}   ·   {out.width} × {out.height}")

    def rebuild(self, steps, redo, cursor=None):
        if self.original is None:
            return

        def done(pair):
            self.original, self.result, self.snapshot, self.source_stat = pair
            self.variants.clear()
            self.drafts.pop(self.source, None)
            self.steps, self.redo_steps = steps, redo
            self.preview = None
            self.retry = None
            self.dirty = True
            self.checkpoint()
            self.choose(self.op)
            self.display(False)

            if cursor is not None:
                self.tab(1)
                self.history.setCurrentRow(min(cursor, len(steps)))

        def run(job):
            from .assets import adapt

            self.pipe.engine.reset()
            def render():
                original = read_image(self.source)
                return original, self.pipe.run(original, adapt(self.source, steps), job.tick)

            (original, result), sig = projects.checked(self.source, steps, self.pipe.engine.device, render)
            return original, result, projects.checkpoint_key(result, steps, sig, self.pipe.engine.used), sig

        self.start(run, done)

    def undo(self):
        if self.op == "mask" and self.canvas.strokes and not self.preview and self.stack.currentIndex() == 0:
            self.form.undo_brush()
        elif self.preview:
            self.discard()
        elif self.steps:
            self.rebuild(self.steps[:-1], self.steps[-1:] + self.redo_steps)

    def redo(self):
        if self.op == "mask" and self.canvas.undone and self.stack.currentIndex() == 0:
            self.form.redo_brush()
        elif self.redo_steps:
            self.rebuild(self.steps + self.redo_steps[:1], self.redo_steps[1:])

    def rewind(self, item):
        i = self.history.row(item)
        total = self.steps + self.redo_steps
        self.rebuild(total[:i], total[i:])

    def export(self):
        if not self.source:
            return
        if self.preview:
            if not ask(
                self, "PixForge", "Önizleme zincire eklenip dışa aktarılsın mı?|Apply the preview and export?"
            ):
                return
            self.commit(*self.preview)
        elif self.changed_fields:
            if not ask(
                self,
                "PixForge",
                "Uygulanmamış araç ayarları çıktıya eklenmez. Görünen sonucu dışa aktar?|Pending tool settings will be skipped. Export the displayed result?",
            ):
                return
        self.require_fresh()
        settings = self.last_out.copy()
        if self.steps and self.steps[-1]["op"] == "pbr":
            settings.update(
                {
                    k: v
                    for k, v in self.steps[-1].items()
                    if k in ("strength", "dx", "smooth", "metal", "invert")
                }
            )
        dlg = Output(self, self.source, len(self.paths), self.result.size, settings)
        if not dlg.exec():
            dlg.deleteLater()
            return
        scope, mode, opts, cfg = dlg.options()
        self.last_out = dlg.form.values()
        dlg.deleteLater()
        paths = self.paths.copy() if scope == "all" else [self.source]
        steps = deepcopy(self.steps)
        self.remember_document()
        if self.separate:
            opts["_by_source"] = {p: deepcopy(self.individual.get(p, {}).get("steps", [])) for p in paths}
            if mode == "pbr":
                for chain in opts["_by_source"].values():
                    if chain and chain[-1]["op"] == "pbr":
                        chain.pop()
        if mode != "pbr":
            opts["_render"] = (
                {p: self.individual.get(p, {}).get("snapshot") for p in paths} if self.separate else {}
            )
            opts["_render"][self.source] = self.snapshot
        opts["_device"] = self.pipe.engine.device
        if len(paths) > 1:
            opts["_order"] = {p: n + 1 for n, p in enumerate(paths)}
            if opts.get("tree"):
                try:
                    opts["_root"] = os.path.commonpath([str(Path(p).parent) for p in paths])
                except ValueError:
                    raise ValueError(
                        tr(
                            "Alt klasörler için kaynakları aynı sürücüden seç.|Choose files on one drive to keep the tree."
                        )
                    )
        # A full material set needs the texture immediately before the preview map.
        if mode == "pbr" and steps and steps[-1]["op"] == "pbr":
            steps.pop()
        self.export_paths(paths, steps, opts, mode, cfg)

    def export_paths(self, paths, steps, opts, mode, cfg):
        from .files import export
        from .assets import parts

        if (
            (mode == "atlas" or len(paths) > 1 or steps != self.steps)
            and (
                any(s["op"] == "comfy" for s in steps)
                or any(s["op"] == "comfy" for chain in opts.get("_by_source", {}).values() for s in chain)
            )
            and not self.allow_comfy()
        ):
            return

        def run(job):
            # Single output uses the exact approved pixels, even for stochastic workflows.
            if (
                mode != "atlas"
                and paths == [self.source]
                and self.result is not None
                and steps == self.steps
                and "_order" not in opts
            ):
                self.require_fresh_for_worker()
                job.tick(0.1, Path(self.source).name)
                files = []
                for tag, part in parts(self.result, mode, cfg):
                    files.append(export(part, self.source, opts, tag, job.tick))
                return files, {}
            return batch(job, paths, self.pipe, steps, opts, mode, cfg)

        def complete(results):
            done, failed = results
            self.retry = (list(failed), steps, opts, mode, cfg) if failed else None
            self.buttons()
            txt = tr("Çıktı|Output") + f"  ·  {len(done)}  ·  {opts['dir']}"
            self.msg(txt)
            if failed:
                txt += "\n\n" + "\n".join(f"{k}  ·  {v}" for k, v in failed.items())
            if done:
                txt += "\n\n" + "\n".join(str(x) for x in done[:80])
            report(self, "Dışa aktarma|Export", txt)

        self.start(run, complete)

    def retry_failed(self):
        if self.retry:
            self.export_paths(*self.retry)

    def start(self, fn, callback):
        if self.worker:
            return
        self.live.stop()
        self.worker = Job(fn)
        self.callback = callback
        self.worker.finished.connect(self.finished)
        self.worker.status.connect(self.status)
        self.worker.item.connect(self.mark_item)
        self.busybar.show()
        self.header.setEnabled(False)
        self.docs.setEnabled(False)
        for widget in (self.left, self.right, self.tray, self.meta, self.pinb):
            widget.setEnabled(False)
        self.saved_brush = self.canvas.brush
        self.canvas.brush = 0
        self.timer.setText("0.0 s")
        self.pauseb.setIcon(icon("pause"))
        self.progress.setValue(0)
        self.msg(tr("İşleniyor…|Processing…"))
        self.worker.start()

    @Slot(str, str)
    def mark_item(self, path, state):
        if path in self.paths:
            it = self.filelist.item(self.paths.index(path))
            it.setIcon(
                icon(
                    {"run": "play", "done": "check", "failed": "close"}[state],
                    {"run": INK["hot"], "done": "#4bb985", "failed": "#e76360"}[state],
                )
            )
            self.filelist.scrollToItem(it)

    @Slot(float, str)
    def status(self, value, title):
        self.progress.setValue(round(value * 1000))
        self.msg(tr(TOOLS.get(title, title)))

    def elapsed(self):
        if self.worker:
            self.timer.setText(
                f"{self.progress.value()/10:.0f}%    {time.monotonic()-self.worker.start_time:.1f} s"
            )

    def pause(self):
        if self.worker.paused.is_set():
            self.worker.paused.clear()
            self.pauseb.setIcon(icon("pause"))
        else:
            self.worker.paused.set()
            self.pauseb.setIcon(icon("play"))
            self.msg(tr("Sonraki kontrol noktasında duraklatılacak.|Pausing at next checkpoint."))

    def cancel(self):
        if self.worker:
            self.worker.stop.set()
            self.msg(tr(
                "İptal istendi · yerel çıkarım çağrısının dönmesi gerekebilir."
                "|Cancellation requested · waiting for the current native inference call may be necessary."
            ))

    @Slot()
    def finished(self):
        job, self.worker = self.worker, None
        callback, self.callback = self.callback, None
        self.busybar.hide()
        self.header.setEnabled(True)
        self.docs.setEnabled(True)
        for widget in (self.left, self.right, self.tray, self.meta, self.pinb):
            widget.setEnabled(True)
        self.canvas.brush = self.saved_brush
        seconds = time.monotonic() - job.start_time
        job.deleteLater()
        if job.error or job.cancelled:
            self.pipe.engine.reset()
            self.queue()
            self.msg(
                tr("İptal edildi|Cancelled") if job.cancelled else tr("İşlem tamamlanamadı|Processing failed")
            )
            if job.error:
                report(self, "PixForge", job.error)
            return
        callback(job.result)
        self.msg(self.message.text() + f"   ·   {seconds:.2f} s")

    def poll_resources(self):
        if not self.worker:
            self.pipe.engine.expire()
        if self.meter:
            return
        self.meter = Resources()
        self.meter.finished.connect(self.read_usage)
        self.meter.start()

    @Slot()
    def read_usage(self):
        meter, self.meter = self.meter, None
        if meter.result:
            self.usage.setText(meter.result[0])
        meter.deleteLater()

    def escape(self):
        if self.full:
            self.fullscreen()
        elif self.preview:
            self.discard()

    def fullscreen(self):
        if not self.shown():
            return
        if not self.full:
            self.was_max = self.isMaximized()
            self.sides_hidden = self.left.isHidden()
        self.full = not self.full
        for w in [self.left, self.right, self.header, self.footer, self.tray, self.meta]:
            w.setVisible(not self.full)
        self.tray.setVisible(len(self.paths) > 1 and not self.full)
        self.docs.setVisible(1 < len(self.paths) <= 150 and not self.full)
        if not self.full and self.sides_hidden:
            self.toggle_sides()
        if self.full:
            self.showFullScreen()
        elif self.was_max:
            self.showMaximized()
        else:
            self.showNormal()
        self.canvas.fit()

    def closeEvent(self, e):
        if self.worker:
            self.cancel()
            e.ignore()
            return
        if not self.can_replace():
            e.ignore()
            return
        self.resourceTimer.stop()
        self.live.stop()
        self.clock.stop()
        if self.meter:
            self.meter.wait()
        self.server.close()
        self.pipe.engine.reset()
        self.clean_recovery()
        e.accept()
