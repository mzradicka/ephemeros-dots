#!/usr/bin/env python3
"""Builds Sliver from an installed Lucid.

Same bar, menus, settings and file manager. What changes is when things are
built: Lucid makes every popup at login and keeps them all; here each one is
made when it is first opened and let go a little after it closes.

    build.py <home that has Lucid> <output dir>
"""
import glob, math
import json, os, re, shutil, sys

SRC, OUT = sys.argv[1], sys.argv[2]
SHELL, LUCID, HYPR = (os.path.join(OUT, d) for d in ("shell", "lucid", "hypr"))
for src, dst in (("quickshell", SHELL), ("lucid", LUCID), ("hypr", HYPR)):
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(os.path.join(SRC, ".config", src), dst,
                    ignore=shutil.ignore_patterns("hyprland.lua*", "__pycache__", ".vscode", "*.webp"))
conf = os.path.join(SRC, ".config/hypr/hyprland.lua")
shutil.copy(conf + ".before-sliver" if os.path.exists(conf + ".before-sliver") else conf, os.path.join(HYPR, "hyprland.lua.lucid"))


def read(p): return open(os.path.join(SHELL, p), encoding="utf-8").read()
def write(p, t): open(os.path.join(SHELL, p), "w", encoding="utf-8").write(t)
def sub(t, old, new, n=1, what=""):
    if t.count(old) < 1 or (n and t.count(old) != n):
        sys.exit(f"build: expected {n} of {old[:70]!r} {what}, found {t.count(old)}")
    return t.replace(old, new)


# ---- 1. a home of its own, next to Lucid -----------------------------------
QS = "qs -p ~/.config/sliver/shell"
for base, _, files in os.walk(OUT):
    for f in files:
        p = os.path.join(base, f)
        if f == "build.py" or not re.search(r"\.(qml|js|py|sh|lua|json|conf)$|^(lumen|clock|lens|print)$", f) or os.path.islink(p):
            continue
        t = s = open(p, encoding="utf-8").read()
        t = t.replace(".config/quickshell", ".config/sliver/shell").replace(".config/lucid", ".config/sliver/lucid")
        t = re.sub(r"\.config/hypr(?=[/\"'])(?!/hypridle\.conf|/colors\.conf)", ".config/sliver/hypr", t)
        t = re.sub(r"\bqs ipc call\b", QS + " ipc call", t)
        t = re.sub(r'\["qs", "ipc"', '["qs", "-p", Quickshell.shellDir, "ipc"', t)
        if t != s:
            open(p, "w", encoding="utf-8").write(t)


# ---- 2. features that are switched off are not loaded ----------------------
t = read("shell.qml")
def wrap(t, name, cond):
    m = re.search(r"^    %s \{\n.*?^    \}\n" % name, t, re.S | re.M)
    if not m: sys.exit("build: no " + name)
    body = "".join("    " + l + "\n" if l else "\n" for l in m[0].rstrip("\n").split("\n"))
    return t[:m.start()] + f"    LazyLoader {{\n        active: {cond}\n\n{body}    }}\n" + t[m.end():]
def drop(t, name): return re.sub(r"^    %s \{\n.*?^    \}\n" % name, "", t, count=1, flags=re.S | re.M)
t = wrap(t, "WidgetLayer", "Prefs.widgetsEnabled")
t = wrap(t, "WidgetIpc", "Prefs.widgetsEnabled")
t = wrap(t, "Desktop", "Prefs.desktopIcons || Prefs.desktopMenu && Prefs.widgetsEnabled")
t = wrap(t, "AodWindow", "Prefs.aodEnabled")
# Lucid's updater would write Lucid's files over these
t = drop(drop(t, "WhatsNew"), "UpdateSheet").replace(", whatsNewMod]", "]")
for name, cond in (("Updates", None), ("LiveWall", "Prefs.liveWallpapers"), ("KdeConnect", "Prefs.kdeConnectEnabled")):
    t = re.sub(r"^        void %s\..*\n" % name, f"        if ({cond})\n            void {name}.{'wanted' if name == 'LiveWall' else 'installed'};\n\n" if cond else "", t, flags=re.M)
write("shell.qml", t)
t = read("Updates.qml")
t = sub(t, "        if (root.installing || root.current === \"\")", "        root.openLatest();\n        return ;\n        if (root.installing || root.current === \"\")")
write("Updates.qml", t)


# ---- 3. popups are built when opened ---------------------------------------
p = "lucidbar/BarPill.qml"
t = read(p)
t = sub(t, "    property bool altOpen: false\n", """    property bool altOpen: false
    // true from the moment the panel opens until a while after it has closed;
    // the panel's contents exist only in between
    readonly property bool panelAwake: pill.expanded || panelLinger.running

    Timer {
        id: panelLinger

        interval: 12000
    }

""")
t = sub(t, "    onExpandedChanged: pill.syncFadeTimings()\n", """    onExpandedChanged: {
        if (pill.expanded)
            panelLinger.stop();
        else
            panelLinger.restart();
        pill.syncFadeTimings();
    }
""")
write(p, t)

def block(t, prop):
    """(start, body start, body end, end) of `    prop: [ ... ]`"""
    a = t.index(f"\n    {prop}: [\n") + 1
    b = t.index("\n", a) + 1
    e = t.index("\n    ]\n", b) + 1
    return a, b, e, e + len("    ]\n")

def uncomma(s):
    """drops the commas between the list's own items, wherever they are indented"""
    depth, i = 0, 0
    while i < len(s):
        c = s[i]
        if s.startswith("//", i): 
            j = s.find("\n", i); j = len(s) if j < 0 else j
            yield s[i:j]; i = j; continue
        if c in "\"'`":
            j = i + 1
            while s[j] != c: j += 2 if s[j] == "\\" else 1
            yield s[i:j + 1]; i = j + 1; continue
        if c in "{[(": depth += 1
        elif c in "}])": depth -= 1
        if not (c == "," and depth == 0): yield c
        i += 1

def lazy_panel(p, ids, refs, lite=None, extra=()):
    """ids: what the module reads from inside its panel. refs: exact edits outside it."""
    t = read(p)
    a, b, e, z = block(t, "panelContent")
    inner = "".join("    " * 2 + l + "\n" if l else "\n" for l in t[b:e].rstrip("\n").split("\n"))
    # list items were separated by commas; children of an Item are not
    inner = "".join(uncomma(inner))
    out = "".join(f"                readonly property var x_{i}: {i}\n" for i in ids)
    new = (f"    panelContent: [\n        Loader {{\n            id: panelLoader\n\n            anchors.fill: parent\n"
           f"            active: root.panelAwake\n\n            sourceComponent: Item {{\n{out}\n{inner}            }}\n\n        }}\n    ]\n")
    head, tail = t[:a], t[z:]
    for old, repl in refs:
        n = head.count(old) + tail.count(old)
        if n < 1: sys.exit(f"build: {p}: {old!r} not found")
        head, tail = head.replace(old, repl), tail.replace(old, repl)
    props = "".join(f"    readonly property var {i}: panelLoader.item ? panelLoader.item.x_{i} : {(lite or {}).get(i, 'null')}\n" for i in ids)
    write(p, head + props + "".join(extra) + "\n" + new + tail)

lazy_panel("lucidbar/System.qml",
    ["mainColumn", "blockRepeater", "wifiPanel", "btPanel", "nightPanel", "powerPanel", "outputList", "powerList"],
    [(f"return {i}.implicitHeight + root.viewChrome", f"return ({i} ? {i}.implicitHeight : 0) + root.viewChrome") for i in ("wifiPanel", "btPanel", "outputList", "powerList", "powerPanel", "nightPanel", "mainColumn")]
    + [("return blockRepeater.count > 0 ?", "return blockRepeater && blockRepeater.count > 0 ?")],
    lite={"wifiPanel": "wifiLite", "btPanel": "btLite"},
    extra=["""
    // what the face shows of the network and bluetooth while the panel, which
    // works out the rest, is not there
    QtObject {
        id: wifiLite

        readonly property var devices: Networking.devices.values
        readonly property var wifiDevice: wifiLite.devices.find((d) => d.type === DeviceType.Wifi) || null
        readonly property var wiredDevice: wifiLite.devices.find((d) => d.type === DeviceType.Wired) || null
        readonly property bool primaryIsEthernet: !!wifiLite.wiredDevice && wifiLite.wiredDevice.connected
        readonly property bool wifiConnected: !!wifiLite.wifiDevice && wifiLite.wifiDevice.connected
        readonly property bool connecting: !!wifiLite.wifiDevice && wifiLite.wifiDevice.state === ConnectionState.Connecting
        readonly property var activeNetwork: wifiLite.wifiDevice ? (wifiLite.wifiDevice.networks.values.find((n) => n.connected) || null) : null
        readonly property real signalStrength: {
            const s = wifiLite.activeNetwork ? wifiLite.activeNetwork.signalStrength || 0 : 0;
            return s <= 1 ? s * 100 : s;
        }
        readonly property var nearbyNetworks: []
        readonly property string statusText: wifiLite.activeNetwork ? wifiLite.activeNetwork.name : ""
        readonly property real implicitHeight: 0

        function connectivityLabel() { return ""; }
        function strengthLabel(s) { return ""; }
    }

    QtObject {
        id: btLite

        readonly property var connectedDevices: Bluetooth.defaultAdapter ? Bluetooth.defaultAdapter.devices.values.filter((d) => d.connected) : []
        readonly property var pairedDevices: []
        readonly property bool anyConnecting: false
        readonly property bool discovering: false
        readonly property string label: ""
        readonly property real implicitHeight: 0

        function getBatteryText(d) { return ""; }
    }
"""])

lazy_panel("lucidbar/Mpris.qml", ["playerColumn", "trackHitArea", "shazamColumn", "lyricsColumn"],
    [(f"{i}.implicitHeight", f"({i} ? {i}.implicitHeight : 0)") for i in ("playerColumn", "lyricsColumn", "shazamColumn")]
    + [("!trackHitArea.dragging", "!(trackHitArea && trackHitArea.dragging)")])
lazy_panel("lucidbar/Clock.qml", ["tabsBar"], [("root.pad + tabsBar.height", "root.pad + (tabsBar ? tabsBar.height : 0)")])
lazy_panel("lucidbar/SysTray.qml", ["panelFlick", "panelCol", "rowsCol", "rowsRep"],
    [("panelScrolls: panelFlick.contentHeight", "panelScrolls: !!panelFlick && panelFlick.contentHeight"),
     ("root.maxPanelHeight, panelCol.implicitHeight", "root.maxPanelHeight, (panelCol ? panelCol.implicitHeight : 0)"),
     ("for (let i = 0; i < rowsRep.count; i++)", "for (let i = 0; rowsRep && i < rowsRep.count; i++)")])
lazy_panel("lucidbar/Notifications.qml", ["mainColumn", "headerRow", "shadeList", "footerRow"],
    [("chromeHeight: headerRow.height", "chromeHeight: !headerRow || !footerRow || !mainColumn ? 0 : headerRow.height"),
     ("root.maxPanelHeight, mainColumn.implicitHeight", "root.maxPanelHeight, (mainColumn ? mainColumn.implicitHeight : 0)"),
     ("        if (root.expanded)\n            shadeList.contentY = 0;", "        if (root.expanded && shadeList)\n            shadeList.contentY = 0;")])
for m, i in (("SessionMenu", "panelColumn"), ("Privacy", "panelColumn"), ("ActiveWindow", "panelColumn")):
    lazy_panel(f"lucidbar/{m}.qml", [i], [(f"{i}.implicitHeight", f"({i} ? {i}.implicitHeight : 0)")])

# the workspace overview is not a BarPill, so it gets the same by hand
p = "lucidbar/Workspaces.qml"
t = read(p)
a = t.index("            Item {\n                id: expandedFace\n")
b = t.index("                Item {\n                    id: keyCatcher\n", a)
e = t.index("                // the bar is mirrored on the bottom edge; the content stands upright.\n                // the sliding card", b)
inner = "".join("        " + l + "\n" if l else "\n" for l in t[b:e].rstrip("\n").split("\n"))
new = ("                Loader {\n                    id: overviewBody\n\n                    anchors.fill: parent\n"
       "                    active: root.expanded || overviewLinger.running\n\n                    sourceComponent: Item {\n"
       "                        readonly property var x_keyCatcher: keyCatcher\n                        readonly property var x_thumbRepeater: thumbRepeater\n\n"
       + inner + "                    }\n\n                }\n\n")
t = t[:b] + new + t[e:]
t = sub(t, "            const item = thumbRepeater.itemAt(i);", "            const item = overviewBody.item ? overviewBody.item.x_thumbRepeater.itemAt(i) : null;")
t = sub(t, "            keyCatcher.forceActiveFocus();\n        }\n", "            overviewLinger.stop();\n            if (overviewBody.item)\n                overviewBody.item.x_keyCatcher.forceActiveFocus();\n\n        } else {\n            overviewLinger.restart();\n        }\n")
t = sub(t, "    Component.onCompleted: {\n        root.syncWindowModel();", "\n    Timer {\n        id: overviewLinger\n\n        interval: 12000\n    }\n\n    Component.onCompleted: {\n        root.syncWindowModel();")
write(p, t)

# ---- 4. the cyberpunk look, and no wasted space -----------------------------
HERE = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(LUCID, "themes/cyberpunk"), exist_ok=True)
shutil.copy(os.path.join(HERE, "seed/cyberpunk.json"), os.path.join(LUCID, "themes/cyberpunk/quickshell.json"))
t = read("Prefs.qml")
t = sub(t, '    readonly property var builtinThemes: [\n', '    readonly property var builtinThemes: [\n        { "id": "cyberpunk", "name": I18n.tr("Cyberpunk"), "desc": I18n.tr("Scrap metal, blood red and acid yellow"), "swatchBg": "#171118", "swatchAccent": "#e3d22e" },\n')
write("Prefs.qml", t)
p = "lucidprefs/prefs.json"
# a Lucid that was never opened has no settings yet
prefs = json.loads(read(p)) if os.path.exists(os.path.join(SHELL, p)) else {}
prefs.update(json.load(open(os.path.join(HERE, "seed/prefs.json"))))
write(p, json.dumps(prefs, indent=4))

def edit(path, *pairs):
    with open(path, encoding="utf-8") as f: t = f.read()
    for old, new in pairs: t = sub(t, old, new, what="in " + path)
    with open(path, "w", encoding="utf-8") as f: f.write(t)
edit(os.path.join(HYPR, "modules/decorations.lua"),
     ("gaps_in = 2,", "gaps_in = 0,"), ("gaps_out = 20,", "gaps_out = 0,"), ("rounding       = 25,", "rounding       = 0,"),
     # windows meet edge to edge, a thin line telling which has the keyboard
     # the accent on the focused window, plain ink round the rest
     ('role(json, "outline_variant", "44474f")', 'role(json, "shadow", "140d1c")'))
# a lighter blur, for small graphics chips; whatever it was set to before
p = os.path.join(HYPR, "modules/decorations.lua"); t = open(p, encoding="utf-8").read()
t = re.sub(r"(\bsize\s*=\s*)9,(\s*passes\s*=\s*)3,", r"\g<1>5,\g<2>2,", t)
open(p, "w", encoding="utf-8").write(t)

# the launcher always grows out of the screen edge, whatever the dock is doing
t = read("luciddocks/Dock.qml")
t = sub(t, "dockWindow.launcherFromHidden = !dockWindow.dockWanted;", "dockWindow.launcherFromHidden = true;")
write("luciddocks/Dock.qml", t)

# drawn, not glass: ink outlines, a colour plate printed a little off register
# behind each panel, halftone in its corner. Settings > General has the switch
os.makedirs(os.path.join(SHELL, "assets"), exist_ok=True)
shutil.copy(os.path.join(HERE, "seed/halftone.png"), os.path.join(SHELL, "assets/halftone.png"))
for f in ("InkDots.qml", "InkNotch.qml"): shutil.copy(os.path.join(HERE, "qml", f), SHELL)
write("lucidbar/blur.json", '{\n    "value": 0\n}\n')
t = read("Prefs.qml")
t = sub(t, "    property alias cornerScale: s.cornerScale\n", "    property alias cornerScale: s.cornerScale\n    property alias inkStyle: s.inkStyle\n")
t = sub(t, '        "cornerScale": 1,\n', '        "cornerScale": 1,\n        "inkStyle": true,\n')
t = sub(t, "            property real cornerScale: 1\n", "            property real cornerScale: 1\n            property bool inkStyle: true\n")
write("Prefs.qml", t)

for p in ("Theme.qml", "lucidbar/Theme.qml"):
    t = read(p)
    t = sub(t, "            property real cornerScale: 1\n", "            property real cornerScale: 1\n            property bool inkStyle: true\n")
    t = sub(t, "    readonly property color bgOpaque: root.mContainer\n", """    readonly property color bgOpaque: root.mContainer
    readonly property bool inked: pf.inkStyle === undefined ? true : pf.inkStyle
    readonly property color ink: m.shadow !== "" && !root.isLight ? m.shadow : "#140d1c"
    // panels, and the smaller things on them
    readonly property real inkW: root.inked ? Math.max(2, root.dp(3)) : 0
    readonly property real inkS: root.inked ? Math.max(1.5, root.dp(2)) : 0
    readonly property int plate: root.inked ? Math.max(3, root.dp(5)) : 0
    readonly property color plateColor: root.cSecondary
""")
    # the palette's own colours, not ones derived from the accent's hue
    for name, raw in (("fgOnFill", "ink"), ("accentContainer", "cPrimaryContainer"), ("fgAccentContainer", "cOnPrimaryContainer"), ("secondary", "cSecondary"), ("tertiary", "cTertiary"), ("subtextDim", "cOnSurfaceVariant"), ("outline", "cOutline")):
        t, n = re.subn(r"(    readonly property color %s: )(.*)\n" % name, lambda x: f"{x[1]}root.inked ? root.{raw} : ({x[2]})\n", t, count=1)
        if n != 1: sys.exit("build: " + name)
    # lettering: a brush heavier than print
    t = sub(t, '"wght": Math.round((wght || 400) / 25) * 25,', '"wght": Math.min(1000, Math.round((wght || 400) / 25) * 25 + (root.inked ? 150 : 0)),')
    write(p, t)

INK = "border.width: %s\n%sborder.color: %s\n"
def inked(p, anchor, width="Theme.inkW", color="Theme.ink", n=1):
    t = read(p)
    pad = re.match(r" *", anchor)[0]
    write(p, sub(t, anchor, anchor + pad + INK % (width, pad, color), n, "in " + p))

# the bar's islands and what opens out of them
t = read("lucidbar/BarPill.qml")
t = sub(t, "    Rectangle {\n        id: shell\n", """    Rectangle {
        visible: Theme.inked && shell.visible && !Prefs.barFull && pill.shown !== false
        x: shell.x + (pill.anyOpen ? Theme.plate : Theme.plate / 2)
        y: shell.y + (pill.anyOpen ? Theme.plate : Theme.plate / 2)
        width: shell.width
        height: shell.height
        radius: shell.radius
        color: pill.anyOpen ? Theme.plateColor : Theme.ink
    }

    Rectangle {
        id: shell
""")
t = sub(t, "        radius: pill.cornerRadius\n        // opened in place", "        radius: pill.cornerRadius\n        border.width: Prefs.barFull ? 0 : (pill.anyOpen ? Theme.inkW : Theme.inkS)\n        border.color: Theme.ink\n        // opened in place")
t = sub(t, "        // the panel below the strip. it starts", "        InkDots {\n            visible: Theme.inked && !Theme.grit && pill.anyOpen\n        }\n\n        // the panel below the strip. it starts")
# its own surface clips already; this one would cut the plate off
t = sub(t, "    clip: !pill.popupMode && pill.anyOpen", "    clip: !Theme.inked && !pill.popupMode && pill.anyOpen")
write("lucidbar/BarPill.qml", t)
t = read("lucidbar/Workspaces.qml")
t = sub(t, "            radius: root.cornerRadius\n            topLeftRadius: root.joinLeft && !root.apart", "            radius: root.cornerRadius\n            border.width: Prefs.barFull ? 0 : (root.expanded ? Theme.inkW : Theme.inkS)\n            border.color: Theme.ink\n            topLeftRadius: root.joinLeft && !root.apart")
t = sub(t, "        clip: true\n        radius: Prefs.barPillRadius\n", "        clip: true\n        radius: Prefs.barPillRadius\n        border.width: Prefs.barFull ? 0 : Theme.inkS\n        border.color: Theme.ink\n")
write("lucidbar/Workspaces.qml", t)

# the dock and the launcher
t = read("luciddocks/Dock.qml")
t = sub(t, "        // split, the islands below paint it\n", """        border.width: dockWindow.splitDrawn || dockWindow.renderAsNotch ? 0 : Theme.inkW
        border.color: Theme.ink
        // split, the islands below paint it
""")
t = sub(t, "    Rectangle {\n        id: shell\n", """    // the plate behind it, and the whole of it when it stands on the edge
    Rectangle {
        visible: Theme.inked && shell.visible && !dockWindow.splitDrawn && !dockWindow.renderAsNotch
        x: dockWindow.paintX + Theme.plate
        y: dockWindow.paintY + Theme.plate
        width: dockWindow.paintW
        height: dockWindow.paintH
        radius: shell.radius
        color: Theme.plateColor
    }

    InkNotch {
        visible: Theme.inked && shell.visible && dockWindow.renderAsNotch
        x: dockWindow.paintX + Theme.plate
        y: dockWindow.paintY - Theme.plate
        width: dockWindow.paintW
        height: dockWindow.paintH + Theme.plate
        sweep: Math.min(Theme.dp(Prefs.dockNotchFlare), Math.max(0, height - shell.radius))
        corner: shell.radius
        fill: Theme.plateColor
        ink: 0
    }

    InkNotch {
        z: shell.z + 1
        visible: Theme.inked && shell.visible && dockWindow.renderAsNotch
        x: dockWindow.paintX
        y: dockWindow.paintY
        width: dockWindow.paintW
        height: dockWindow.paintH
        sweep: Math.max(0, Math.min(Theme.dp(Prefs.dockNotchFlare), Math.floor(dockWindow.paintH - shell.radius)))
        corner: shell.radius
    }

    Rectangle {
        id: shell
""")
t = sub(t, "        Component.onCompleted: readyTimer.start()\n\n        HoverHandler {\n            id: shellHover\n", "        Component.onCompleted: readyTimer.start()\n\n        InkDots {\n            visible: Theme.inked && dockWindow.menuInDock\n        }\n\n        HoverHandler {\n            id: shellHover\n")
write("luciddocks/Dock.qml", t)

# every other panel, card and pop-up
for p in ("lucidbar/SysTray.qml", "lucidbar/System.qml", "lucidmoji/MojiFace.qml", "luciddocks/ContextMenu.qml", "luciddocks/StackPopup.qml", "lucidkeys/KeyboardFace.qml",
          "lucidosd/Osd.qml", "lucidpolkit/AuthCard.qml", "lucidosd/Toast.qml", "lucidswitch/Switcher.qml", "luciddocks/Dock.qml"):
    t = read(p)
    t, n = re.subn(r"^( +)color: Theme\.bg\n(?! +border)", lambda x: f"{x[0]}{x[1]}{INK % ('Theme.inkW', x[1], 'Theme.ink')}", t, flags=re.M)
    write(p, t)
# and the controls on them
for p, old, w in (("lucidprefs/M3Button.qml", '        border.width: btn.variant === "outlined" ? 1 : 0\n        border.color: Theme.outlineStrong\n', '        border.width: btn.variant === "text" ? 0 : (Theme.inked ? Theme.inkS : (btn.variant === "outlined" ? 1 : 0))\n        border.color: Theme.inked ? Theme.ink : Theme.outlineStrong\n'),
                  ("lucidui/Button.qml", '        border.width: btn.variant === "outlined" && !btn.selected ? 1 : 0\n        border.color: btn.disabled', '        border.width: box.color.a > 0.5 && Theme.inked ? Theme.inkS : (btn.variant === "outlined" && !btn.selected ? 1 : 0)\n        border.color: Theme.inked && box.color.a > 0.5 ? Theme.ink : btn.disabled'),
                  ("lucidui/IconButton.qml", '        border.width: ib.variant === "outlined" && !ib.on ? 1 : 0\n        border.color: Theme.outline\n', '        border.width: box.color.a > 0.5 && Theme.inked ? Theme.inkS : (ib.variant === "outlined" && !ib.on ? 1 : 0)\n        border.color: Theme.inked && box.color.a > 0.5 ? Theme.ink : Theme.outline\n'),
                  ("lucidui/Switch.qml", "        border.width: sw.checked ? 0 : 2\n        border.color: Theme.outlineStrong\n", "        border.width: Theme.inked ? Theme.inkS : (sw.checked ? 0 : 2)\n        border.color: Theme.inked ? Theme.ink : Theme.outlineStrong\n"),
                  ("lucidui/Slider.qml", None, None)):
    t = read(p)
    if old: t = sub(t, old, w)
    else:
        t = sub(t, "        color: sl.activeColor\n        visible: width > 0.5 && !sl.wavy\n", "        color: sl.activeColor\n        border.width: Theme.inkS\n        border.color: Theme.ink\n        visible: width > 0.5 && !sl.wavy\n")
        t = sub(t, "        color: sl.inactiveColor\n        visible: width > 0.5\n", "        color: sl.inactiveColor\n        border.width: sl.wavy ? 0 : Theme.inkS\n        border.color: Theme.ink\n        visible: width > 0.5\n")
    write(p, t)
inked("luciddocks/LauncherHead.qml", "        color: Theme.accent\n        visible: head.activeEntry !== null\n", "Theme.inkS")
inked("luciddocks/LauncherList.qml", "        color: Theme.withBlur(Theme.primaryContainer)\n        visible: list.hasSelection\n", "Theme.inkS")
inked("luciddocks/LauncherFace.qml", "        color: searchBar.typing ? Theme.withBlur(Theme.surfaceHighest) : Theme.withBlur(Theme.surfaceHigh)\n", "Theme.inkS")
inked("lucidcc/CcSmallTile.qml", '        color: st.shape !== "" ? "transparent" : (st.checked ? Theme.primary : Theme.withBlur(Theme.surfaceHighest))\n', 'st.shape !== "" ? 0 : Theme.inkS')
t = read("lucidcc/CcBigTile.qml")
t = sub(t, "    border.width: tile.outline ? Math.max(1, Theme.dp(1.5)) : 0\n    border.color: tile.checked ? Theme.primary : Theme.outline\n", "    border.width: Theme.inked ? Theme.inkS : (tile.outline ? Math.max(1, Theme.dp(1.5)) : 0)\n    border.color: Theme.inked ? Theme.ink : (tile.checked ? Theme.primary : Theme.outline)\n")
write("lucidcc/CcBigTile.qml", t)
inked("lucidcc/CcLyingSlider.qml", "        radius: ls.outside ? height / 2 : (ls.bold ? Theme.rad(16) : Theme.rad(12))\n        color: Theme.withBlur(Theme.surfaceHighest)\n", "Theme.inkS")
inked("lucidcc/CcBlock.qml", "        radius: Theme.shapeLgInc\n        color: Theme.withBlur(Theme.surfaceHigh)\n", "Theme.inkS")
inked("luciddocks/DockItem.qml", "            color: Theme.withBlur(Theme.bgTile)\n", "Theme.inkS")
t = read("lucidnotif/NotifPopupCard.qml")
t = sub(t, "        border.width: popupCard.borderColor.a > 0 ? 1 : 0\n        border.color: popupCard.borderColor\n", "        border.width: Theme.inked && popupCard.surfaceColor.a > 0.5 ? Theme.inkW : (popupCard.borderColor.a > 0 ? 1 : 0)\n        border.color: Theme.inked && popupCard.surfaceColor.a > 0.5 ? Theme.ink : popupCard.borderColor\n")
t = sub(t, "    Rectangle {\n        anchors.fill: parent\n        radius: popupCard.radius\n", """    Rectangle {
        visible: Theme.inked && popupCard.surfaceColor.a > 0.5
        x: Theme.plate
        y: Theme.plate
        width: parent.width
        height: parent.height
        radius: popupCard.radius
        color: Theme.plateColor
    }

    Rectangle {
        anchors.fill: parent
        radius: popupCard.radius
""")
write("lucidnotif/NotifPopupCard.qml", t)
# the clock panel's cards
for p in ("ClockToday", "ClockCalendar", "ClockStopwatch", "ClockTimers", "ClockWorld"):
    p = f"lucidbar/{p}.qml"; t = read(p)
    t, n = re.subn(r"^( +)radius: Theme\.shapeXl\n +color: .*\n(?! +border)", lambda x: f"{x[0]}{x[1]}{INK % ('Theme.inkS', x[1], 'Theme.ink')}", t, flags=re.M)
    if not n: sys.exit("build: " + p)
    write(p, t)
inked("lucidbar/Notifications.qml", "                        color: overflowArea.containsMouse ? Theme.withBlur(Theme.bgActive) : Theme.withBlur(Theme.bg)\n", "Theme.inkS")
# the soft shapes behind the clock, the weather and the power menu
t = read("lucidui/MaterialShape.qml")
t = sub(t, '        strokeColor: "transparent"\n        strokeWidth: 0\n', '        strokeColor: Theme.inked && ms.color.a > 0.5 ? Theme.ink : "transparent"\n        strokeWidth: Theme.inked && ms.color.a > 0.5 ? Math.min(Theme.inkW, ms.width / 14) : 0\n        joinStyle: ShapePath.RoundJoin\n')
write("lucidui/MaterialShape.qml", t)

t = read("lucidprefs/GeneralPage.qml")
i = t.index('            title: I18n.tr("Corner rounding")')
j = t.index("            showDivider: false\n", i); t = t[:j] + t[j + len("            showDivider: false\n"):]
k = t.index("\n        }\n\n    }\n", i) + len("\n        }\n")
t = t[:k] + """
        SettingRow {
            title: I18n.tr("Drawn in ink")
            description: I18n.tr("Thick outlines, off-register colour behind the panels, halftone dots and heavier lettering, like a printed comic.")
            showDivider: false

            M3Switch {
                checked: Prefs.inkStyle
                onToggled: (v) => {
                    return Prefs.inkStyle = v;
                }
            }

        }
""" + t[k:]
write("lucidprefs/GeneralPage.qml", t)

# an icon set to go with it: the flat one, in four colours, outlined
s = json.loads(read("lucidicons/themes/gravity-simplified.json"))
s["id"], s["name"] = "inked", "Inked"
write("lucidicons/themes/inked.json", json.dumps(s, separators=(",", ":")))
t = read("lucidicons/LucidIcons.qml")
t = sub(t, '        "blurb": I18n.tr("The same icons in flat tones")\n    }]', '        "blurb": I18n.tr("The same icons in flat tones")\n    }, {\n        "id": "inked",\n        "name": I18n.tr("Inked"),\n        "blurb": I18n.tr("Flat comic colours with a drawn outline")\n    }]')
t = sub(t, "    function tone(key) {\n", """    // the inked set: four flat inks shared out over the apps, each with the shade
    // a colourist would give it, and black or paper for what is drawn on top
    readonly property var inks: [
        [Theme.cPrimary, "#f0922e"], [Theme.cSecondary, "#a32a52"], [Theme.cTertiary, "#22707f"], ["#a996e0", "#6450a3"]
    ]
    readonly property var inkOf: ({
        "app-terminal": 3, "app-browser": 2, "app-settings": 3, "app-music": 1, "app-lumen": 0, "app-lucid-settings": 0, "app-clock": 2, "app-files": 0,
        "brand-firefox": 1, "brand-zen": 1, "brand-vscodium": 2, "brand-spotify": 2, "brand-discord": 3, "brand-steam": 3, "brand-github": 3
    })

    function isInked(set) {
        return (set || root.set) === "inked";
    }

    function inkTone(key, slot) {
        var i = key.lastIndexOf("-"), fam = key.slice(0, i), t = Number(key.slice(i + 1));
        var app = slot.indexOf("app-") === 0 || slot.indexOf("brand-") === 0;
        var n = 0;
        if (app && root.inkOf[slot] !== undefined) {
            n = root.inkOf[slot];
        } else if (app) {
            for (var c = 0; c < slot.length; c++)
                n = (n * 31 + slot.charCodeAt(c)) % 9973;
            n = n % 4;
        }
        var own = root.inks[n];
        if (fam === "container")
            return t >= 20 ? own[0] : own[1];

        // what the icon stands on: a sheet of paper, or a tile in its colour
        var parts = root.slots[slot] || [];
        var paper = parts.length > 0 && String(parts[0].fill || "").indexOf("neutral") === 0;
        if (fam === "neutral") {
            if (app && !paper)
                return t >= 60 ? Theme.ink : "#fff3dc";

            return t >= 85 ? "#fff3dc" : (t >= 65 ? "#d9b9c4" : (t >= 45 ? own[1] : Theme.ink));
        }
        if (fam === "error")
            return Theme.cSecondary;

        // on a tile of its own colour a glyph in that colour would vanish
        var tiled = parts.some((p) => String(p.fill || "").indexOf("container") === 0);
        if (tiled)
            return Theme.ink;

        return t >= 65 ? Qt.tint(own[0], "#40fff3dc") : (t >= 45 ? own[0] : own[1]);
    }

    function tone(key) {
""")
write("lucidicons/LucidIcons.qml", t)
t = read("lucidicons/TonalIcon.qml")
t = t.replace("LucidIcons.tone(", "icon.toneOf(")
t = sub(t, "    readonly property bool moving: icon.hovered", """    readonly property bool inked: LucidIcons.isInked(icon.set)

    function toneOf(key) {
        return icon.inked ? LucidIcons.inkTone(key, icon.slot) : LucidIcons.tone(key);
    }

    readonly property bool moving: icon.hovered""")
t = sub(t, '                        strokeWidth: -1\n                        strokeColor: "transparent"\n', """                        // glyphs already in ink stay as they are
                        readonly property bool line: icon.inked && part.opacity > 0.9 && !Qt.colorEqual(fillColor, Theme.ink)

                        strokeWidth: line ? 2.4 : -1
                        strokeColor: line ? Theme.ink : "transparent"
                        joinStyle: ShapePath.RoundJoin
""")
write("lucidicons/TonalIcon.qml", t)

# ---- 5. a number key always takes you to that workspace ---------------------
# also from a special one (Spotify, the scratchpad) that lies over the very
# workspace asked for, where Hyprland itself sees nothing to change
edit(os.path.join(HYPR, "modules/specials.lua"), ("-- the scratchpad key also puts away", """function M.go(n)
    return function()
        local up = hl.get_active_special_workspace()
        if up then
            hl.dispatch(hl.dsp.workspace.toggle_special((up.name:gsub("^special:", ""))))
        end
        hl.dispatch(hl.dsp.focus({ workspace = n }))
    end
end

-- the scratchpad key also puts away"""))
p = os.path.join(LUCID, "keybinds.json")
binds = json.load(open(p))
for b in binds["binds"]:
    if b.get("id") == "ws-focus": b["lua"] = "specials.go({n})"
    if b.get("id") in ("ws-scroll-next", "ws-scroll-prev"): b["lua"] = 'specials.go("%s")' % ("e+1" if b["id"].endswith("next") else "e-1")
json.dump(binds, open(p, "w"), indent=2, ensure_ascii=False)
p = os.path.join(HYPR, "lucid-specials.lua")
if os.path.exists(p): edit(p, ("hide_on_switch = false", "hide_on_switch = true"))

# the small apps come back as themselves after a crash too, not as a second shell
for app in ("lucidlumen/lumen", "lucidclock/clock", "lucidlens/lens", "lucidprint/print"):
    t = read(app)
    t, n = re.subn(r'^(entry=\$\(dirname "\$here"\)/\w+\.qml)\n', r'\1\nexport QS_CONFIG_PATH=$entry\n', t, count=1, flags=re.M)
    if n != 1: sys.exit("build: " + app)
    write(app, t)

# ---- 5b. drawn by hand: over the ink look, for the palette it was painted for
shutil.copytree(os.path.join(HERE, "seed/grit"), os.path.join(SHELL, "assets/grit"), dirs_exist_ok=True)
shutil.copy(os.path.join(HERE, "qml/Grit.qml"), SHELL)
for p in ("Theme.qml", "lucidbar/Theme.qml"):
    t = read(p)
    t = sub(t, "    // panels, and the smaller things on them\n", """    // the rough artwork is painted in the cyberpunk palette, and comes with it
    readonly property bool grit: root.inked && !root.isLight && String(m.shadow).toLowerCase() === "#0a080a"
    property int plates: 0
    // panels, and the smaller things on them
""")
    t = sub(t, "    readonly property int radiusPill: 999\n", "    readonly property int radiusPill: root.grit ? 0 : 999\n")
    t = sub(t, "    readonly property int shapeFull: 999\n", "    readonly property int shapeFull: root.grit ? 0 : 999\n")
    write(p, t)
t = read("lucidui/LText.qml")
t = sub(t, "    verticalAlignment: Text.AlignVCenter\n", "    verticalAlignment: Text.AlignVCenter\n    font.capitalization: Theme.grit && /^(label|title|headline|display)/.test(t.role) ? Font.AllUppercase : Font.MixedCase\n")
write("lucidui/LText.qml", t)
t = read("InkDots.qml"); write("InkDots.qml", sub(t, "visible: Theme.inked", "visible: Theme.inked && !Theme.grit"))

# the launcher: a machine standing on the edge, plugged into the floor
t = read("luciddocks/Dock.qml")
t = t.replace("        visible: Theme.inked && shell.visible && ", "        visible: Theme.inked && !Theme.grit && shell.visible && ")
t = sub(t, "            visible: Theme.inked && dockWindow.menuInDock\n        }\n", """            visible: Theme.inked && !Theme.grit && dockWindow.menuInDock
        }

        Item {
            anchors.fill: parent
            anchors.margins: Theme.dp(9)
            anchors.topMargin: Theme.dp(44)
            anchors.bottomMargin: Theme.dp(70)
            clip: true
            // steps back while there is something to read over it
            opacity: dockWindow.filterQuery !== "" || dockWindow.mode !== "apps" ? 0.45 : 1
            visible: Theme.grit && dockWindow.menuInDock && !dockWindow.shownPicker

            Image {
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.topMargin: -Theme.dp(26)
                source: Theme.grit ? Quickshell.shellPath("assets/grit/figure.png") : ""
            }

        }
""")
t = sub(t, "        color: dockWindow.splitDrawn ? \"transparent\" : Theme.bg\n", "        color: dockWindow.splitDrawn || Theme.grit ? \"transparent\" : Theme.bg\n")
t = sub(t, "        border.width: dockWindow.splitDrawn || dockWindow.renderAsNotch ? 0 : Theme.inkW\n", "        border.width: dockWindow.splitDrawn || dockWindow.renderAsNotch || Theme.grit ? 0 : Theme.inkW\n")
t = sub(t, "    // the plate behind it, and the whole of it when it stands on the edge\n", """    Item {
        id: gritFrame

        readonly property bool machine: dockWindow.renderAsNotch

        visible: Theme.grit && shell.visible && !dockWindow.splitDrawn
        x: dockWindow.paintX
        y: dockWindow.paintY
        width: dockWindow.paintW
        height: dockWindow.paintH

        Image {
            x: Theme.dp(9) - width
            y: Theme.dp(22)
            visible: gritFrame.machine && gritFrame.height > Theme.dp(150)
            source: Theme.grit ? Quickshell.shellPath("assets/grit/cables-l.png") : ""
        }

        Image {
            x: parent.width - Theme.dp(9)
            y: Theme.dp(10)
            visible: gritFrame.machine && gritFrame.height > Theme.dp(150)
            source: Theme.grit ? Quickshell.shellPath("assets/grit/cables-r.png") : ""
        }

        // run on past the screen's edge, so it stands in the floor and not on it
        Grit {
            x: -Theme.dp(4)
            y: -Theme.dp(4)
            width: parent.width + Theme.dp(8)
            height: gritFrame.machine ? Math.max(260, parent.height + Theme.dp(4) + 70) : parent.height + Theme.dp(8)
            art: gritFrame.machine ? "panel" : "rail"
        }

    }

    // the plate behind it, and the whole of it when it stands on the edge
""")
write("luciddocks/Dock.qml", t)

t = read("luciddocks/LauncherList.qml")
t = sub(t, "        color: Theme.withBlur(Theme.primaryContainer)\n        visible: list.hasSelection\n        border.width: Theme.inkS\n        border.color: Theme.ink\n", """        color: Theme.grit ? "transparent" : Theme.withBlur(Theme.primaryContainer)
        visible: list.hasSelection
        border.width: Theme.grit ? 0 : Theme.inkS
        border.color: Theme.ink

        Grit {
            x: -Theme.dp(9)
            width: parent.width + Theme.dp(22)
            height: parent.height
            art: "strip"
        }

        Grit {
            x: -Theme.dp(13)
            y: Theme.dp(3)
            width: Theme.dp(11)
            height: parent.height - Theme.dp(6)
            art: "tag"
        }

""")
t = sub(t, "                        role: \"bodyLarge\"\n                        size: list.ts(\"bodyLarge\")\n", "                        role: \"bodyLarge\"\n                        size: list.ts(\"bodyLarge\")\n                        weight: Theme.grit ? (rowItem.lit > 0.5 ? 800 : 500) : Theme.typeWeight(\"bodyLarge\")\n                        font.capitalization: Theme.grit && rowItem.kind === \"app\" ? Font.AllUppercase : Font.MixedCase\n", 1)
write("luciddocks/LauncherList.qml", t)

t = read("luciddocks/LauncherHead.qml")
t = sub(t, "        color: Theme.accent\n        visible: head.activeEntry !== null\n        border.width: Theme.inkS\n", """        color: Theme.grit ? "transparent" : Theme.accent
        visible: head.activeEntry !== null

        Grit {
            anchors.fill: parent
            anchors.leftMargin: -Theme.dp(3)
            anchors.rightMargin: -Theme.dp(5)
            art: "tag"
        }

        border.width: Theme.grit ? 0 : Theme.inkS
""")
write("luciddocks/LauncherHead.qml", t)

t = read("luciddocks/LauncherFace.qml")
t = sub(t, "        color: searchBar.typing ? Theme.withBlur(Theme.surfaceHighest) : Theme.withBlur(Theme.surfaceHigh)\n        border.width: Theme.inkS\n        border.color: Theme.ink\n", """        color: Theme.grit ? "transparent" : (searchBar.typing ? Theme.withBlur(Theme.surfaceHighest) : Theme.withBlur(Theme.surfaceHigh))
        border.width: Theme.grit ? 0 : Theme.inkS
        border.color: Theme.ink

        Grit {
            anchors.fill: parent
            anchors.margins: -Theme.dp(2)
            art: "field"
        }

""")
write("luciddocks/LauncherFace.qml", t)

# the bar: plates cut each its own way, and what opens out of them
t = read("lucidbar/BarPill.qml")
t = sub(t, "    Rectangle {\n        visible: Theme.inked && shell.visible", """    property string gritPlate: "plate-a"

    Grit {
        visible: Theme.grit && shell.visible && shell.width > Theme.dp(14) && !Prefs.barFull && pill.shown !== false
        x: shell.x - Theme.dp(2)
        y: shell.y - Theme.dp(2)
        width: shell.width + Theme.dp(4)
        height: shell.height + Theme.dp(4)
        art: shell.height > pill.compactHeight * 1.4 ? "" : pill.gritPlate
    }

    Rectangle {
        visible: Theme.inked && !Theme.grit && shell.visible""")
t = sub(t, "        color: (pill.popupMode || pill.surfaceOpen) && !pill.bodyBelowStrip ? Theme.bg : pill.restingColor\n", "        color: Theme.grit && !Prefs.barFull ? \"transparent\" : (pill.popupMode || pill.surfaceOpen) && !pill.bodyBelowStrip ? Theme.bg : pill.restingColor\n")
t = sub(t, "        border.width: Prefs.barFull ? 0 : (pill.anyOpen ? Theme.inkW : Theme.inkS)\n", "        border.width: Prefs.barFull || Theme.grit ? 0 : (pill.anyOpen ? Theme.inkW : Theme.inkS)\n")
t = sub(t, "    Component.onCompleted: pill.look = pill.lookPref\n", """    Component.onCompleted: {
        pill.look = pill.lookPref;
        pill.gritPlate = ["plate-a", "plate-b", "plate-c"][Theme.plates++ % 3];
    }
""")
write("lucidbar/BarPill.qml", t)

t = read("lucidbar/Workspaces.qml")
t = sub(t, "        color: root.restingColor\n", "        color: Theme.grit && !Prefs.barFull ? \"transparent\" : root.restingColor\n")
t = sub(t, "        clip: true\n        radius: Prefs.barPillRadius\n        border.width: Prefs.barFull ? 0 : Theme.inkS\n", """        Grit {
            visible: Theme.grit && !Prefs.barFull
            anchors.fill: parent
            anchors.margins: -Theme.dp(2)
            art: "plate-c"
        }

        clip: !Theme.grit
        radius: Prefs.barPillRadius
        border.width: Prefs.barFull || Theme.grit ? 0 : Theme.inkS
""")
t = sub(t, "        Rectangle {\n            id: shell\n", """        Grit {
            visible: Theme.grit && shell.visible && !Prefs.barFull
            x: shell.x - Theme.dp(2)
            y: shell.y - Theme.dp(2)
            width: shell.width + Theme.dp(4)
            height: shell.height + Theme.dp(4)
            art: root.expanded || root.slides ? "" : "plate-c"
        }

        Rectangle {
            id: shell
""")
t = sub(t, "            color: root.slides ? Theme.bg : (Prefs.barFull", "            color: Theme.grit && !Prefs.barFull ? \"transparent\" : root.slides ? Theme.bg : (Prefs.barFull")
t = sub(t, "            border.width: Prefs.barFull ? 0 : (root.expanded ? Theme.inkW : Theme.inkS)\n", "            border.width: Prefs.barFull || Theme.grit ? 0 : (root.expanded ? Theme.inkW : Theme.inkS)\n")
t = sub(t, "                        radius: Theme.pill(activePill.height)\n                        color: activePill.litWs", """                        radius: Theme.pill(activePill.height)

                        Grit {
                            anchors.fill: parent
                            art: "tag"
                        }

                        color: Theme.grit ? "transparent" : activePill.litWs""")
# pointing at the row never moves it: a number that grew pushed the next one under
# the pointer, which grew in turn. the mark stays put, the number takes the colour
t = sub(t, "return root.rowHovered && root.litSlot === index ? root.cellSize + root.litGrow : root.cellSize;", "return root.cellSize;")
t = sub(t, "root.litSlot: root.rowHovered && root.hoveredSlot !== -1 ? root.hoveredSlot : root.activeSlot".replace("root.litSlot:", "litSlot:"), "litSlot: root.activeSlot")
t = sub(t, "Theme.barFs(root.rowHovered ? 13 : 12)", "Theme.barFs(12)", 2)
t = sub(t, "color: dot.isUrgent ? Theme.error : (", "color: dot.isUrgent ? Theme.error : root.hoveredSlot === dot.index && !dot.isFocused ? Theme.accent : (")
# torn paint has no soft edge to blend with: every number gets a square of its own,
# two pixels apart, and nothing shows from under the one in use
t = sub(t, "readonly property bool joinL: run.occupied && ", "readonly property bool joinL: !Theme.grit && run.occupied && ")
t = sub(t, "readonly property bool joinR: run.occupied && ", "readonly property bool joinR: !Theme.grit && run.occupied && ")
t = sub(t, "x: root.slotX(run.index) - (run.joinL ? 1 : 0)", "x: root.slotX(run.index) + (Theme.grit ? 1 : run.joinL ? -1 : 0)")
t = sub(t, "width: root.slotWidth(run.index) + (run.joinL ? 1 : 0)", "width: root.slotWidth(run.index) - (Theme.grit ? 2 : 0) + (run.joinL ? 1 : 0)")
t = sub(t, "                                height: root.slotHeight(run.index)\n                                color: Theme.alpha(root.runColor, 1)", "                                height: root.slotHeight(run.index) - (Theme.grit ? 2 : 0)\n                                color: Theme.alpha(root.runColor, 1)")
t = sub(t, "                                opacity: run.occupied ? 1 : 0\n                                visible: opacity > 0.01", "                                opacity: run.occupied && !(Theme.grit && run.index === root.litSlot) ? 1 : 0\n                                visible: opacity > 0.01")
t = sub(t, "Theme.alpha(Theme.subtext, 0.55)))\n                                    font.family", "Theme.alpha(Theme.subtext, Theme.grit ? 0.85 : 0.55)))\n                                    font.family")
write("lucidbar/Workspaces.qml", t)

t = read("lucidui/PlayButton.qml")
t = sub(t, "            radius: {\n", "            radius: {\n                if (Theme.grit)\n                    return 0;\n\n")
write("lucidui/PlayButton.qml", t)

# app icons: one bone glyph on a scrap of metal, yellow when it is the one
t = read("lucidicons/LucidIcons.qml")
t = sub(t, "    function inkTone(key, slot) {\n", """    // the drawn set: the glyph alone, the tile under it is a picture
    function gritTone(key, slot, lit) {
        var i = key.lastIndexOf("-"), fam = key.slice(0, i), t = Number(key.slice(i + 1));
        var app = slot.indexOf("app-") === 0 || slot.indexOf("brand-") === 0;
        if (!app) {
            if (fam === "neutral")
                return t >= 85 ? "#e6d9d2" : (t >= 45 ? "#a8949f" : Theme.ink);

            return fam === "container" ? (t >= 20 ? "#4a3949" : "#241b23") : (t >= 45 ? "#d9b92c" : "#8a6a1c");
        }
        // a folder on a tile: yellow card, the paper showing
        if (fam === "primary" && (root.slots[slot] || []).some((p) => p.part === "front"))
            return t >= 45 ? "#d9b92c" : "#8a6a1c";

        if (fam === "neutral" ? t >= 60 : t >= 45)
            return lit ? Theme.cPrimary : (fam === "primary" && t === 60 ? "#d8324a" : "#e6d9d2");

        return "#8f7b88";
    }

    function inkTone(key, slot) {
""")
write("lucidicons/LucidIcons.qml", t)
t = read("lucidicons/TonalIcon.qml")
t = sub(t, "        return icon.inked ? LucidIcons.inkTone(key, icon.slot) : LucidIcons.tone(key);\n", "        return icon.inked ? (Theme.grit ? LucidIcons.gritTone(key, icon.slot, icon.hovered) : LucidIcons.inkTone(key, icon.slot)) : LucidIcons.tone(key);\n")
t = sub(t, "    readonly property var parts: LucidIcons.parts(icon.slot, icon.set)\n", """    readonly property var allParts: LucidIcons.parts(icon.slot, icon.set)
    readonly property bool scrap: Theme.grit && icon.inked && icon.allParts.some((p) => p.part === "tile")
    readonly property var parts: icon.scrap ? icon.allParts.filter((p) => p.part !== "tile" && p.part !== "lift") : icon.allParts
""")
t = sub(t, "    // the drawing, with room all round:", """    Image {
        anchors.fill: parent
        visible: icon.scrap
        source: icon.scrap ? Quickshell.shellPath("assets/grit/tile.png") : ""
        mipmap: true
        smooth: true
    }

    // the drawing, with room all round:""")
t = sub(t, "readonly property bool line: icon.inked && part.opacity > 0.9", "readonly property bool line: icon.inked && (!icon.scrap || /front|paper|back/.test(part.modelData.part)) && part.opacity > 0.9")
t = sub(t, "import QtQuick.Window\n", "import QtQuick.Window\nimport Quickshell\n")
write("lucidicons/TonalIcon.qml", t)

# the ink goes with the artwork: any other theme is plain Lucid
for p in ("Theme.qml", "lucidbar/Theme.qml"):
    t = read(p)
    t = sub(t, "    readonly property bool inked: pf.inkStyle === undefined ? true : pf.inkStyle\n", "    readonly property bool inked: (pf.inkStyle === undefined || pf.inkStyle) && !root.isLight && String(m.shadow).toLowerCase() === \"#0a080a\"\n")
    t, n = re.subn(r"    readonly property bool grit: .*\n", "    readonly property bool grit: root.inked\n", t)
    if n != 1: sys.exit("build: grit")
    write(p, t)
t = read("lucidicons/LucidIcons.qml")
write("lucidicons/LucidIcons.qml", sub(t, '        return (set || root.set) === "inked";\n', '        return Theme.grit && (set || root.set) === "inked";\n'))
t = read("lucidprefs/GeneralPage.qml")
t = sub(t, 'I18n.tr("Drawn in ink")', 'I18n.tr("Night City artwork")')
t = sub(t, 'I18n.tr("Thick outlines, off-register colour behind the panels, halftone dots and heavier lettering, like a printed comic.")', 'I18n.tr("The drawn metal, paint and glass over the whole shell. Comes with the Cyberpunk and Neon 2077 themes.")')
write("lucidprefs/GeneralPage.qml", t)
# the lock screen's pills follow the corner dial
for p, th, n in (("lucidlock/parts/Status.qml", "st.theme", 4), ("lucidlock/parts/Power.qml", "pw.theme", 2)):
    t = read(p); t = t.replace("chip.lead ? height / 2", f"chip.lead ? Math.min(height / 2, {th}.shapeXl * 2)").replace("chip.tail ? height / 2", f"chip.tail ? Math.min(height / 2, {th}.shapeXl * 2)")
    t = re.sub(r"(\n +radius: )height / 2\n", rf"\1Math.min(height / 2, {th}.shapeXl * 2)\n", t); t = t.replace("shapeLg : width / 2", f"shapeLg : Math.min(width / 2, {th}.shapeXl * 2)")
    if t.count(".shapeXl * 2)") < n: sys.exit("build: " + p)
    write(p, t)

# every half-round corner in the shell, squared off
for p in ("Theme.qml", "lucidbar/Theme.qml"):
    t = read(p); write(p, sub(t, "    function ms(d) {\n", "    function round(r) {\n        return root.grit ? 0 : r;\n    }\n\n    function ms(d) {\n"))
squared = 0
for d, _, fs in os.walk(SHELL):
    for f in fs:
        if not f.endswith(".qml") or f in ("Theme.qml", "Jelly.qml", "ModuleRegion.qml", "Pointer.qml", "DrawnPointer.qml", "HeldPointer.qml", "Grit.qml", "Slab.qml"): continue
        p = os.path.relpath(os.path.join(d, f), SHELL); t = read(p)
        if not re.search(r"^import qs$", t, re.M) or "Theme." not in t: continue
        t2, n = re.subn(r"^( +(?:radius|(?:top|bottom)(?:Left|Right)Radius): )([^\n{}]*(?:[wW]idth|[hH]eight|\bd|[sS]ize|side|rowH\)) / 2[^\n{}/]*|Theme\.dp\(\d+\))$", r"\1Theme.round(\2)", t, flags=re.M)
        if n: write(p, t2); squared += n
if squared < 100: sys.exit(f"build: only {squared} corners squared")

def slab(p, colour, n=1):
    """the box whose colour line this is becomes a drawn slab"""
    t = read(p)
    if t.count(colour) != n: sys.exit(f"build: {p}: {t.count(colour)} x {colour!r}")
    pad = re.match(r" *", colour)[0]; expr = colour.strip()[len("color: "):]; out = ""
    for i, part in enumerate(t.split(colour)):
        if i:
            head, k = re.subn(r"^((?:.*\n){0,5}?" + pad + r"border\.width: )(.*)\n", r"\1Theme.grit ? 0 : (\2)\n", part, count=1)
            out += f'{pad}color: Theme.grit ? "transparent" : ({expr})\n\n{pad}Slab {{\n{pad}    tone: {expr}\n{pad}}}\n\n' + head
        else: out = part
    write(p, out)

shutil.copy(os.path.join(HERE, "qml/Slab.qml"), SHELL)
t = read("lucidui/Slider.qml")
write("lucidui/Slider.qml", sub(t, "    readonly property real outerRNow: ", "    readonly property real outerRNow: Theme.grit ? 0 : "))
# file and folder names keep the letters they were given
t = read("lucidui/LText.qml")
write("lucidui/LText.qml", sub(t, "Theme.grit && /^(label", "Theme.grit && Theme.caps && /^(label"))
for p in ("Theme.qml", "lucidbar/Theme.qml"):
    t = read(p); write(p, sub(t, "    property int plates: 0\n", "    property int plates: 0\n    property bool caps: true\n"))
t = read("lumen.qml")
t = sub(t, "import qs.lucidlumen\n", "import qs\nimport qs.lucidlumen\n")
write("lumen.qml", sub(t, "    Lumen {\n    }\n", "    Component.onCompleted: Theme.caps = false\n\n    Lumen {\n    }\n"))
slab("lucidlumen/Sidebar.qml", "            color: Theme.accentContainer\n")
slab("lucidprefs/M3Chips.qml", "            color: chip.selected ? Theme.accentContainer : Theme.bgSunken\n")
slab("lucidcc/CcSmallTile.qml", '        color: st.shape !== "" ? "transparent" : (st.checked ? Theme.primary : Theme.withBlur(Theme.surfaceHighest))\n')
slab("lucidcc/CcBigTile.qml", '    color: tile.filled ? Theme.primary : (tile.outline ? (tile.checked ? Theme.alpha(Theme.primary, 0.16) : "transparent") : Theme.withBlur(Theme.surfaceHighest))\n')
slab("lucidcc/CcBlock.qml", "        color: Theme.withBlur(Theme.surfaceHigh)\n")
slab("lucidcc/CcLyingSlider.qml", "        color: Theme.withBlur(Theme.surfaceHighest)\n")
slab("lucidui/Button.qml", "        color: btn.container\n")
slab("lucidui/IconButton.qml", "        color: ib.container\n")
slab("lucidprefs/M3Button.qml", "        color: btn.baseColor\n")
slab("lucidui/Chip.qml", '        color: chip.selected ? Theme.secondaryContainer : "transparent"\n')
slab("lucidui/Switch.qml", "        color: sw.checked ? Theme.primary : Theme.bgSunken\n")
slab("lucidui/Slider.qml", "        color: sl.activeColor\n        border.width: Theme.inkS\n".split("\n")[0] + "\n", read("lucidui/Slider.qml").count("        color: sl.activeColor\n")) if read("lucidui/Slider.qml").count("        color: sl.activeColor\n") == 1 else None
for p in ("ClockToday", "ClockCalendar", "ClockStopwatch", "ClockTimers", "ClockWorld"):
    t = read(f"lucidbar/{p}.qml")
    for c in sorted(set(re.findall(r"^ +radius: Theme\.shapeXl\n( +color: .*\n)", t, re.M))): slab(f"lucidbar/{p}.qml", c, t.count(c))

# the soft blobs: a slab, near enough upright
t = read("lucidui/MaterialShape.qml")
t = sub(t, "    ShapePath {\n        fillColor: ms.color\n", """    // round plates for what must stay round: faces, suns, and every faint wash
    property string art: ""
    property bool square: false
    readonly property bool round: !ms.square && (ms.art !== "" || ms.color.a < 0.3 || ["sunny", "semiCircle", "cookie12"].includes(ms.shape))

    Slab {
        id: paint

        tone: ms.color
        visible: Theme.grit && !ms.round && paint.kind !== ""
    }

    Item {
        readonly property bool half: ms.shape === "semiCircle"

        width: ms.width
        height: half ? ms.height / 2 : ms.height
        y: half ? ms.height / 4 : 0
        clip: half
        visible: Theme.grit && ms.round && ms.color.a > 0.04

        Image {
            width: ms.width
            height: ms.height
            source: parent.visible ? Quickshell.shellPath("assets/grit/" + (ms.art !== "" ? ms.art : "disc-" + (paint.kind || "d")) + ".png") : ""
            mipmap: true
        }

    }

""" "    ShapePath {\n        fillColor: Theme.grit ? \"transparent\" : ms.color\n")
t = sub(t, "        strokeColor: Theme.inked && ms.color.a", "        strokeColor: Theme.inked && !Theme.grit && ms.color.a")
t = sub(t, "        strokeWidth: Theme.inked && ms.color.a", "        strokeWidth: Theme.inked && !Theme.grit && ms.color.a")
t = sub(t, "import QtQuick.Shapes\n", "import QtQuick.Shapes\nimport Quickshell\n")
write("lucidui/MaterialShape.qml", t)
t = read("lucidsession/Session.qml")
t = sub(t, "rotation: tile.isArmed ? 360 : (tile.hot ? 22 : 0)", "rotation: Theme.grit ? (tile.isArmed ? -5 : (tile.hot ? -3 : 0)) : tile.isArmed ? 360 : (tile.hot ? 22 : 0)")
t = sub(t, """                    color: "white"
                    text: ses.armed""", """                    color: "white"
                    weight: Theme.grit ? 800 : 560

                    // a torn swipe of paint to stand on
                    Grit {
                        z: -1
                        anchors.fill: parent
                        anchors.leftMargin: -Theme.dp(34)
                        anchors.rightMargin: -Theme.dp(64)
                        anchors.topMargin: -Theme.dp(4)
                        anchors.bottomMargin: -Theme.dp(4)
                        art: "strip"
                    }

                    Glitch {
                        on: parent
                    }

                    text: ses.armed""")
t = sub(t, "                    weight: 560\n                    rounded: 100\n", "                    rounded: 100\n")
t = sub(t, "(tile.hot ? Theme.fgPrimary : Theme.text)", "(tile.hot ? Theme.fgPrimary : (Theme.grit && tile.index === ses.actions.length - 1 ? Theme.error : Theme.text))")
t = sub(t, 'I18n.tr("See you soon, %1", ses.who)', '(Theme.grit ? (Theme.neon ? "Jacking out, " : "No happy endings, ") + ses.who : I18n.tr("See you soon, %1", ses.who))')
write("lucidsession/Session.qml", t)
t = read("lucidnotif/NotifPopupCard.qml")
t = sub(t, "        visible: Theme.inked && popupCard.surfaceColor.a > 0.5\n", "        visible: Theme.inked && !Theme.grit && popupCard.surfaceColor.a > 0.5\n")
write("lucidnotif/NotifPopupCard.qml", t)
slab("lucidnotif/NotifPopupCard.qml", "        color: popupCard.surfaceColor\n")

# every other pop-up gets the frame of the bar's panels
framed = 0
for d, _, fs in os.walk(SHELL):
    for f in fs:
        p = os.path.relpath(os.path.join(d, f), SHELL)
        if not f.endswith(".qml") or p in ("luciddocks/Dock.qml", "Grit.qml", "Slab.qml"): continue
        t = read(p)
        t2, n = re.subn(r"^( +)color: (Theme\.bg|Theme\.bgOpaque)\n +border\.width: (Theme\.inkW|1)\n", lambda x: f'{x[1]}color: Theme.grit ? "transparent" : {x[2]}\n\n{x[1]}Grit {{\n{x[1]}    anchors.fill: parent\n{x[1]}    anchors.margins: -Theme.dp(3)\n{x[1]}}}\n\n{x[1]}border.width: Theme.grit ? 0 : {x[3]}\n', t, flags=re.M)
        if n: write(p, t2); framed += n
if framed < 8: sys.exit(f"build: only {framed} pop-ups framed")
slab("lucidprefs/Settings.qml", "                    color: Theme.accentContainer\n")

# an app that brings its own picture stands on the same scrap of metal
t = read("luciddocks/LauncherList.qml")
t = sub(t, "                IconImage {\n                    anchors.centerIn: parent\n                    width: Math.round(list.leadSlot * 0.88)\n                    height: Math.round(list.leadSlot * 0.88)\n", """                Image {
                    anchors.centerIn: parent
                    width: Math.round(list.leadSlot * 0.88)
                    height: width
                    visible: Theme.grit && rowItem.iconName !== "" && !rowItem.tonal
                    source: visible ? Quickshell.shellPath("assets/grit/tile.png") : ""
                    mipmap: true
                }

                IconImage {
                    anchors.centerIn: parent
                    width: Math.round(list.leadSlot * (Theme.grit ? 0.56 : 0.88))
                    height: Math.round(list.leadSlot * (Theme.grit ? 0.56 : 0.88))
""")
write("luciddocks/LauncherList.qml", t)

# ---- 5c. every app's icon, and the desktop widgets ---------------------------
for f in ("CardArt", "Inked", "Scrap"): shutil.copy(os.path.join(HERE, f"qml/{f}.qml"), SHELL)

# drawings for apps the set never had: on the 48 grid, like the rest of it
def ray(n, r0, r1, w0, w1):
    out = ""
    for k in range(n):
        a = math.tau * k / n + .13; c, s = math.cos(a), math.sin(a); r = r1 * (1 if k % 2 else .86)
        out += "M" + "L".join(f"{24 + x * c - y * s:.2f} {24 + x * s + y * c:.2f}" for x, y in ((r0, -w0), (r, -w1), (r, w1), (r0, w0))) + "Z"
    return out
def ring(x, y, r): return f"M{x - r} {y}A{r} {r} 0 1 1 {x + r} {y}A{r} {r} 0 1 1 {x - r} {y}Z"
def box(x, y, w, h): return f"M{x} {y}h{w}v{h}h{-w}Z"
RED_, BONE_ = "primary-60", "neutral-90"
DRAWN = {
    "brand-claude": [(RED_, ray(12, 2, 12.5, 1.5, 1.0) + ring(24, 24, 3))],
    "app-circuit": [(BONE_, "M12 14h4.6v8.2L24.4 14h5.8L21 23.4 30.8 34h-6L16.600 25.6V34H12Z" + box(32, 22, 4.4, 12)), (RED_, ring(34.2, 16.6, 2.9))],
    "app-schematic": [(BONE_, "M17 13L34 24 17 35ZM20.400 19.2v9.600L28 24Z" + box(11, 18, 6, 2.6) + box(11, 27.4, 6, 2.6)), (RED_, box(33, 22.6, 5, 2.8) + ring(38, 24, 2.2))],
    "app-pcb": [(BONE_, box(18, 18, 12, 12) + "".join(box(x, 12, 2.4, 6) + box(x, 30, 2.4, 6) for x in (19, 22.8, 26.6)) + "".join(box(12, y, 6, 2.4) + box(30, y, 6, 2.4) for y in (19, 22.8, 26.6))), (RED_, ring(24, 24, 2.8))],
    "app-layers": [(BONE_, "M24 21L37 27.5 24 34 11 27.500Z"), (RED_, "M24 13L37 19.5 24 26 11 19.500Z")],
}
for f in sorted(glob.glob(os.path.join(SHELL, "lucidicons/themes/*.json"))):
    s = json.load(open(f)); base = [q for q in s["slots"]["brand-spotify"] if q["part"] in ("lift", "tile")]
    for slot, parts in DRAWN.items():
        s["slots"][slot] = base + [{"part": "glyph", "fill": c, "d": d, "hover": {"dx": 0, "dy": -1.6, "sx": 1.06, "sy": 1.06, "rot": 0, "ox": 24, "oy": 24}} for c, d in parts]
    s["apps"].update({"com.anthropic.claude": "brand-claude", "claude": "brand-claude", "claude-desktop": "brand-claude", "org.kicad.kicad": "app-circuit", "kicad": "app-circuit",
        "org.kicad.eeschema": "app-schematic", "eeschema": "app-schematic", "org.kicad.pcbnew": "app-pcb", "pcbnew": "app-pcb", "org.kicad.gerbview": "app-layers", "gerbview": "app-layers",
        "org.kicad.pcbcalculator": "app-calculator", "pcbcalculator": "app-calculator", "org.kicad.bitmap2component": "app-photos", "bitmap2component": "app-photos",
        "lucid.clock": "app-clock", "qv4l2": "app-camera", "qvidcap": "app-camera", "xfce4-about": "app-help", "lucid.btop": "app-monitor"})
    s["kinds"] += [k for k in (["Game", "app-games"], ["Electronics", "app-circuit"]) if k not in s["kinds"]]
    open(f, "w").write(json.dumps(s, separators=(",", ":")))

OWN = "LucidIcons.isInked(\"\") && !Prefs.envLegacyIcons"
t = read("luciddocks/DockItem.qml")
t = sub(t, "            visible: dockItem.iconContent === null && dockItem.iconSource !== \"\" && dockItem.lucidSlot === \"\"\n", "            visible: !dockItem.scrapped && dockItem.iconContent === null && dockItem.iconSource !== \"\" && dockItem.lucidSlot === \"\"\n")
t = sub(t, "            visible: dockItem.iconContent === null && dockItem.iconSource === \"\" && dockItem.lucidSlot === \"\"\n", "            visible: !dockItem.scrapped && dockItem.iconContent === null && dockItem.iconSource === \"\" && dockItem.lucidSlot === \"\"\n")
t = sub(t, "            visible: Prefs.dockIconTiles && dockItem.lucidSlot === \"\"\n", "            visible: Prefs.dockIconTiles && dockItem.lucidSlot === \"\" && !dockItem.scrapped\n")
t = sub(t, "    readonly property string monogram: ", f"    // no drawing of its own: its picture, inked, on the same metal\n    readonly property bool scrapped: {OWN} && dockItem.iconContent === null && dockItem.lucidSlot === \"\"\n    readonly property string monogram: ")
t = sub(t, "        Rectangle {\n            id: monogramTile\n", """        Loader {
            anchors.centerIn: parent
            active: dockItem.scrapped

            sourceComponent: Scrap {
                size: Math.round(dockItem.slot - 2 * Prefs.dockIconInset)
                source: dockItem.iconSource
                letter: dockItem.monogram
                lit: dockItem.hovered
                scaleHint: 1 + Math.max(dockItem.hoverSwell, dockItem.magnifyBoost)
            }

        }

        Rectangle {
            id: monogramTile
""")
write("luciddocks/DockItem.qml", t)

# the same ink over an app's picture wherever else one is shown
def ink_icon(p, anchor, when="true", n=1):
    t = read(p)
    if t.count(anchor) != n: sys.exit(f"build: {p}: {t.count(anchor)} x {anchor!r}")
    pad = re.match(r" *", anchor)[0]
    t = t.replace(anchor, f"{anchor}{pad}layer.enabled: Theme.grit && !Prefs.envLegacyIcons && ({when})\n{pad}layer.smooth: true\n\n{pad}layer.effect: Inked {{\n{pad}}}\n\n")
    write(p, t)
ink_icon("luciddocks/LauncherList.qml", '                    visible: rowItem.iconName !== "" && !rowItem.tonal\n', "visible")
ink_icon("luciddocks/StackPopup.qml", '                            visible: !preview.hasContent && popup.lucidSlot === ""\n', "visible")
ink_icon("lucidbar/Workspaces.qml", "                                            source: thumb.iconSource\n")
ink_icon("lucidswitch/Switcher.qml", '                                        visible: !preview.visible && tile.iconSource !== ""\n', "visible")
ink_icon("lucidswitch/Switcher.qml", '                                        visible: tile.iconSource !== ""\n', "visible")
ink_icon("lucidnotif/NotifAvatar.qml", "        visible: avatar.framed && !avatar.photo && status === Image.Ready\n", "visible")
ink_icon("lucidnotif/NotifAvatar.qml", "        visible: !avatar.framed && avatar.ready && status === Image.Ready\n", 'visible && avatar.directImage === ""')
ink_icon("lucidprefs/SketchAppIcon.qml", '        visible: icon.lucidSlot === "" && icon.source !== ""\n', "visible")

# widgets: the card, its colours, then the boxes inside
t = read("lucidwidgets/WidgetBody.qml")
t = sub(t, 't === "") ? body.defaultTone : t;', 't === "") ? (Theme.grit && body.defaultTone !== "primary" ? "surface" : body.defaultTone) : t;')
t = sub(t, "    readonly property color toneInkAccent: {\n", "    readonly property color toneInkAccent: {\n        // every container is red paint here, and only yellow reads on it\n        if (Theme.grit)\n            return Theme.primary;\n\n")
t = sub(t, "    readonly property color toneOnInkAccent: {\n", "    readonly property color toneOnInkAccent: {\n        if (Theme.grit)\n            return Theme.fgPrimary;\n\n")
write("lucidwidgets/WidgetBody.qml", t)
t = read("lucidwidgets/WidgetFrame.qml")
t = sub(t, "    readonly property int radius: Math.round(", "    readonly property int radius: Theme.grit ? 0 : Math.round(")
t = sub(t, "    Rectangle {\n        id: card\n", "    CardArt {\n        tone: card.tone\n    }\n\n    Rectangle {\n        id: card\n\n        readonly property color tone: frame.bare ? \"transparent\" : (body.item && body.item.fill !== undefined ? body.item.fill : Theme.bg)\n")
t = sub(t, '        color: frame.bare ? "transparent" : (body.item && body.item.fill !== undefined ? body.item.fill : Theme.bg)\n', '        color: Theme.grit ? "transparent" : card.tone\n')
write("lucidwidgets/WidgetFrame.qml", t)
t = read("lucidwidgets/WidgetPreview.qml")
t = sub(t, "    Rectangle {\n        anchors.centerIn: parent\n        width: pv.natW\n", """    Item {
        anchors.centerIn: parent
        width: pv.natW
        height: pv.natH
        scale: pv.fit * 0.95

        CardArt {
            tone: face.tone
        }

    }

    Rectangle {
        id: face

        readonly property color tone: pv.bare ? "transparent" : (card.item && card.item.fill !== undefined ? Theme.alpha(card.item.fill, 1) : Theme.bgOpaque)

        anchors.centerIn: parent
        width: pv.natW
""")
t = sub(t, "        scale: pv.fit\n", "        scale: Theme.grit ? pv.fit * 0.95 : pv.fit\n")
t = sub(t, "        radius: card.item !== null", "        radius: Theme.grit ? 0 : card.item !== null")
t = sub(t, '        color: pv.bare ? "transparent" : (card.item && card.item.fill !== undefined ? Theme.alpha(card.item.fill, 1) : Theme.bgOpaque)\n', '        color: Theme.grit ? "transparent" : face.tone\n')
write("lucidwidgets/WidgetPreview.qml", t)

t = read("lucidsession/Session.qml")
write("lucidsession/Session.qml", sub(t, "                        MaterialShape {\n", "                        MaterialShape {\n                            square: true\n"))
W = "lucidwidgets/"
def slab_box(p, line, before=r"(?:radius|\w+Radius)"):
    """slab() for the ones that follow a corner radius: boxes, never a text or an icon in the same colour"""
    t = read(p); mark = line.replace("color: ", "color:  ", 1)
    t, n = re.subn(r"^( *" + before + r": .*\n)" + re.escape(line), lambda x: x[1] + mark, t, flags=re.M)
    if not n: sys.exit(f"build: {p}: no box in {line!r}")
    write(p, t); pad = re.match(r" *", line)[0]; expr = line.strip()[len("color: "):]
    t = read(p).replace(mark, f'{pad}color: Theme.grit ? "transparent" : ({expr})\n\n{pad}Slab {{\n{pad}    tone: {expr}\n{pad}}}\n\n'); write(p, t)

# pictures sit inside the frame, clear of its cut corners
for p, anchor in (("MediaWidget", '        visible: w.variant === "art"\n        anchors.fill: parent\n'), ("PhotoWidget", '        visible: w.variant === "frame"\n        anchors.fill: parent\n'), ("GamesWidget", '        visible: w.variant === "hero"\n        anchors.fill: parent\n')):
    t = read(W + p + ".qml"); write(W + p + ".qml", sub(t, anchor, anchor + "        anchors.margins: Theme.grit ? Theme.dp(11) : 0\n"))
t = read(W + "MediaWidget.qml")
write(W + "MediaWidget.qml", sub(t, '            shape: "circle"\n            color: Theme.alpha(w.fill, 1)\n', '            shape: "circle"\n            color: Theme.alpha(w.fill, 1)\n            art: "disc-d"\n'))
t = read(W + "TogglesWidget.qml")
write(W + "TogglesWidget.qml", sub(t, "rotation: sw.st.on ? 0 : -60", "rotation: sw.st.on ? 0 : (Theme.grit ? -2 : -60)"))
t = read(W + "ShortcutsWidget.qml")
write(W + "ShortcutsWidget.qml", t.replace("containsMouse ? 24 : 0", "containsMouse ? (Theme.grit ? -4 : 24) : 0"))
# a sticky note is yellow
t = read(W + "NotesWidget.qml")
t = sub(t, "    defaultTone: w.legacyTint", """    readonly property bool sticker: Theme.grit && w.variant === "sticky" && w.tone === "surface"

    fill: w.sticker ? Theme.primary : w.toneFill
    ink: w.sticker ? Theme.fgPrimary : w.toneInk
    inkAccent: w.sticker ? Theme.fgPrimary : w.toneInkAccent
    ownInk: w.sticker
    defaultTone: w.legacyTint""")
write(W + "NotesWidget.qml", t)
for p, line in (
    ("Battery", "        color: Theme.alpha(w.ink, 0.07)\n"), ("Battery", "                color: Theme.alpha(w.ink, 0.1)\n"), ("Battery", "                color: w.tint\n"), ("Battery", "                color: Theme.alpha(w.tint, 0.16)\n"),
    ("Clock", "                color: Theme.alpha(w.ink, 0.07)\n"), ("Calendar", '                        color: modelData.today ? w.inkAccent : "transparent"\n'), ("Clock", "            color: w.inkAccent\n"),
    ("Games", "                color: playArea.containsMouse ? Theme.accentHover : Theme.accent\n"), ("Kdeconnect", "                color: Theme.alpha(w.ink, 0.09)\n"), ("Kdeconnect", "            color: Theme.alpha(w.ink, 0.07)\n"),
    ("Search", "            color: Theme.alpha(w.ink, fieldTap.pressed ? 0.14 : (fieldTap.containsMouse ? 0.11 : 0.08))\n"), ("System", "                    color: Theme.alpha(w.ink, 0.08)\n"), ("System", "                        color: Theme.alpha(rateCell.modelData.c, 0.16)\n"),
    ("Todo", "        color: w.editing ? Theme.alpha(w.inkAccent, 0.14) : Theme.alpha(w.ink, 0.06)\n"),
    ("Toggles", "                color: tile.st.on ? w.inkAccent : Theme.alpha(w.ink, 0.08)\n"), ("Timer", "                        color: Theme.alpha(w.inkAccent, 0.16)\n"),
    ("System", "                color: Theme.alpha(tile.hue, 0.14)\n"),
): slab_box(f"{W}{p}Widget.qml", line)
slab("lucidui/PlayButton.qml", "            color: pb.fill\n") if read("lucidui/PlayButton.qml").count("            color: pb.fill\n") == 1 else slab_box("lucidui/PlayButton.qml", "            color: pb.fill\n", "antialiasing")
slab(W + "ThermalWidget.qml", "        color: chip.on ? Theme.accent : Theme.alpha(Theme.text, chipArea.containsMouse ? 0.13 : 0.07)\n")
slab(W + "PanelTile.qml", "        color: area.containsMouse && !Widgets.full ? Theme.withBlur(Theme.surfaceHighest) : Theme.withBlur(Theme.surfaceHigh)\n")
slab(W + "PanelRow.qml", "        color: Theme.withBlur(Theme.surfaceHigh)\n")
for p in ("lucidbar/ClockWorld.qml", W + "ClockWidget.qml"):
    t = read(p)
    if "World" in p: t = sub(t, '                            shape: "cookie9"\n', '                            shape: "cookie9"\n                            art: "dial"\n')
    else:
        t = sub(t, "            color: dial.face\n", '            color: dial.face\n            art: "dial"\n')
        t = sub(t, '            shape: "circle"\n            color: Theme.alpha(w.fill, 1)\n', '            shape: "circle"\n            color: Theme.alpha(w.fill, 1)\n            art: "disc-r"\n')
        t = sub(t, "            shape: w.opt(\"shape\") || \"cookie9\"\n", "            shape: w.opt(\"shape\") || \"cookie9\"\n            art: \"disc-y\"\n")
    write(p, t)
slab("lucidbar/ClockWorld.qml", "        color: Theme.withBlur(Theme.surfaceHighest)\n")
t = read(W + "KdeconnectWidget.qml")
write(W + "KdeconnectWidget.qml", t.replace("? ag.btn / 2 :", "? Theme.round(ag.btn / 2) :"))
t = read(W + "MediaWidget.qml")
write(W + "MediaWidget.qml", sub(t, "        radius: cov.corner\n", "        radius: Theme.round(cov.corner)\n"))
t = read(W + "ShortcutsWidget.qml")
t = sub(t, '        property string letter: ""\n', '        property string letter: ""\n        property var app: null\n        readonly property bool drawn: LucidIcons.isInked("") && !Prefs.envLegacyIcons\n        readonly property string slot: glyph.drawn && glyph.app ? LucidIcons.slotFor(glyph.app.appId || "", glyph.app.iconName || "", glyph.app.name || "") : ""\n')
t = sub(t, "        IconImage {\n            anchors.fill: parent\n            source: glyph.source\n            visible: glyph.source !== \"\"\n", """        Loader {
            anchors.centerIn: parent
            active: glyph.slot !== ""

            sourceComponent: TonalIcon {
                size: Math.round(glyph.size * 1.3)
                slot: glyph.slot
            }

        }

        Loader {
            anchors.centerIn: parent
            active: glyph.drawn && glyph.slot === ""

            sourceComponent: Scrap {
                size: Math.round(glyph.size * 1.3)
                source: glyph.source
                letter: glyph.letter
            }

        }

        IconImage {
            anchors.fill: parent
            source: glyph.drawn ? "" : glyph.source
            visible: !glyph.drawn && glyph.source !== \"\"
""")
t = sub(t, '            visible: glyph.source === ""\n', '            visible: !glyph.drawn && glyph.source === ""\n')
t, n = re.subn(r"^( +)source: w\.iconFor\((\w+)\.modelData\)\n", r"\g<0>\1app: \2.modelData\n", t, flags=re.M)
if n != 3: sys.exit(f"build: shortcuts {n}")
t = t.replace("color: Theme.alpha(w.inkAccent, chipTap", 'color: Theme.grit ? "transparent" : Theme.alpha(w.inkAccent, chipTap').replace("color: Theme.alpha(w.inkAccent, 0.14)", 'color: Theme.grit ? "transparent" : Theme.alpha(w.inkAccent, 0.14)')
if "import qs.lucidicons\n" not in t: t = sub(t, "import qs\n", "import qs\nimport qs.lucidicons\n")
write(W + "ShortcutsWidget.qml", t)

# ---- 5d. hiding the dock or the bar at a key press --------------------------
t = read("luciddocks/Dock.qml")
# the drawn edge stands a few pixels proud of the dock: hidden, it goes that much further down
t = sub(t, "readonly property real hiddenOffset: dockWindow.dockRevealed ? 0 : -(shell.implicitHeight + dockWindow.placementMargin)",
        "readonly property real hiddenOffset: dockWindow.dockRevealed ? 0 : -(shell.implicitHeight + dockWindow.placementMargin + (Theme.inked ? Theme.dp(12) : 0))")
t = sub(t, '    IpcHandler {\n        target: "launcher"\n', """    // stays up beside the windows, or slides away while one is in its place
    function toggleAutoHide() {
        const hide = !Prefs.dockAutoHide;
        if (hide)
            Prefs.dockDynamicHide = true;

        Prefs.dockAutoHide = hide;
    }

    IpcHandler {
        target: "dock"

        function autohide(): void {
            dockWindow.toggleAutoHide();
        }

        function hides(): bool {
            return Prefs.dockAutoHide;
        }

    }

    IpcHandler {
        target: "launcher"
""")
t = sub(t, '        if (id === "pin")\n', '        if (id === "autohide")\n            dockWindow.toggleAutoHide();\n        else if (id === "pin")\n')
write("luciddocks/Dock.qml", t)
t = read("luciddocks/ContextMenu.qml")
t = sub(t, "        return arr;\n", """        arr.push({
            "id": "autohide",
            "label": Prefs.dockAutoHide ? I18n.tr("Keep Dock Visible") : I18n.tr("Hide Dock Automatically"),
            "glyph": Prefs.dockAutoHide ? DockIcons.visible : DockIcons.hidden,
            "danger": false,
            "divider": true
        });
        return arr;
""")
write("luciddocks/ContextMenu.qml", t)
t = read("shell.qml")
write("shell.qml", sub(t, "        function isEnabled(): bool {\n            return Prefs.barEnabled;\n        }\n", """        function isEnabled(): bool {
            return Prefs.barEnabled;
        }

        function autohide(): void {
            Prefs.barAutoHide = !Prefs.barAutoHide;
        }

        function hides(): bool {
            return Prefs.barAutoHide;
        }
"""))
# hidden bar, empty workspace: it comes out, by the dock's own rule
t = read("shell.qml")
t = sub(t, "            readonly property bool barRevealed: bar.barIn && (!Prefs.barAutoHide || ", """            // nothing in the bar's place on this screen: a tiled window always counts, a
            // floating one only where it reaches the bar. a special workspace counts too
            readonly property bool placeTaken: {
                const mon = Hyprland.monitorFor(bar.screen);
                if (!mon || !bar.screen)
                    return true;

                const ipc = mon.lastIpcObject;
                const special = ipc && ipc.specialWorkspace && ipc.specialWorkspace.name ? ipc.specialWorkspace.name : "";
                const spaces = [mon.activeWorkspace].concat(special !== "" ? Hyprland.workspaces.values.filter((w) => w.name === special) : []);
                const deep = bar.topInset + Theme.dp(Prefs.barHeight);
                const top = bar.screen.y + (Prefs.barBottom ? bar.screen.height - deep : 0);
                return spaces.some((ws) => {
                    return !!ws && Monitors.windowsOn(ws).some((w) => {
                        const o = w.lastIpcObject;
                        if (!o || !o.at || !o.size || o.hidden)
                            return false;

                        return !o.floating || !!o.fullscreen || (o.at[1] < top + deep && o.at[1] + o.size[1] > top);
                    });
                });
            }
            // trails placeTaken, so running through workspaces never makes it flicker
            property bool placeFree: false

            onPlaceTakenChanged: placeTimer.restart()

            Timer {
                id: placeTimer

                interval: bar.placeTaken ? 350 : 500
                running: true
                onTriggered: bar.placeFree = !bar.placeTaken
            }

            readonly property bool barRevealed: bar.barIn && (!Prefs.barAutoHide || bar.placeFree || """)
write("shell.qml", t)

# ---- 5e. every other filled box ----------------------------------------------
# the parts nobody went over by hand: apps, lock screen, settings pages, tool bars.
# a rounded box in one of the surface or accent colours becomes a drawn slab; what
# is too small to carry a drawing, a wash under the pointer, or a picture of
# something else (previews, maps) stays as it is
PICTURES = re.compile(r"Preview|Sample|Sketch|Thumb|Map|Drawing|Loupe|Palette|Swatch|Mark|Transition|Blob|Dashed|Ring|Spinner|Frame|Trimmer|Accent|Colour|Color|Wave|Skeleton|ClockTile|WeatherGlyph|Flip")
FILLS = re.compile(r"surface|\bbg|[cC]ard|[cC]ontainer|accent|[pP]rimary|error|secondary|tertiary|wrong|success|warning|\.tone|\.fill|\.base|capFace")
def auto_slab(p):
    src = read(p); lines = src.split("\n"); out = {}; n = 0
    for i, line in enumerate(lines):
        m = re.match(r"^( *)(?:[\w.]+: |default property \w+ \w+: )?Rectangle \{$", line)
        if not m: continue
        pad = m[1] + "    "; end = next((j for j in range(i + 1, len(lines)) if lines[j] == m[1] + "}"), None)
        if end is None: continue
        own = {}
        for j in range(i + 1, end):
            k = re.match("^" + pad + r"((?:default property alias )?[\w.]+): ?(.*)$", lines[j])
            if k: own[k[1]] = (j, k[2])
            if re.match("^" + pad + r"(Slab|Grit|CardArt|Slab2) \{", lines[j]): own["drawn"] = (j, "")
            if re.match("^" + pad + r"default property", lines[j]): own["drawn"] = (j, "")
        if "drawn" in own or "color" not in own or "gradient" in own: continue
        j, expr = own["color"]
        if expr.endswith(("{", "(", "?", ":", "&&", "||")) or not FILLS.search(re.sub(r"Theme\.fg\w+", "", expr)): continue
        if re.search(r"[sS]crim|shadow|state|\bgrit\b|bg\.a\b|Theme\.text\b", expr): continue
        # an outline that shows where the keyboard is would vanish under the drawing
        if any("ocus" in own.get(k, (0, ""))[1] for k in ("border.width", "border.color")): continue
        if own.get("id", (0, ""))[1].startswith("island"): continue
        if not any(k == "radius" or k.endswith("Radius") for k in own): continue
        if re.search(r"width / 2", own.get("radius", (0, ""))[1]) and "min" not in own["radius"][1]: continue
        small = False
        for side in ("width", "height", "implicitHeight", "implicitWidth"):
            k = re.fullmatch(r"(?:[\w.]*[dD]p\(|Math\.(?:max|round)\()?(\d+(?:\.\d+)?)\)?(?: \* [\w.]+)?", own.get(side, (0, ""))[1])
            if k and float(k[1]) < 12: small = True
        if small: continue
        # said without a name, the box's own properties are not in reach of what is inside it
        mine = {k[1] for l in lines[i + 1:end] if (k := re.match("^" + pad + r"(?:default |readonly |required )*property [\w<>.]+ (\w+)", l))} | {"enabled", "width", "height", "activeFocus", "radius"}
        tone = re.sub(r"(?<![\w.\"'])(" + "|".join(sorted(mine)) + r")\b(?!\s*:)", r"parent.\1", expr)
        out[j] = f'{pad}color: Theme.grit ? "transparent" : ({expr})\n\n{pad}Slab {{\n{pad}    tone: {tone}\n{pad}}}\n'
        if "border.width" in own and "?" not in own["border.width"][1] and not own["border.width"][1].endswith("{"):
            b, e = own["border.width"]; out[b] = f"{pad}border.width: Theme.grit ? 0 : ({e})"
        n += 1
    if n:
        t = "\n".join(out.get(i, l) for i, l in enumerate(lines))
        if "/parts/" in p:   # they have a Power and a Clock of their own
            t = t.replace("    Slab {\n", "    Shell.Slab {\n").replace('Theme.grit ? ', 'Shell.Theme.grit ? ')
            t = re.sub(r"\A((?:(?:pragma|//).*\n)*)(import .*\n)", r"\1\2import qs as Shell\n", t, count=1)
        elif not re.search(r"^import qs$", t, re.M): t = re.sub(r"\A((?:(?:import|pragma|//).*\n)*?)(import .*\n)", r"\1\2import qs\n", t, count=1)
        write(p, t)
    return n
done = {}
for d in ("lucidclock", "lucidlens", "lucidprint", "lucidedit", "lucidshot", "lucidkeys", "lucidlock", "lucidlock/parts", "lucidaod", "lucidosd", "lucidnotif", "luciddesktop", "lucidlumen", "lucidmoji", "lucidpolkit", "lucidprefs", "lucidui", "lucidcc", "lucidbar", "luciddocks"):
    for f in sorted(glob.glob(os.path.join(SHELL, d, "*.qml"))):
        if PICTURES.search(os.path.basename(f)) or f.endswith(("lucidbar/BarPill.qml", "lucidui/BatteryPill.qml")): continue
        k = auto_slab(os.path.relpath(f, SHELL))
        if k: done[d] = done.get(d, 0) + k
print("drawn by the general pass:", ", ".join(f"{d} {k}" for d, k in done.items()))

# notifications are cards like any other, and headings keep clear of the frame
t = read("lucidnotif/NotifSurface.qml")
t = sub(t, "        color: Theme.layer(surface.ground,", "        color: Theme.grit ? \"transparent\" : Theme.layer(surface.ground,")
t = sub(t, "        clip: true\n\n        NotifCard {\n", "        clip: true\n\n        Slab {\n            tone: surface.ground\n        }\n\n        NotifCard {\n")
write("lucidnotif/NotifSurface.qml", t)
t = read("lucidnotif/NotifGroup.qml")
t = sub(t, "            color: Theme.layer(headTones.surface,", "            Slab {\n                tone: headTones.surface\n            }\n\n            color: Theme.grit ? \"transparent\" : Theme.layer(headTones.surface,")
write("lucidnotif/NotifGroup.qml", t)
t = read("lucidnotif/NotifPillButton.qml")
t = sub(t, "        color: Theme.layer(btn.container,", "        Slab {\n            tone: btn.container\n        }\n\n        color: Theme.grit ? \"transparent\" : Theme.layer(btn.container,")
write("lucidnotif/NotifPillButton.qml", t)
t = read("lucidbar/Notifications.qml")
for side, n in (("left", 14), ("right", 14), ("top", 16), ("bottom", 14)):
    t = sub(t, f"                    anchors.{side}Margin: Theme.dp({n})\n", f"                    anchors.{side}Margin: Theme.dp(Theme.grit ? {n + 7} : {n})\n")
write("lucidbar/Notifications.qml", t)
t = read("lucidmoji/MojiFace.qml")
write("lucidmoji/MojiFace.qml", sub(t, "    readonly property real pad: Theme.dp(18)\n", "    readonly property real pad: Theme.dp(Theme.grit ? 24 : 18)\n"))

# lucid keeps every settings page that was ever opened until a minute after the
# window closes. on a small machine that is several hundred megabytes: a page is
# let go soon after it is left, and the window soon after it is closed
t = read("lucidprefs/Settings.qml")
t = sub(t, "                    // only the page on screen follows the window; every page ever\n", """                    Timer {
                        interval: 6000
                        running: paneLoader.everActive && !pane.active
                        onTriggered: {
                            paneLoader.everActive = false;
                            Qt.callLater(gc);
                        }
                    }

                    // only the page on screen follows the window; every page ever
""")
write("lucidprefs/Settings.qml", t)
t = read("lucidprefs/SettingsHost.qml")
t = sub(t, "        interval: 60000\n", "        interval: 12000\n")
t = sub(t, "            window.active = false;\n", "            window.active = false;\n            Qt.callLater(gc);\n")
write("lucidprefs/SettingsHost.qml", t)

# ---- 5f. two looks out of one set of parts ----------------------------------
# the palette says which: #0a080a is the inked Night City, #02040a its neon side.
# they differ in the pictures the parts are cut from and in a few fixed colours
shutil.copytree(os.path.join(HERE, "seed/neon"), os.path.join(SHELL, "assets/neon"), dirs_exist_ok=True)
os.makedirs(os.path.join(LUCID, "themes/neon"), exist_ok=True)
shutil.copy(os.path.join(HERE, "seed/neon.json"), os.path.join(LUCID, "themes/neon/quickshell.json"))
shutil.copy(os.path.join(HERE, "qml/Glitch.qml"), SHELL)
t = read("Prefs.qml")
write("Prefs.qml", sub(t, '    readonly property var builtinThemes: [\n', '    readonly property var builtinThemes: [\n        { "id": "neon", "name": I18n.tr("Neon 2077"), "desc": I18n.tr("Cut black glass, signal yellow, cyan and red"), "swatchBg": "#080911", "swatchAccent": "#00f0ff" },\n'))
for p in ("Theme.qml", "lucidbar/Theme.qml"):
    t = read(p)
    t, n = re.subn(r'String\(m\.shadow\)\.toLowerCase\(\) === "#0a080a"', '["#0a080a", "#02040a"].includes(String(m.shadow).toLowerCase())', t)
    if n != 1: sys.exit("build: looks")
    t = sub(t, "    readonly property bool grit: root.inked\n", """    readonly property bool grit: root.inked
    readonly property bool neon: root.grit && String(m.shadow).toLowerCase() === "#02040a"
    readonly property string artDir: root.neon ? "assets/neon/" : "assets/grit/"
    readonly property color bone: root.neon ? "#d6f4ff" : "#e6d9d2"
    readonly property color boneDim: root.neon ? "#7fa3b5" : "#a8949f"
    readonly property color folder: root.neon ? "#fcee0a" : "#d9b92c"
    readonly property color folderDark: root.neon ? "#00a7b5" : "#8a6a1c"
""")
    write(p, t)
for f in glob.glob(os.path.join(SHELL, "**/*.qml"), recursive=True):
    p = os.path.relpath(f, SHELL); t = s = read(p)
    t = t.replace('Quickshell.shellPath("assets/grit/', 'Quickshell.shellPath(Theme.artDir + "')
    if not p.endswith("Theme.qml"):
        for old, new in (("#e6d9d2", "bone"), ("#a8949f", "boneDim"), ("#d9b92c", "folder"), ("#8a6a1c", "folderDark")): t = t.replace(f'"{old}"', "Theme." + new)
    if t != s: write(p, t)

# ---- 5g. the battery: a number that reads at any charge ----------------------
t = read("lucidui/BatteryPill.qml")
t = sub(t, "(bp.low ? Theme.error : Theme.text)", "(bp.low ? Theme.error : (Theme.grit ? Theme.accent : Theme.text))")
t = sub(t, "    readonly property color emptyColor: Theme.alpha(Theme.text, 0.28)\n", """    // solid, so nothing behind the bar gets between the number and its ground. the
    // fill stays far enough from the lettering that one colour reads across its edge
    readonly property color emptyColor: bp.low ? Theme._mix(Theme.bgOpaque, Theme.error, 0.3) : Theme._mix(Theme.bgOpaque, Theme.text, 0.14)
    readonly property color fillSoft: Theme._mix(Theme.bgOpaque, bp.fillColor, bp.low ? 0.55 : (bp.charging || Theme.grit ? 0.4 : 0.34))
""")
t = t.replace("4.5 * bp.content", "(Theme.grit ? 0 : 4.5 * bp.content)").replace("10.5 * Theme.fontScale", "12 * Theme.fontScale").replace("weight: 700", "weight: 800")
t = sub(t, "bp.u(30) : bp.u(22)", "bp.u(33) : bp.u(22)"); t = sub(t, "implicitHeight: bp.u(15)", "implicitHeight: bp.u(17)")
t = sub(t, "                color: bp.fillColor\n", "                color: bp.showText ? bp.fillSoft : bp.fillColor\n")
t = sub(t, "                color: Theme.bgOpaque\n            }\n", """                color: Theme.text
            }

            // how full it is, at a glance
            Rectangle {
                visible: bp.showText
                x: Theme.grit ? 0 : bp.u(3)
                width: body.width - x * 2
                height: Math.max(2, bp.u(2))
                anchors.bottom: parent.bottom
                color: bp.fillColor
            }
""")
write("lucidui/BatteryPill.qml", t)

# ---- 5h. the looks, in the menus ---------------------------------------------
STYLE = {"cornerScale": 1, "fontFamily": "Google Sans", "envIconSet": "gravity", "workspacesStyle": "dots", "dockIconTiles": True,
         "launcherContentScale": 0.8, "lockBlur": 50, "lockDim": 40, "lockTint": True}
own = lambda *p: json.load(open(os.path.join(SRC, ".config/quickshell", *p))) if os.path.exists(os.path.join(SRC, ".config/quickshell", *p)) else {}
theirs, seed = own("lucidprefs/prefs.json"), json.load(open(os.path.join(HERE, "seed/prefs.json")))
first = {"lucid": {k: theirs.get(k, v) for k, v in STYLE.items()}, "drawn": {k: seed[k] for k in STYLE}}
first["lucid"]["glass"] = own("lucidbar/blur.json").get("value", 0.2); first["drawn"]["glass"] = 0
write("Looks.qml", open(os.path.join(HERE, "qml/Looks.qml")).read().replace("LOOK_DEFAULTS", "(" + json.dumps(first) + ")"))
t = read("Prefs.qml")
t = sub(t, "    property alias inkStyle: s.inkStyle\n", """    property alias inkStyle: s.inkStyle
    property alias lookFamily: s.lookFamily
    property alias lookKept: s.lookKept
    property alias lookLast: s.lookLast
    // city, neon, or one of lucid's own
    readonly property string look: root.currentTheme === "cyberpunk" ? "city" : (root.currentTheme === "neon" ? "neon" : "lucid")

    function wearLook(id) {
        const theme = id === "city" ? "cyberpunk" : (id === "lucid" ? (root.lookLast || "matugen") : id);
        if (theme !== root.currentTheme)
            root.themeChangeRequested(theme);

    }
""")
t = sub(t, "            property bool inkStyle: true\n", "            property bool inkStyle: true\n            property string lookFamily: \"drawn\"\n            property string lookKept: \"\"\n            property string lookLast: \"\"\n")
write("Prefs.qml", t)
t = read("lucidprefs/ThemePage.qml")
t = sub(t, '        SettingRow {\n            title: I18n.tr("Light or dark")', """        SettingRow {
            title: I18n.tr("Look")
            description: I18n.tr("Night City is drawn in ink, Neon 2077 is cut from black glass, and Lucid is the original, with any of its colour schemes below. Each keeps its own corners, font, icons and glass.")
            stacked: true

            M3Segmented {
                width: Math.min(parent.width, Theme.dp(420))
                current: Prefs.look
                options: [{
                    "key": "city",
                    "label": "Night City"
                }, {
                    "key": "neon",
                    "label": "Neon 2077"
                }, {
                    "key": "lucid",
                    "label": "Lucid"
                }]
                onChosen: (key) => {
                    return Prefs.wearLook(key);
                }
            }

        }

        SettingRow {
            title: I18n.tr("Light or dark")""")
write("lucidprefs/ThemePage.qml", t)
t = read("lucidprefs/SettingsHost.qml")
write("lucidprefs/SettingsHost.qml", sub(t, "        function general(): void {\n", "        function theme(): void {\n            host.show(\"theme\");\n        }\n\n        function general(): void {\n"))
t = read("luciddocks/Dock.qml")
t = sub(t, '        "desc": I18n.tr("Change the colour scheme"),\n        "glyph": DockIcons.palette\n    }, {\n', """        "desc": I18n.tr("Change the colour scheme"),
        "glyph": DockIcons.palette
    }].concat([["city", "Night City", I18n.tr("The inked look: rough metal and torn paint")], ["neon", "Neon 2077", I18n.tr("The neon look: cut black glass and signal colours")], ["lucid", "Lucid", I18n.tr("The original look, in the scheme you last had")]].filter((l) => {
        return l[0] !== Prefs.look;
    }).map((l) => {
        return {
            "id": "look-" + l[0],
            "name": I18n.tr("Look: %1", l[1]),
            "desc": l[2],
            "glyph": "style"
        };
    }), [{
        "id": "neonwall",
        "name": I18n.tr("Turn Wallpaper Neon"),
        "desc": I18n.tr("Makes a neon copy of this wallpaper and wears it"),
        "glyph": "auto_fix_high"
    }, {
        "id": "bar-hide",
        "name": Prefs.barAutoHide ? I18n.tr("Keep Top Bar Visible") : I18n.tr("Hide Top Bar Automatically"),
        "desc": I18n.tr("While hiding, it still shows on an empty workspace"),
        "glyph": Prefs.barAutoHide ? DockIcons.visible : DockIcons.hidden
    }, {
        "id": "dock-hide",
        "name": Prefs.dockAutoHide ? I18n.tr("Keep Dock Visible") : I18n.tr("Hide Dock Automatically"),
        "desc": I18n.tr("While hiding, it still shows on an empty workspace"),
        "glyph": Prefs.dockAutoHide ? DockIcons.visible : DockIcons.hidden
    }, {
        "id": "login",
        "name": I18n.tr("Install Login Screen"),
        "desc": I18n.tr("In the look you have on now. Opens a terminal that asks for your password"),
        "glyph": "login"
    }, {
""")
t = sub(t, '        "desc": I18n.tr("Open Lucid\'s settings"),\n        "glyph": DockIcons.settings\n    }]\n', '        "desc": I18n.tr("Open Lucid\'s settings"),\n        "glyph": DockIcons.settings\n    }])\n')
t = sub(t, '        } else if (id === "keyboard") {\n', """        } else if (id.startsWith("look-")) {
            dockWindow.menuOpen = false;
            Prefs.wearLook(id.slice(5));
        } else if (id === "neonwall") {
            dockWindow.menuOpen = false;
            Quickshell.execDetached([Quickshell.env("HOME") + "/.config/sliver/bin/sliver", "neonwear"]);
        } else if (id === "bar-hide") {
            dockWindow.menuOpen = false;
            Prefs.barAutoHide = !Prefs.barAutoHide;
        } else if (id === "dock-hide") {
            dockWindow.menuOpen = false;
            dockWindow.toggleAutoHide();
        } else if (id === "login") {
            dockWindow.menuOpen = false;
            Quickshell.execDetached(["xdg-terminal-exec", "sh", "-c", "\\"$HOME/.config/sliver/bin/sliver\\" login; printf 'Press Return to close'; read -r _"]);
        } else if (id === "keyboard") {
""")
write("luciddocks/Dock.qml", t)

t = read("shell.qml")
write("shell.qml", sub(t, "ShellRoot {\n    id: root\n", "ShellRoot {\n    id: root\n\n    Looks {\n    }\n"))

# ---- 6. the entry point, and how the shell is started -----------------------
main = open(os.path.join(HYPR, "hyprland.lua.lucid")).read()
open(os.path.join(HYPR, "init.lua"), "w").write("""-- Sliver's Hyprland config: Lucid's modules, from this folder
local DIR = os.getenv("HOME") .. "/.config/sliver/hypr"
package.path = DIR .. "/?.lua;" .. package.path

""" + main.rstrip() + """

-- your own additions, which win over everything above
local mine = loadfile(DIR .. "/user.lua")
if mine then mine() end
""")
os.remove(os.path.join(HYPR, "hyprland.lua.lucid"))
edit(os.path.join(LUCID, "launch-shell.sh"), ('exec quickshell "$@"', """# hand freed memory back quickly, and keep huge pages out of a heap this small
export MALLOC_CONF=narenas:1,dirty_decay_ms:500,muzzy_decay_ms:0,thp:never,metadata_thp:disabled
# quickshell starts itself again after a crash, without its arguments: named here
# too, or it would come back as the default config, which is Lucid
export QS_CONFIG_PATH="$HOME/.config/sliver/shell"
exec quickshell -p "$HOME/.config/sliver/shell" "$@\""""))


# the allocator settings are for the shell alone, not for what it launches
t = read("shell.qml")
t = "//@ pragma Env MALLOC_CONF=\n" + t
write("shell.qml", t)

print("built", OUT)
