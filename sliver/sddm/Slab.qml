import QtQuick

// a button cut from steel, or painted when it is the one you are on
Item {
    id: slab

    property string label: ""
    property string glyph: ""
    property string idle: "d"
    property color ink: "#e6d9d2"
    property real u: 1
    property bool row: false
    readonly property bool hot: area.containsMouse || slab.activeFocus
    readonly property color shade: slab.hot || slab.idle === "y" ? "#17120a" : slab.ink

    signal clicked()

    activeFocusOnTab: true
    Keys.onReturnPressed: slab.clicked()
    Keys.onEnterPressed: slab.clicked()
    Keys.onSpacePressed: slab.clicked()
    implicitWidth: slab.row ? line.implicitWidth + 36 * slab.u : 84 * slab.u
    implicitHeight: slab.row ? 44 * slab.u : 84 * slab.u
    rotation: slab.hot && !slab.row ? -3 : 0
    scale: area.pressed ? 0.95 : 1

    Plate {
        anchors.fill: parent
        art: "slab-" + (slab.hot ? "y" : slab.idle)
        cut: [40, 30, 40, 30]
        per: Math.max(1.6 / slab.u, 84 / Math.max(1, slab.width), 64 / Math.max(1, slab.height))
    }

    Row {
        id: line

        visible: slab.row
        anchors.centerIn: parent
        spacing: 10 * slab.u

        Text { visible: slab.glyph !== ""; anchors.verticalCenter: parent.verticalCenter; text: slab.glyph; color: slab.shade; font.family: config.font; font.pixelSize: 20 * slab.u }
        Text { visible: slab.label !== ""; anchors.verticalCenter: parent.verticalCenter; text: slab.label.toUpperCase(); color: slab.shade; font.family: config.font; font.pixelSize: 15 * slab.u; font.weight: Font.Bold }
    }

    Text { visible: !slab.row; anchors.centerIn: parent; text: slab.glyph; color: slab.shade; font.family: config.font; font.pixelSize: 34 * slab.u }
    Text { visible: !slab.row; anchors { top: parent.bottom; topMargin: 8 * slab.u; horizontalCenter: parent.horizontalCenter } text: slab.label.toUpperCase(); color: "#e6d9d2"; font.family: config.font; font.pixelSize: 12 * slab.u; font.weight: Font.Bold }

    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: slab.clicked() }
}
