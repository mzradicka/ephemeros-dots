import QtQuick

// a drawn surface: its corners keep their drawing, edges and middle repeat
Item {
    id: plate

    property string art: "panel"
    property real per: 1
    property bool stretch: false
    property var cut: [120, 120, 120, 120]

    BorderImage {
        width: plate.width * plate.per
        height: plate.height * plate.per
        source: "art/" + plate.art + ".png"
        horizontalTileMode: BorderImage.Repeat
        verticalTileMode: plate.stretch ? BorderImage.Stretch : BorderImage.Repeat
        border { left: plate.cut[0]; top: plate.cut[1]; right: plate.cut[2]; bottom: plate.cut[3] }
        transform: Scale { xScale: 1 / plate.per; yScale: 1 / plate.per }
    }
}
