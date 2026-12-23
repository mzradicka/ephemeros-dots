import QtQuick
import qs

// what a desktop widget is cut from: the panel's frame when it is dark, a
// painted slab when it has a colour of its own
Item {
    id: art

    property color tone: Theme.bg
    readonly property bool dark: paint.kind === "d"
    readonly property bool roomy: Math.min(art.width, art.height) >= 110

    anchors.fill: parent
    anchors.margins: -Theme.dp(9)
    visible: Theme.grit && art.tone.a > 0.04

    Grit {
        anchors.fill: parent
        visible: art.visible && art.dark
        art: art.roomy ? "panel" : "rail"
    }

    Slab {
        id: paint

        tone: art.tone
        visible: art.visible && !art.dark
    }

}
