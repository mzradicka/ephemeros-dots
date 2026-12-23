import QtQuick
import Quickshell
import qs

// the drawn stand-in for a filled box: steel, yellow paint or red paint,
// whichever the colour it was going to have comes nearest to
Item {
    id: slab

    property color tone: Theme.surfaceHigh
    readonly property string kind: {
        const c = slab.tone;
        if (c.a < 0.04)
            return "";

        // a wash of colour is steel that lets some of what is under it through
        if (c.a < 0.3)
            return "d";

        // pale paint has dark lettering on it, which steel would swallow
        if (c.hsvSaturation < 0.42 && c.hsvValue > 0.62)
            return "p";

        if (c.hsvSaturation > 0.45 && c.hsvValue > 0.5) {
            if (c.hsvHue > 0.1 && c.hsvHue < 0.2)
                return "y";

            if (c.hsvHue < 0.06 || c.hsvHue > 0.9)
                return "r";

            if (Theme.neon && c.hsvHue > 0.44 && c.hsvHue < 0.56)
                return "c";

        }
        return "d";
    }
    // small ones take the drawing smaller, so their ends never meet
    readonly property real per: Math.max(2, 84 / Math.max(1, slab.width), 64 / Math.max(1, slab.height))

    anchors.fill: parent
    visible: Theme.grit && slab.kind !== ""
    opacity: slab.tone.a < 0.3 ? 0.7 : 1

    Rectangle {
        anchors.fill: parent
        visible: slab.kind === "p"
        color: slab.tone
    }

    BorderImage {
        visible: slab.kind !== "p"
        width: slab.width * slab.per
        height: slab.height * slab.per
        source: Theme.grit && slab.kind !== "" && slab.kind !== "p" ? Quickshell.shellPath("assets/grit/slab-" + slab.kind + ".png") : ""
        horizontalTileMode: BorderImage.Repeat
        verticalTileMode: BorderImage.Repeat
        transform: Scale {
            xScale: 1 / slab.per
            yScale: 1 / slab.per
        }

        border {
            left: 40
            top: 30
            right: 40
            bottom: 30
        }

    }

}
