import QtQuick
import Quickshell
import Quickshell.Io
import qs

// two families of themes, each with a style of its own: the drawn ones (Night
// City, Neon 2077) and Lucid's originals. going from one to the other puts away
// what was set up in the first and brings back what was set up in the second.
// size, layout, hiding and gaps belong to neither and stay as they are
Scope {
    id: looks

    readonly property var first: LOOK_DEFAULTS
    readonly property string family: ["cyberpunk", "neon"].includes(Prefs.currentTheme) ? "drawn" : "lucid"
    // both files are read by the time the shell is up; before that a theme is only a guess
    property bool ready: false

    function collect(): var {
        const out = {
            "glass": Theme.blurAmount
        };
        for (const k in looks.first.lucid) if (k !== "glass") out[k] = Prefs[k]
        return out;
    }

    function wear(): void {
        if (!looks.ready)
            return;

        if (looks.family === "lucid")
            Prefs.lookLast = Prefs.currentTheme;

        if (Prefs.lookFamily === looks.family)
            return;

        let kept = {};
        try {
            kept = JSON.parse(Prefs.lookKept || "{}");
        } catch (e) {
        }
        kept[Prefs.lookFamily] = looks.collect();
        const next = Object.assign({}, looks.first[looks.family], kept[looks.family] || {});
        Prefs.lookFamily = looks.family;
        Prefs.lookKept = JSON.stringify(kept);
        for (const k in next) {
            if (k !== "glass")
                Prefs.set(k, next[k]);

        }
        Theme.setBlurAmount(next.glass);
    }

    onFamilyChanged: settle.restart()

    Connections {
        function onCurrentThemeChanged() {
            settle.restart();
        }

        target: Prefs
    }

    Timer {
        id: settle

        interval: 150
        onTriggered: looks.wear()
    }

    Timer {
        interval: 1500
        running: true
        onTriggered: {
            looks.ready = true;
            looks.wear();
        }
    }

    IpcHandler {
        target: "look"

        function wear(id: string): void {
            Prefs.wearLook(id);
        }

        function current(): string {
            return Prefs.look;
        }

    }

}
