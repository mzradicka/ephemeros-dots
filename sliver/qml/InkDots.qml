import QtQuick
import Quickshell
import qs

// a halftone shadow in the bottom right corner of a panel
Image {
    property real inset: Theme.inkW

    anchors.right: parent.right
    anchors.bottom: parent.bottom
    anchors.margins: inset
    width: Math.min(sourceSize.width, parent.width - inset * 2)
    height: Math.min(sourceSize.height, parent.height - inset * 2)
    fillMode: Image.Pad
    horizontalAlignment: Image.AlignRight
    verticalAlignment: Image.AlignBottom
    source: Quickshell.shellPath("assets/halftone.png")
    visible: Theme.inked
    opacity: 0.55
}
