import QtQuick
import Quickshell
import qs

// a surface drawn by hand (draw.py): the corners keep their drawing, the edges
// and the middle repeat. `per` is how many pixels of the picture make one here
Item {
    id: grit

    // panel, rail, plate-a/b/c, field, strip or tag; "" picks panel or rail by size
    property string art: ""
    readonly property string pick: grit.art !== "" ? grit.art : (grit.width >= 250 && grit.height >= 250 ? "panel" : (grit.width < 140 ? "plate-a" : "rail"))
    readonly property var specs: ({
        "panel": [120, 120, 120, 120, 640], "rail": [110, 40, 110, 40, 106], "field": [60, 30, 60, 30, 82],
        "plate-a": [60, 20, 60, 20, 58], "plate-b": [60, 20, 60, 20, 58], "plate-c": [60, 20, 60, 20, 58],
        "strip": [60, 0, 230, 0, 80], "tag": [40, 0, 50, 0, 60]
    })
    readonly property var cut: grit.specs[grit.pick]
    readonly property bool painted: grit.pick === "strip" || grit.pick === "tag"
    readonly property real per: grit.pick === "panel" ? Math.max(1, 242 / Math.max(1, grit.width), 242 / Math.max(1, grit.height)) : (grit.pick === "rail" ? 1.6 : Math.max(1, grit.cut[4] / Math.max(1, grit.height)))
    // paint on something narrower than its two ends is squeezed, not folded over
    readonly property real squeeze: Math.min(1, grit.width * grit.per / (grit.cut[0] + grit.cut[2] + 2))

    visible: Theme.grit

    BorderImage {
        width: grit.width * grit.per / grit.squeeze
        height: grit.height * grit.per
        transformOrigin: Item.TopLeft
        transform: Scale {
            xScale: grit.squeeze / grit.per
            yScale: 1 / grit.per
        }
        source: Theme.grit ? Quickshell.shellPath("assets/grit/" + grit.pick + ".png") : ""
        horizontalTileMode: BorderImage.Repeat
        verticalTileMode: grit.pick === "panel" ? BorderImage.Repeat : BorderImage.Stretch

        border {
            left: grit.cut[0]
            top: grit.cut[1]
            right: grit.cut[2]
            bottom: grit.cut[3]
        }

    }

}
