#!/usr/bin/env python3
"""Build VS Code versions of the nvim colorschemes, as one extension.

Loads each colorscheme in a headless nvim (export.lua), reads its real
highlight groups and maps them onto VS Code's UI colors, TextMate scopes and
semantic tokens. No VS Code theme plugins are needed.

Writes:
  vscode/nvim-themes/package.json
  vscode/nvim-themes/themes/*.json
  vscode/nvim-themes.vsix            (what install.ps1 / install.sh install)

Needs nvim with the dotfiles config and its plugins installed. Re-run after
changing or adding a colorscheme:  python3 vscode/nvim-themes/build.py
"""
import colorsys
import json
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
VSIX = HERE.parent / "nvim-themes.vsix"

NAME = "nvim-themes"
PUBLISHER = "mansouriahmad"
VERSION = "0.2.0"

# (colorscheme, background, VS Code label). background matters only for
# schemes that pick their variant from 'background' (everforest, gruvbox).
THEMES = [
    ("voicekit", "dark", "VoiceKit"),
    ("voicekit-light", "light", "VoiceKit Light"),
    ("nightfox", "dark", "Nightfox"),
    ("carbonfox", "dark", "Carbonfox"),
    ("duskfox", "dark", "Duskfox"),
    ("nordfox", "dark", "Nordfox"),
    ("terafox", "dark", "Terafox"),
    ("dayfox", "light", "Dayfox"),
    ("dawnfox", "light", "Dawnfox"),
    ("tokyonight-night", "dark", "Tokyonight Night"),
    ("tokyonight-storm", "dark", "Tokyonight Storm"),
    ("tokyonight-moon", "dark", "Tokyonight Moon"),
    ("tokyonight-day", "light", "Tokyonight Day"),
    ("catppuccin-mocha", "dark", "Catppuccin Mocha"),
    ("catppuccin-macchiato", "dark", "Catppuccin Macchiato"),
    ("catppuccin-frappe", "dark", "Catppuccin Frappe"),
    ("catppuccin-latte", "light", "Catppuccin Latte"),
    ("rose-pine-main", "dark", "Rose Pine"),
    ("rose-pine-moon", "dark", "Rose Pine Moon"),
    ("rose-pine-dawn", "light", "Rose Pine Dawn"),
    ("kanagawa-wave", "dark", "Kanagawa Wave"),
    ("kanagawa-dragon", "dark", "Kanagawa Dragon"),
    ("kanagawa-lotus", "light", "Kanagawa Lotus"),
    ("everforest", "dark", "Everforest Dark"),
    ("everforest", "light", "Everforest Light"),
    ("gruvbox", "dark", "Gruvbox Dark"),
    ("gruvbox", "light", "Gruvbox Light"),
    ("gruvbox-material", "dark", "Gruvbox Material"),
    ("github_dark", "dark", "GitHub Dark"),
    ("github_dark_default", "dark", "GitHub Dark Default"),
    ("github_dark_dimmed", "dark", "GitHub Dark Dimmed"),
    ("github_light", "light", "GitHub Light"),
    ("github_light_default", "light", "GitHub Light Default"),
    ("onedark", "dark", "One Dark"),
    ("dracula", "dark", "Dracula"),
    ("nord", "dark", "Nord"),
    ("sonokai", "dark", "Sonokai"),
    ("solarized-osaka", "dark", "Solarized Osaka"),
    ("tokyodark", "dark", "Tokyo Dark"),
    ("lunar", "dark", "Lunar"),
    ("zephyr", "dark", "Zephyr"),
    ("OceanicNext", "dark", "Oceanic Next"),
]


# ---------------------------------------------------------------- colors

def rgb(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def to_hex(c):
    return "#" + "".join(f"{round(max(0, min(1, x)) * 255):02x}" for x in c)


def mix(a, b, t):
    """a blended toward b by t (0..1)."""
    return to_hex(tuple(x + (y - x) * t for x, y in zip(rgb(a), rgb(b))))


def lum(h):
    def ch(x):
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def near(a, b, limit=1.6):
    return a is not None and contrast(a, b) < limit


def readable(c, bg, minimum=2.2):
    """Nudge c away from bg until it is readable on it (for invisible-ish fg)."""
    if c is None:
        return None
    toward = "#ffffff" if lum(bg) < 0.5 else "#000000"
    t = 0.0
    out = c
    while contrast(out, bg) < minimum and t < 1:
        t += 0.1
        out = mix(c, toward, t)
    return out


# ---------------------------------------------------------------- nvim side

def export():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "themes.json"
        env = dict(os.environ,
                   NVIM_THEMES=json.dumps([{"name": n, "background": b} for n, b, _ in THEMES]),
                   NVIM_THEMES_OUT=str(out))
        subprocess.run(["nvim", "--headless", f"+luafile {HERE / 'export.lua'}"],
                       env=env, cwd=tmp, check=True, timeout=600,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return json.loads(out.read_text())


class Scheme:
    """Highlight groups of one colorscheme, with nvim's reverse attribute applied."""

    def __init__(self, entry):
        self.groups = entry["groups"]
        normal = self.groups.get("Normal") or {}
        light = entry["background"] == "light"
        # Transparent schemes (solarized-osaka) leave Normal.bg unset; their
        # float background is the closest thing to an editor background.
        float_bg = (self.groups.get("NormalFloat") or {}).get("bg")
        self.bg = normal.get("bg") or float_bg or ("#ffffff" if light else "#1e1e1e")
        self.fg = normal.get("fg") or ("#1e1e1e" if light else "#d4d4d4")
        self.dark = lum(self.bg) < 0.4
        self.terminal = entry.get("terminal") or [None] * 16

    def hl(self, name):
        g = self.groups.get(name)
        if not g:
            return None
        if g.get("reverse"):
            g = dict(g, fg=g.get("bg") or self.bg, bg=g.get("fg") or self.fg)
        return g

    def first(self, *names):
        for n in names:
            g = self.hl(n)
            if g:
                return g
        return None

    def fg_of(self, *names):
        for n in names:
            g = self.hl(n)
            if g and g.get("fg"):
                return g["fg"]
        return None

    def bg_of(self, *names):
        for n in names:
            g = self.hl(n)
            if g and g.get("bg"):
                return g["bg"]
        return None


def palette(s):
    """The handful of colors the VS Code UI needs, read from nvim's UI groups."""
    bg, fg = s.bg, s.fg
    p = {"bg": bg, "fg": fg}
    p["surface"] = s.bg_of("Pmenu", "NormalFloat") or mix(bg, fg, 0.06)
    # Sidebars / status line: a slightly different shade of bg. Ignore loud
    # status lines (gruvbox, inverse themes) that would look odd as a sidebar.
    p["paper"] = next((c for c in (s.bg_of("NvimTreeNormal"), s.bg_of("NeoTreeNormal"),
                                   s.bg_of("StatusLine"), s.bg_of("TabLineFill"))
                       if near(c, bg)), bg)
    p["line"] = s.bg_of("CursorLine") or mix(bg, fg, 0.05)
    # VS Code keeps the text color inside a selection, so a loud fill that
    # nvim pairs with its own fg (zephyr: black on light blue) is toned down.
    sel = s.bg_of("Visual") or mix(bg, fg, 0.18)
    p["sel"] = sel if contrast(sel, bg) < 2.5 else mix(bg, sel, 0.35)
    rule = s.fg_of("WinSeparator", "VertSplit")
    p["rule"] = rule if rule and not near(rule, bg, 1.15) else mix(bg, fg, 0.18)
    p["linenr"] = readable(s.fg_of("LineNr") or mix(bg, fg, 0.3), bg, 1.6)
    p["linenr_active"] = readable(s.fg_of("CursorLineNr") or fg, bg)
    p["muted"] = mix(fg, bg, 0.4)
    p["comment"] = s.fg_of("@comment", "Comment") or p["muted"]
    p["accent"] = readable(s.fg_of("Directory", "Function", "Title") or fg, bg, 2.5)
    p["on_accent"] = max((bg, fg, "#ffffff", "#000000"), key=lambda c: contrast(c, p["accent"]))
    p["search"] = s.bg_of("Search") or p["accent"]
    p["cursearch"] = s.bg_of("CurSearch", "IncSearch") or p["search"]
    p["match"] = s.fg_of("MatchParen") or p["accent"]
    p["red"] = s.fg_of("DiagnosticError", "Error") or "#e06c75"
    p["warn"] = s.fg_of("DiagnosticWarn") or "#e5c07b"
    p["info"] = s.fg_of("DiagnosticInfo") or p["accent"]
    p["hint"] = s.fg_of("DiagnosticHint") or p["muted"]
    p["ok"] = s.fg_of("DiagnosticOk", "String") or "#98c379"
    p["git_add"] = s.fg_of("GitSignsAdd", "Added") or p["ok"]
    p["git_chg"] = s.fg_of("GitSignsChange", "Changed") or p["info"]
    p["git_del"] = s.fg_of("GitSignsDelete", "Removed") or p["red"]

    def soft(c, color):  # diff backgrounds: keep the theme's, unless it is a loud fill
        return c if c and near(c, bg, 2.0) else mix(bg, color, 0.22)
    p["diff_add"] = soft(s.bg_of("DiffAdd"), p["git_add"])
    p["diff_del"] = soft(s.bg_of("DiffDelete"), p["git_del"])
    p["diff_text"] = soft(s.bg_of("DiffText"), p["git_chg"])

    sel = s.first("PmenuSel") or {}
    p["pmenusel"] = sel.get("bg") or p["sel"]
    p["pmenusel_fg"] = sel.get("fg") or fg
    p["matchhl"] = s.fg_of("BlinkCmpLabelMatch", "PmenuMatch", "TelescopeMatching") or p["search"]
    p["inlay_fg"] = s.fg_of("LspInlayHint") or p["comment"]
    p["inlay_bg"] = s.bg_of("LspInlayHint")
    p["ref"] = s.bg_of("LspReferenceText") or p["sel"]

    fallback = [mix(bg, fg, 0.15) if s.dark else fg, p["red"], p["ok"], p["warn"], p["accent"],
                s.fg_of("@keyword", "Keyword") or p["accent"], s.fg_of("@type", "Type") or p["info"],
                mix(fg, bg, 0.15) if s.dark else mix(bg, fg, 0.3)]
    fallback += [p["comment"]] + fallback[1:7] + [fg]
    p["term"] = [t or f for t, f in zip(s.terminal, fallback)]
    return p


# ---------------------------------------------------------------- VS Code UI

def workbench(p, dark):
    a = lambda c, alpha: c + alpha  # noqa: E731  (hex alpha suffix)
    colors = {
        "foreground": p["fg"],
        "descriptionForeground": p["muted"],
        "focusBorder": a(p["accent"], "aa"),
        "selection.background": p["sel"],
        "icon.foreground": p["muted"],
        "widget.shadow": "#00000066" if dark else "#00000022",
        "textLink.foreground": p["accent"],
        "textLink.activeForeground": p["accent"],
        "textPreformat.foreground": p["warn"],
        "textBlockQuote.background": p["paper"],
        "sash.hoverBorder": p["accent"],
        "progressBar.background": p["accent"],

        "editor.background": p["bg"],
        "editor.foreground": p["fg"],
        "editorCursor.foreground": p["fg"],
        "editor.lineHighlightBackground": p["line"],
        "editor.lineHighlightBorder": p["line"],
        "editor.selectionBackground": p["sel"],
        "editor.inactiveSelectionBackground": a(p["sel"], "99"),
        "editor.selectionHighlightBackground": a(p["sel"], "aa"),
        "editor.wordHighlightBackground": p["ref"],
        "editor.wordHighlightStrongBackground": p["ref"],
        "editor.findMatchBackground": a(p["cursearch"], "88"),
        "editor.findMatchHighlightBackground": a(p["search"], "55"),
        "editor.findRangeHighlightBackground": p["line"],
        "editor.foldBackground": p["line"],
        "editorBracketMatch.background": p["sel"],
        "editorBracketMatch.border": p["match"],
        "editorLineNumber.foreground": p["linenr"],
        "editorLineNumber.activeForeground": p["linenr_active"],
        "editorIndentGuide.background1": p["rule"],
        "editorIndentGuide.activeBackground1": p["muted"],
        "editorWhitespace.foreground": p["rule"],
        "editorRuler.foreground": p["rule"],
        "editorGutter.background": p["bg"],
        "editorGutter.addedBackground": p["git_add"],
        "editorGutter.modifiedBackground": p["git_chg"],
        "editorGutter.deletedBackground": p["git_del"],
        "editorError.foreground": p["red"],
        "editorWarning.foreground": p["warn"],
        "editorInfo.foreground": p["info"],
        "editorHint.foreground": p["hint"],
        "editorInlayHint.foreground": p["inlay_fg"],
        "editorInlayHint.background": p["inlay_bg"] or a(p["bg"], "00"),
        "editorCodeLens.foreground": p["comment"],
        "editorLink.activeForeground": p["accent"],
        "editorOverviewRuler.border": p["bg"],
        "editorStickyScroll.background": p["bg"],
        "editorGroup.border": p["rule"],
        "editorGroupHeader.tabsBackground": p["paper"],
        "editorGroupHeader.tabsBorder": p["rule"],

        "diffEditor.insertedLineBackground": p["diff_add"],
        "diffEditor.removedLineBackground": p["diff_del"],
        "diffEditor.insertedTextBackground": a(p["git_add"], "33"),
        "diffEditor.removedTextBackground": a(p["git_del"], "33"),

        "editorWidget.background": p["surface"],
        "editorWidget.foreground": p["fg"],
        "editorWidget.border": p["rule"],
        "editorSuggestWidget.background": p["surface"],
        "editorSuggestWidget.border": p["rule"],
        "editorSuggestWidget.foreground": p["fg"],
        "editorSuggestWidget.selectedBackground": p["pmenusel"],
        "editorSuggestWidget.selectedForeground": p["pmenusel_fg"],
        "editorSuggestWidget.highlightForeground": p["matchhl"],
        "editorSuggestWidget.focusHighlightForeground": p["matchhl"],
        "editorHoverWidget.background": p["surface"],
        "editorHoverWidget.border": p["rule"],
        "quickInput.background": p["surface"],
        "quickInputList.focusBackground": p["pmenusel"],
        "quickInputList.focusForeground": p["pmenusel_fg"],
        "pickerGroup.foreground": p["accent"],
        "pickerGroup.border": p["rule"],
        "peekView.border": p["accent"],
        "peekViewEditor.background": p["surface"],
        "peekViewEditor.matchHighlightBackground": a(p["search"], "55"),
        "peekViewResult.background": p["paper"],
        "peekViewResult.selectionBackground": p["sel"],
        "peekViewTitle.background": p["paper"],
        "menu.background": p["surface"],
        "menu.foreground": p["fg"],
        "menu.selectionBackground": p["pmenusel"],
        "menu.selectionForeground": p["pmenusel_fg"],
        "menu.separatorBackground": p["rule"],
        "menu.border": p["rule"],
        "notifications.background": p["surface"],
        "notifications.foreground": p["fg"],
        "notifications.border": p["rule"],
        "notificationCenterHeader.background": p["paper"],
        "debugToolBar.background": p["surface"],

        "list.activeSelectionBackground": p["pmenusel"],
        "list.activeSelectionForeground": p["pmenusel_fg"],
        "list.inactiveSelectionBackground": a(p["sel"], "99"),
        "list.focusBackground": p["pmenusel"],
        "list.hoverBackground": p["line"],
        "list.highlightForeground": p["matchhl"],
        "list.errorForeground": p["red"],
        "list.warningForeground": p["warn"],
        "tree.indentGuidesStroke": p["rule"],

        "titleBar.activeBackground": p["paper"],
        "titleBar.activeForeground": p["fg"],
        "titleBar.inactiveBackground": p["paper"],
        "titleBar.inactiveForeground": p["muted"],
        "titleBar.border": p["rule"],
        "activityBar.background": p["paper"],
        "activityBar.foreground": p["fg"],
        "activityBar.inactiveForeground": p["muted"],
        "activityBar.activeBorder": p["accent"],
        "activityBar.border": p["rule"],
        "activityBarBadge.background": p["accent"],
        "activityBarBadge.foreground": p["on_accent"],
        "sideBar.background": p["paper"],
        "sideBar.foreground": p["fg"],
        "sideBar.border": p["rule"],
        "sideBarTitle.foreground": p["muted"],
        "sideBarSectionHeader.background": p["paper"],
        "sideBarSectionHeader.foreground": p["fg"],
        "sideBarSectionHeader.border": p["rule"],
        "tab.activeBackground": p["bg"],
        "tab.activeForeground": p["fg"],
        "tab.activeBorderTop": p["accent"],
        "tab.inactiveBackground": p["paper"],
        "tab.inactiveForeground": p["muted"],
        "tab.unfocusedActiveForeground": p["muted"],
        "tab.hoverBackground": p["line"],
        "tab.border": p["rule"],
        "breadcrumb.foreground": p["muted"],
        "breadcrumb.focusForeground": p["fg"],
        "breadcrumb.activeSelectionForeground": p["accent"],
        "breadcrumbPicker.background": p["surface"],
        "statusBar.background": p["paper"],
        "statusBar.foreground": p["fg"],
        "statusBar.border": p["rule"],
        "statusBar.noFolderBackground": p["paper"],
        "statusBar.debuggingBackground": p["warn"],
        "statusBar.debuggingForeground": p["bg"] if dark else p["fg"],
        "statusBarItem.hoverBackground": p["line"],
        "statusBarItem.remoteBackground": p["accent"],
        "statusBarItem.remoteForeground": p["on_accent"],
        "panel.background": p["paper"],
        "panel.border": p["rule"],
        "panelTitle.activeForeground": p["fg"],
        "panelTitle.activeBorder": p["accent"],
        "panelTitle.inactiveForeground": p["muted"],

        "input.background": p["bg"],
        "input.foreground": p["fg"],
        "input.border": p["rule"],
        "input.placeholderForeground": p["comment"],
        "inputOption.activeBorder": p["accent"],
        "inputOption.activeBackground": p["sel"],
        "dropdown.background": p["surface"],
        "dropdown.foreground": p["fg"],
        "dropdown.border": p["rule"],
        "button.background": p["accent"],
        "button.foreground": p["on_accent"],
        "button.hoverBackground": mix(p["accent"], p["fg"], 0.15),
        "button.secondaryBackground": p["surface"],
        "button.secondaryForeground": p["fg"],
        "badge.background": p["sel"],
        "badge.foreground": p["fg"],
        "scrollbarSlider.background": a(p["rule"], "80"),
        "scrollbarSlider.hoverBackground": p["rule"],
        "scrollbarSlider.activeBackground": a(p["muted"], "80"),
        "minimap.selectionHighlight": p["sel"],
        "minimapGutter.addedBackground": p["git_add"],
        "minimapGutter.modifiedBackground": p["git_chg"],
        "minimapGutter.deletedBackground": p["git_del"],

        "gitDecoration.addedResourceForeground": p["git_add"],
        "gitDecoration.untrackedResourceForeground": p["git_add"],
        "gitDecoration.modifiedResourceForeground": p["git_chg"],
        "gitDecoration.deletedResourceForeground": p["git_del"],
        "gitDecoration.conflictingResourceForeground": p["warn"],
        "gitDecoration.ignoredResourceForeground": p["comment"],

        "terminal.background": p["bg"],
        "terminal.foreground": p["fg"],
        "terminalCursor.foreground": p["fg"],
        "terminal.selectionBackground": p["sel"],
    }
    ansi = ["Black", "Red", "Green", "Yellow", "Blue", "Magenta", "Cyan", "White"]
    for i, c in enumerate(p["term"]):
        colors[f"terminal.ansi{'Bright' if i >= 8 else ''}{ansi[i % 8]}"] = c
    return colors


# ---------------------------------------------------------------- syntax

# TextMate scopes -> nvim groups (first one the scheme defines wins). Specific
# scopes beat general ones in VS Code regardless of order.
TOKENS = [
    (["comment", "punctuation.definition.comment"], ["@comment", "Comment"]),
    (["variable", "variable.other", "variable.other.readwrite"], ["@variable"]),
    (["variable.parameter", "meta.parameter variable"], ["@variable.parameter"]),
    (["variable.language", "variable.parameter.function.language.special.self",
      "variable.language.this", "variable.language.self"], ["@variable.builtin"]),
    (["variable.other.property", "variable.other.member", "variable.other.object.property",
      "support.variable.property", "meta.object-literal.key", "support.type.property-name",
      "entity.name.variable.field"], ["@property", "@variable.member"]),

    (["keyword", "keyword.control", "keyword.other", "storage.type", "keyword.other.using",
      "keyword.other.typedef", "storage.type.class", "storage.type.struct", "storage.type.enum",
      "storage.type.namespace", "storage.type.template"], ["@keyword", "Keyword"]),
    (["storage.modifier", "keyword.other.static"], ["@keyword.modifier", "StorageClass"]),
    (["storage.type.function", "keyword.function", "keyword.other.fn", "keyword.declaration.function",
      "storage.type.function.python"], ["@keyword.function"]),
    (["keyword.control.conditional", "keyword.control.if", "keyword.control.else",
      "keyword.control.switch", "keyword.control.case", "keyword.control.default"],
     ["@keyword.conditional", "Conditional"]),
    (["keyword.control.loop", "keyword.control.for", "keyword.control.while", "keyword.control.do",
      "keyword.control.break", "keyword.control.continue"], ["@keyword.repeat", "Repeat"]),
    (["keyword.control.flow", "keyword.control.return", "keyword.control.yield", "keyword.control.co_return",
      "keyword.control.co_await", "keyword.control.co_yield"], ["@keyword.return"]),
    (["keyword.control.exception", "keyword.control.trycatch", "keyword.control.try",
      "keyword.control.catch", "keyword.control.throw"], ["@keyword.exception", "Exception"]),
    (["keyword.control.import", "keyword.control.from", "keyword.control.export", "keyword.other.import",
      "keyword.control.as", "keyword.other.use"], ["@keyword.import", "Include"]),
    (["keyword.operator.new", "keyword.operator.delete", "keyword.operator.sizeof",
      "keyword.operator.alignof", "keyword.operator.expression", "keyword.operator.logical.python",
      "keyword.operator.wordlike", "keyword.operator.cast"], ["@keyword.operator"]),
    (["entity.name.label"], ["@label", "Label"]),

    (["keyword.operator", "keyword.operator.assignment", "keyword.operator.arithmetic"],
     ["@operator", "Operator"]),
    (["punctuation", "punctuation.separator", "punctuation.terminator", "punctuation.accessor"],
     ["@punctuation.delimiter", "Delimiter"]),
    (["meta.brace", "punctuation.section", "punctuation.definition.parameters",
      "punctuation.definition.arguments", "punctuation.definition.block"],
     ["@punctuation.bracket", "Delimiter"]),
    (["punctuation.section.embedded", "punctuation.definition.template-expression"],
     ["@punctuation.special"]),

    (["meta.preprocessor", "keyword.control.directive", "punctuation.definition.directive"],
     ["@keyword.directive", "PreProc"]),
    (["keyword.control.directive.include", "keyword.control.directive.import"],
     ["@keyword.import", "Include"]),
    (["entity.name.function.preprocessor", "entity.name.function.macro", "support.function.macro",
      "meta.preprocessor.macro entity.name.function"], ["@constant.macro", "@function.macro", "Macro"]),

    (["string", "string.quoted", "punctuation.definition.string"], ["@string", "String"]),
    (["constant.character", "string.quoted.single.c"], ["@character", "Character"]),
    (["constant.character.escape", "constant.other.placeholder"], ["@string.escape", "SpecialChar"]),
    (["string.regexp"], ["@string.regexp", "@string"]),
    (["constant.numeric", "keyword.other.unit"], ["@number", "Number"]),
    (["constant.language.boolean", "constant.language.true", "constant.language.false"],
     ["@boolean", "Boolean"]),
    (["constant.language", "support.constant"], ["@constant.builtin", "Constant"]),
    (["constant.other", "variable.other.enummember", "constant.other.caps"], ["@constant", "Constant"]),

    (["entity.name.type", "entity.name.class", "entity.name.struct", "entity.name.enum",
      "entity.name.union", "entity.other.inherited-class", "support.class", "support.type",
      "entity.name.type.parameter"], ["@type", "Type"]),
    (["storage.type.primitive", "storage.type.built-in", "storage.type.numeric", "storage.type.string",
      "storage.type.boolean", "entity.name.type.primitive", "entity.name.type.numeric",
      "support.type.primitive", "support.type.builtin"], ["@type.builtin", "@type"]),
    (["entity.name.function.constructor", "meta.function-call.constructor entity.name.function"],
     ["@constructor"]),

    (["entity.name.function", "meta.function-call entity.name.function", "support.function.misc"],
     ["@function.call", "@function", "Function"]),
    (["entity.name.function.member", "meta.method-call entity.name.function"],
     ["@function.method.call", "@function.call"]),
    (["meta.function.definition entity.name.function", "meta.definition.function entity.name.function",
      "meta.definition.method entity.name.function", "entity.name.function.definition",
      "meta.function entity.name.function"], ["@function", "Function"]),
    (["support.function", "support.function.builtin"], ["@function.builtin"]),

    (["entity.name.namespace", "entity.name.scope-resolution", "entity.name.module",
      "entity.name.type.namespace", "entity.name.type.module"], ["@module"]),
    (["meta.decorator", "entity.name.function.decorator", "punctuation.decorator",
      "meta.attribute", "storage.type.annotation"], ["@attribute", "PreProc"]),

    (["entity.name.tag"], ["@tag", "Tag"]),
    (["entity.other.attribute-name"], ["@tag.attribute"]),
    (["punctuation.definition.tag"], ["@tag.delimiter", "Delimiter"]),

    (["markup.heading", "entity.name.section"], ["@markup.heading", "Title"]),
    (["markup.bold"], ["@markup.strong"]),
    (["markup.italic"], ["@markup.italic"]),
    (["markup.inline.raw", "markup.fenced_code.block", "markup.raw"], ["@markup.raw"]),
    (["markup.underline.link", "string.other.link"], ["@markup.link.url"]),
    (["punctuation.definition.list.begin", "markup.list punctuation.definition.list"], ["@markup.list"]),
    (["markup.quote"], ["@markup.quote"]),
    (["invalid", "invalid.illegal"], ["Error"]),
]

# VS Code semantic token selector -> nvim groups (mirrors @lsp.*).
SEMANTIC = [
    ("class", ["@lsp.type.class", "@type"]),
    ("struct", ["@lsp.type.struct", "@type"]),
    ("enum", ["@lsp.type.enum", "@type"]),
    ("type", ["@lsp.type.type", "@type"]),
    ("builtinType", ["@type.builtin", "@type"]),
    ("interface", ["@lsp.type.interface", "@type"]),
    ("typeParameter", ["@lsp.type.typeParameter", "@type"]),
    ("concept", ["@lsp.type.concept", "@type"]),
    ("enumMember", ["@lsp.type.enumMember", "@constant"]),
    ("namespace", ["@lsp.type.namespace", "@module"]),
    ("macro", ["@lsp.type.macro", "@constant.macro", "Macro"]),
    ("parameter", ["@lsp.type.parameter", "@variable.parameter"]),
    ("property", ["@lsp.type.property", "@property"]),
    ("variable", ["@lsp.type.variable", "@variable"]),
    ("function", ["@lsp.type.function", "@function"]),
    ("method", ["@lsp.type.method", "@function.method"]),
    ("function.declaration", ["@lsp.typemod.function.declaration", "@lsp.type.function", "@function"]),
    ("method.declaration", ["@lsp.typemod.method.declaration", "@lsp.type.method", "@function.method"]),
    ("function.defaultLibrary", ["@function.builtin"]),
    ("selfKeyword", ["@variable.builtin"]),
]

STYLES = ("bold", "italic", "underline", "strikethrough")


def font_style(g):
    return " ".join(k for k in STYLES if g.get(k))


def token_colors(s):
    rules = []
    for scopes, names in TOKENS:
        g = s.first(*names)
        if not g:
            continue
        settings = {"fontStyle": font_style(g)}
        if g.get("fg"):
            settings["foreground"] = g["fg"]
        rules.append({"scope": scopes, "settings": settings})
    rules.append({"scope": ["invalid.deprecated"], "settings": {"fontStyle": "strikethrough"}})
    return rules


def semantic_colors(s):
    out = {}
    for selector, names in SEMANTIC:
        g = s.first(*names)
        if g and g.get("fg"):
            out[selector] = {"foreground": g["fg"], **{k: bool(g.get(k)) for k in STYLES}}
    out["*.deprecated"] = {"strikethrough": True}
    return out


# ---------------------------------------------------------------- packaging

def slug(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


CONTENT_TYPES = """<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension=".json" ContentType="application/json"/>
  <Default Extension=".vsixmanifest" ContentType="text/xml"/>
</Types>
"""

DESCRIPTION = "Colorschemes from the Dotfiles nvim config, generated from their nvim highlight groups."

VSIX_MANIFEST = f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011" xmlns:d="http://schemas.microsoft.com/developer/vsx-schema-design/2011">
  <Metadata>
    <Identity Language="en-US" Id="{NAME}" Version="{VERSION}" Publisher="{PUBLISHER}"/>
    <DisplayName>Nvim Themes</DisplayName>
    <Description xml:space="preserve">{DESCRIPTION}</Description>
    <Categories>Themes</Categories>
    <Properties>
      <Property Id="Microsoft.VisualStudio.Code.Engine" Value="^1.80.0"/>
    </Properties>
  </Metadata>
  <Installation>
    <InstallationTarget Id="Microsoft.VisualStudio.Code"/>
  </Installation>
  <Dependencies/>
  <Assets>
    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/>
  </Assets>
</PackageManifest>
"""


def dump(obj):
    return json.dumps(obj, indent=2) + "\n"


def main():
    exported = export()
    files, contributes, failed = {}, [], []
    for (_, _, label), entry in zip(THEMES, exported):
        if entry.get("error"):
            failed.append(f"{entry['name']}: {entry['error']}")
            continue
        s = Scheme(entry)
        p = palette(s)
        path = f"themes/{slug(label)}.json"
        # "(nvim)" keeps them apart from same-named marketplace themes
        # (Catppuccin Mocha, GitHub Dark, ...). VoiceKit exists only here.
        if not label.startswith("VoiceKit"):
            label += " (nvim)"
        files[path] = dump({
            "$schema": "vscode://schemas/color-theme",
            "name": label,
            "type": "dark" if s.dark else "light",
            "semanticHighlighting": True,
            "colors": workbench(p, s.dark),
            "tokenColors": token_colors(s),
            "semanticTokenColors": semantic_colors(s),
        })
        contributes.append({"label": label, "uiTheme": "vs-dark" if s.dark else "vs", "path": f"./{path}"})

    files["package.json"] = dump({
        "name": NAME,
        "displayName": "Nvim Themes",
        "description": DESCRIPTION,
        "version": VERSION,
        "publisher": PUBLISHER,
        "license": "MIT",
        "engines": {"vscode": "^1.80.0"},
        "categories": ["Themes"],
        "contributes": {"themes": contributes},
    })

    themes_dir = HERE / "themes"
    themes_dir.mkdir(exist_ok=True)
    for old in themes_dir.glob("*.json"):  # drop themes removed from THEMES
        if f"themes/{old.name}" not in files:
            old.unlink()
    for rel, text in files.items():
        (HERE / rel).write_text(text)

    # A .vsix is a zip; fixed timestamps keep it byte-identical between builds.
    with zipfile.ZipFile(VSIX, "w", zipfile.ZIP_DEFLATED) as z:
        def add(name, text):
            z.writestr(zipfile.ZipInfo(name, (2024, 1, 1, 0, 0, 0)), text, zipfile.ZIP_DEFLATED)
        add("[Content_Types].xml", CONTENT_TYPES)
        add("extension.vsixmanifest", VSIX_MANIFEST)
        for rel, text in sorted(files.items()):
            add(f"extension/{rel}", text)

    print(f"built {len(contributes)} themes -> {VSIX.relative_to(REPO)}")
    for f in failed:
        print(f"  skipped {f}")


if __name__ == "__main__":
    main()
