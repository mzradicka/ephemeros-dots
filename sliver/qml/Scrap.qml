import QtQuick
import Quickshell
import Quickshell.Widgets
import qs

// an app the drawn set has no icon for, made to match: its own picture inked
// and shrunk onto the same scrap of metal, or its initial when it has none
Item {
    id: scrap

    property string source: ""
    property string letter: ""
    property real size: Theme.dp(40)
    property bool lit: false
    // how far a holder scales it up, so it is never stretched soft
    property real scaleHint: 1
    readonly property bool pictured: scrap.source !== "" && pic.status !== Image.Error

    width: scrap.size
    height: scrap.size

    Image {
        anchors.fill: parent
        source: Quickshell.shellPath("assets/grit/tile.png")
        mipmap: true
    }

    IconImage {
        id: pic

        anchors.centerIn: parent
        width: Math.round(scrap.size * 0.56)
        height: width
        source: scrap.source
        visible: scrap.pictured
        layer.enabled: scrap.pictured
        layer.smooth: true
        layer.textureSize: Qt.size(Math.ceil(width * scrap.scaleHint * 1.5), Math.ceil(height * scrap.scaleHint * 1.5))

        layer.effect: Inked {
            colorizationColor: scrap.lit ? Theme.cPrimary : "#e6d9d2"
        }

    }

    Text {
        anchors.centerIn: parent
        visible: !scrap.pictured
        text: scrap.letter
        color: scrap.lit ? Theme.cPrimary : "#e6d9d2"
        font.family: Theme.fontFamily
        font.pixelSize: Math.max(4, Math.round(scrap.size * 0.44))
        font.weight: Font.ExtraBold
    }

}
