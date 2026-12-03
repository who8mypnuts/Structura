"""MainWindow: the composition root (docs/14 §2, §9). Creates the widgets, wires services, owns commands."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.lang.analysis import Analysis
from ..core.scene.camera import Camera
from ..render.api import script_settings
from ..services.build import BuildProgress
from ..services.jobs import JobRunner
from ..services.render import RenderService
from ..services.settings import SettingsService
from ..services.theme import ThemeService
from ..themes.model import Theme
from .animation_actions import AnimationActions
from .banners import Banners
from .build_actions import BuildActions
from .camera_actions import CameraActions, HistoryActions
from .command_palette import CommandPalette
from .commands.builtin import register_builtin
from .commands.keymap import Keymap
from .commands.registry import CommandRegistry
from .dialog_actions import DialogActions
from .dock_layout import LAYOUT_VERSION, DockLayout
from .document_actions import DocumentActions
from .documents import DocumentTabs, EditorTab
from .editor_actions import EditorActions
from .error_reporting import ErrorReporter
from .export_actions import ExportActions
from .file_drop import FileDropFilter
from .header import BRAND, HeaderBar
from .help_actions import HelpActions
from .i18n import tr
from .light_actions import LightActions
from .material_actions import MaterialActions
from .menus import add_dynamic_menu, build_menus
from .panels.activity import ActivityPanel
from .panels.build_stats import BuildStatsPanel
from .panels.camera import CameraPanel
from .panels.console import ConsolePanel
from .panels.examples import ExamplesPanel
from .panels.files import FilesPanel
from .panels.history import HistoryPanel
from .panels.inspector import InspectorPanel
from .panels.knots import KnotsPanel
from .panels.lights import LightsPanel
from .panels.materials import MaterialsPanel
from .panels.outline import OutlinePanel
from .panels.parameters import ParametersPanel
from .panels.problems import ProblemsPanel
from .panels.render_queue import RenderQueuePanel
from .panels.render_settings import RenderSettingsPanel
from .panels.timeline.panel import TimelinePanel
from .panels.variations import VariationExplorer
from .parameter_sync import ParameterSync
from .processes import ProcessRunner
from .project_actions import ProjectActions
from .provenance import ProvenanceHover
from .quick_open import QuickOpen
from .render_actions import RenderActions
from .render_queue import RenderQueue
from .render_view.render_view import RenderView
from .scene_view import describe_pick, viewport_options
from .script_actions import ScriptActions
from .search_actions import SearchActions
from .session_actions import SessionActions
from .settings_actions import SettingsActions
from .statusbar import StatusBar
from .theming import apply_theme
from .timeline_actions import TimelineActions
from .viewport.host import ViewportHost, preview_label
from .viewport_menu import ViewportMenu
from .welcome import WelcomePage
from .widgets.banner import Banner
from .widgets.toast import ToastStack
from .window_geometry import WindowGeometry, initial_size
from .workbench import PreviewReady, Workbench
from .workspaces import Workspaces


class MainWindow(QMainWindow):
    """The Structura window: editor tabs, viewport and Render view, the panels, menus and every action."""

    def __init__(self, settings: SettingsService | None = None, runner: JobRunner | None = None) -> None:
        """Builds the window, its services, panels and actions, and applies the preferences.

        Args:
            settings: The preferences (default: the user's).
            runner: The job runner (default: a new one with every lane).
        """
        super().__init__()
        self.setWindowTitle("Structura")
        self.setWindowIcon(QIcon(str(BRAND / "png" / "icon-256.png")))
        self.settings = settings or SettingsService()
        self.runner = runner or JobRunner()
        self.themes = ThemeService(self.settings)
        self.renders = RenderService(self.runner)
        self.tabs = DocumentTabs(self.themes.theme)
        self.workbench = Workbench(self.tabs, self.runner)
        self._panels()
        self.status = StatusBar()
        self.toasts = ToastStack(self, lambda: not bool(self.settings.value("appearance/reduce_motion", False)))
        self.docs = DocumentActions(self)
        self.editor_actions = EditorActions(self)
        self.session = SessionActions(self)
        self.projects = ProjectActions(self)
        self.help = HelpActions(self)
        self.dialogs, self.settings_actions = DialogActions(self), SettingsActions(self)
        self.scripts = ScriptActions(self)
        self.provenance = ProvenanceHover(self)
        self.parameter_sync = ParameterSync(self)
        self.animations = AnimationActions(self)
        self.timeline = TimelineActions(self)
        FileDropFilter(self, self.docs.open_file)
        self.exports = ExportActions(self)
        self.processes = ProcessRunner(self)
        self.render_actions = RenderActions(self)
        self.cameras, self.history_actions = CameraActions(self), HistoryActions(self)
        self.build_actions = BuildActions(self)
        self.workspaces = Workspaces(self)
        self.banners = Banners(self)
        self.errors = ErrorReporter(self)
        self.material_actions, self.light_actions = MaterialActions(self), LightActions(self)
        self.registry = CommandRegistry(self)
        self.viewport_menu, self.command_palette = ViewportMenu(self), CommandPalette(self.registry, self)
        self.quick_open = QuickOpen(self)
        register_builtin(self.registry, self)
        self.keymap = Keymap(self.registry, self.settings)
        self.keymap.apply()
        self.header = HeaderBar(self.registry)
        self._layout()
        self.search = SearchActions(self)
        self.default_layout = self.saveState(LAYOUT_VERSION)  # View ▸ Reset Layout
        self._connect()
        build_menus(self.menuBar(), self.registry)
        add_dynamic_menu(self.menuBar(), "File", "Open Recent", "file.open", self.docs.fill_recent_menu)
        self.console.attach()
        self.apply_settings()
        self.registry.refresh()

    # -- layout --------------------------------------------------------------------------------------------
    def _panels(self) -> None:
        self.viewport = ViewportHost(self.renders)
        self.render_view = RenderView(self.renders)
        self.console, self.problems, self.stats = ConsolePanel(), ProblemsPanel(), BuildStatsPanel()
        self.outline, self.parameters, self.examples = OutlinePanel(), ParametersPanel(), ExamplesPanel(self.runner)
        self.variations = VariationExplorer(self.runner)
        self.render_settings, self.timeline_panel = RenderSettingsPanel(), TimelinePanel()
        self.camera_panel, self.inspector, self.files = CameraPanel(), InspectorPanel(), FilesPanel()
        self.materials, self.lights = MaterialsPanel(), LightsPanel()
        self.knots = KnotsPanel(self.renders, self.runner)
        self.render_queue = RenderQueue(self)
        self.queue_panel, self.activity = RenderQueuePanel(self.render_queue), ActivityPanel(self.runner)
        self.history = HistoryPanel()

    def _layout(self) -> None:
        self.views = QTabWidget()
        self.views.setAccessibleName(tr("Views"))
        self.tabs.setAccessibleName(tr("Open scripts"))
        self.views.setDocumentMode(True)
        self.views.addTab(self.viewport, "Viewport")
        self.views.addTab(self.render_view, "Render")
        self.welcome = WelcomePage(self.docs.recent.paths)
        self.editor_area = QStackedWidget()
        self.editor_area.addWidget(self.tabs)
        self.editor_area.addWidget(self.welcome)
        self._show_welcome()
        self.banner = Banner()
        view_column = QWidget()
        column = QVBoxLayout(view_column)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.banner)
        column.addWidget(self.views, 1)
        split = self.split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.editor_area)
        split.addWidget(view_column)
        split.setSizes([520, 760])
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header)
        layout.addWidget(split, 1)
        self.setCentralWidget(central)
        self.setStatusBar(self.status)
        self.panels = DockLayout(self)
        self.docks = self.panels.docks
        widgets = {"Examples": self.examples,  # the first one is shown
                   "Files": self.files, "Knots": self.knots,
                   "Outline": self.outline, "Parameters": self.parameters,
                   "Camera": self.camera_panel, "Inspector": self.inspector,
                   "Materials": self.materials, "Lights": self.lights,
                   "Variations": self.variations, "Render Settings": self.render_settings,
                   "Problems": self.problems, "Console": self.console, "Build Stats": self.stats,
                   "Timeline": self.timeline_panel, "Render Queue": self.queue_panel, "History": self.history,
                   "Activity": self.activity}  # fmt: skip
        for title, widget in widgets.items():
            self.panels.add(title, widget)
        self.rail = self.panels.attach_rail(self.registry)
        self.geometry_keeper = WindowGeometry(self)
        self.resize(initial_size(self))

    def _show_welcome(self, *_: object) -> None:
        """The welcome page while no script is open."""
        empty = self.tabs.count() == 0
        if empty and self.editor_area.currentWidget() is not self.welcome:
            self.welcome.refresh()
        self.editor_area.setCurrentWidget(self.welcome if empty else self.tabs)

    def open_any(self, path: Path) -> None:
        """Files panel: scripts and projects open in a tab; renders reopen the script that made them."""
        if path.suffix.lower() in (".png", ".exr"):
            self.projects.open_render(path)
        else:
            self.docs.open_file(path)

    def choose_theme(self, theme_id: str) -> None:
        self.settings.set_value("appearance/theme", theme_id)
        self.themes.set_theme(theme_id)

    def start(self, files: list[Path]) -> None:
        """Open the recovered or previous session and ``files``, and restore the saved window layout."""
        self.welcome.probe_device(self.runner, self.renders.backends)
        self.session.startup(files)
        if self.session.restore_layout():
            self.geometry_keeper.sized = True  # the user's layout wins over the default dock sizes
            self.geometry_keeper.split_sized = self.session.split_restored

    def fit_to_screen(self) -> None:
        self.geometry_keeper.fit_to_screen()

    def showEvent(self, event: object) -> None:  # noqa: N802
        super().showEvent(event)  # type: ignore[arg-type]
        self.geometry_keeper.shown()

    def _connect(self) -> None:
        """Wires the workbench's build results to the window (status, panels, viewport)."""
        wb = self.workbench
        wb.analysis_shown.connect(self.on_analysis)
        wb.build_started.connect(self.on_build_started)
        wb.build_progress.connect(self.on_build_progress)
        wb.scene_ready.connect(self.on_scene_ready)
        wb.recolored.connect(self.on_recolored)
        wb.scene_ready.connect(self.banners.scene_ready)
        self.viewport.mode_changed.connect(self.banners.preview_mode)
        wb.message.connect(self.show_message)
        wb.builds.failed.connect(lambda *_: self.status.set_busy(False))
        self.header.seed_changed.connect(wb.set_seed)
        self.workspaces.changed.connect(self.header.set_workspace)
        self.workspaces.changed.connect(lambda _: self.registry.refresh())
        self.header.set_workspace(self.workspaces.current)
        self.tabs.current_tab_changed.connect(self.on_tab_changed)
        self.render_settings.overrides_changed.connect(self._store_render_overrides)
        self.status.track(self.tabs)
        self.problems.activated_offset.connect(self.docs.go_to)
        self.problems.count_changed.connect(self._problem_count)
        self.outline.activated_offset.connect(self.docs.go_to)
        self.examples.open_example.connect(self.docs.open_example)
        self.knots.open_editor_requested.connect(self.docs.open_knot_script)
        self.knots.saved.connect(self.docs.open_file)
        self.knots.message.connect(self.show_message)
        self.inspector.go_to_source.connect(self.docs.go_to)
        self.queue_panel.add_requested.connect(self.render_actions.queue_render)
        self.files.open_path.connect(self.open_any)
        self.tabs.tab_added.connect(self._show_welcome)
        self.tabs.current_tab_changed.connect(self._show_welcome)
        w = self.welcome
        w.new_script.connect(self.docs.new_script)
        w.open_file.connect(self.docs.open_dialog)
        w.open_recent.connect(self.docs.open_file)
        w.show_examples.connect(lambda: self.panels.show("Examples"))
        w.choose_theme.connect(self.choose_theme)
        self.inspector.select_rows.connect(self._select_rows)
        self.inspector.isolate_rows.connect(self.build_actions.isolate)
        self.inspector.ancestry_requested.connect(self.build_actions.show_ancestry)
        self.variations.adopt.connect(self.build_actions.adopt_seed)
        self.variations.adopt_params.connect(self.build_actions.adopt_params)
        self.viewport.picked.connect(self.on_picked)
        self.viewport.mode_changed.connect(lambda mode: self.status.set("device", f"Preview: {preview_label(mode)}"))
        self.themes.theme_changed.connect(self.apply_theme)
        self.render_view.status.connect(self.show_message)
        self.render_view.activity.connect(self._render_activity)
        self.render_view.request_source = self.render_actions.guarded_source

    # -- appearance ----------------------------------------------------------------------------------------
    @Slot(object)
    def apply_theme(self, theme: Theme) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, theme, self.settings_actions.fonts(), self.settings_actions.density())
        self.tabs.set_theme(theme)
        self.header.set_theme(theme)
        self.console.set_colors(theme["diag.warning"][:7], theme["diag.error"][:7])
        self.rail.set_theme(theme)
        self.render_view.view.checker = (theme["render.checker.a"], theme["render.checker.b"])
        self._refresh_viewport_options()

    def _refresh_viewport_options(self) -> None:
        tab = self.tabs.current()
        scene = tab.outcome.scene if tab and tab.outcome else None
        self.viewport.set_options(viewport_options(self.viewport.options, self.themes.theme, scene))

    def apply_settings(self) -> None:
        self.settings_actions.apply()

    # -- workbench events ----------------------------------------------------------------------------------
    @Slot(object)
    def on_tab_changed(self, tab: EditorTab | None) -> None:
        self.registry.refresh()
        if tab is None:
            return
        self.header.set_seed(tab.seed)
        self.render_settings.set_overrides(tab.render_overrides)
        self.files.follow(tab.path)

    @Slot(dict)
    def _store_render_overrides(self, overrides: dict[str, object]) -> None:
        tab = self.tabs.current()
        if tab is not None:
            tab.render_overrides = overrides

    @Slot(object, object)
    def on_analysis(self, tab: EditorTab, analysis: Analysis) -> None:
        if tab is not self.tabs.current():
            return
        self.problems.show_diagnostics(tab.text(), list(analysis.diagnostics))
        self.status.set("dialect", tab.language_label)
        tab.editor.highlighter.set_analysis(analysis)
        self.outline.show_analysis(analysis, tab.text())
        self.parameter_sync.show(tab, analysis)
        errors = sum(1 for d in analysis.diagnostics if d.severity.name == "ERROR")
        self.viewport.overlay.set_stale(bool(errors) and tab.outcome is not None)

    @Slot(int)
    def _problem_count(self, count: int) -> None:
        """The Problems dock's title counts the warnings and errors of the current script."""
        self.docks["Problems"].setWindowTitle(f"Problems ({count})" if count else "Problems")

    @Slot(object)
    def on_build_started(self, tab: EditorTab) -> None:
        self.status.set_busy(True)

    @Slot(object, object)
    def on_build_progress(self, tab: EditorTab, progress: BuildProgress) -> None:
        self.status.set("objects", f"building… {progress.objects:,} objects")

    @Slot(object, object, object, bool)
    def on_scene_ready(self, tab: EditorTab, ready: PreviewReady, camera: Camera | None, frame: bool) -> None:
        """Shows a new build: statistics, the script's render settings and the viewport.

        Args:
            tab: The tab that was built (only the current tab updates the panels).
            ready: The build and its preview.
            camera: The script's camera to show, or None to keep the viewport's.
            frame: Whether to frame the structure.
        """
        outcome = ready.outcome
        self.status.set_busy(False)
        self.viewport.overlay.set_stale(False)
        self.status.set("objects", f"{len(outcome.scene):,} objects")
        self.status.set("build", f"build {outcome.stats.seconds * 1000:.0f} ms")
        if tab is not self.tabs.current():
            return
        self.stats.show_outcome(outcome)
        self.stats.show_phases(tab.analysis.seconds if tab.analysis else 0.0, outcome.stats.seconds, ready.seconds)
        script = script_settings(outcome.scene)
        self.render_settings.show_settings(script)
        declared = outcome.scene.declarations.render if outcome.scene.declarations is not None else {}
        self.render_view.controls.show_script(script, declared)
        self.viewport.set_scene(ready.shown, ready.preview, camera)
        self._refresh_viewport_options()
        if frame:
            self.viewport.frame_all()

    @Slot(object, object)
    def on_recolored(self, tab: EditorTab, ready: PreviewReady) -> None:
        if tab is self.tabs.current():
            self.viewport.set_scene(ready.shown, ready.preview, None)

    @Slot(object)
    def on_picked(self, row: int | None) -> None:
        self.viewport.select(row)
        tab = self.tabs.current()
        if row is None or tab is None or tab.outcome is None:
            self.status.showMessage("")
            self.inspector.show_pick(None, None, None)
            return
        self.inspector.show_pick(tab.outcome.scene, tab.analysis, row, tab.text())
        text, span = describe_pick(tab.outcome.scene, tab.analysis, row)
        self.status.showMessage(text)
        if span is not None:
            tab.editor.go_to(span.start)

    @Slot(object)
    def _select_rows(self, rows: object) -> None:
        tab = self.tabs.current()
        count = len(tab.outcome.scene) if tab is not None and tab.outcome is not None else 0
        self.viewport.highlight(rows if isinstance(rows, np.ndarray) else None, count)

    @Slot(str)
    def _render_activity(self, text: str) -> None:
        """A render or animation in progress: in the status bar and the window title (seen from the task bar)."""
        self.status.set("render", text)
        self.setWindowTitle(f"Structura — {text}" if text else "Structura")

    @Slot(str)
    def show_message(self, text: str) -> None:
        self.status.showMessage(text, 6000)
        self.console.info(text)

    def built_tab(self, then: str) -> EditorTab | None:
        """Returns the current tab when its script is built; otherwise says to build it first.

        Args:
            then: What comes after building, for the message ('export', 'check the mesh').

        Returns:
            The tab, or None (the status bar then asks for a build).
        """
        tab = self.tabs.current()
        if tab is None or tab.outcome is None:
            self.show_message(tr("Build the script first (F5), then {then}.").format(then=then))
            return None
        return tab

    def notify_file(self, text: str, path: Path) -> None:
        """A finished file operation: a toast with "Show in Folder", and the console log."""
        self.toasts.show_file(text, path)
        self.console.info(f"{text}: {path}")

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self.workspaces.save_current()
        if not self.session.shutdown():
            event.ignore()
            return
        self.console.detach()
        self.runner.shutdown()
        event.accept()
