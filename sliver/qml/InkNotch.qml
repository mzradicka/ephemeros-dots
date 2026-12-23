import QtQuick
import QtQuick.Shapes
import qs

// a panel growing out of the bottom edge, as one shape: its two sweeps into the
// edge, its sides and its top. filled for the plate behind it, stroked for the ink
Shape {
    id: notch

    property real sweep: 0
    property real corner: 0
    property color fill: "transparent"
    property real ink: Theme.inkW
    property color line: Theme.ink

    preferredRendererType: Shape.CurveRenderer

    ShapePath {
        strokeWidth: notch.ink > 0 ? notch.ink : -1
        strokeColor: notch.ink > 0 ? notch.line : "transparent"
        fillColor: notch.fill
        joinStyle: ShapePath.RoundJoin
        startX: -notch.sweep
        startY: notch.height

        PathArc {
            x: 0
            y: notch.height - notch.sweep
            radiusX: Math.max(0.01, notch.sweep)
            radiusY: Math.max(0.01, notch.sweep)
            direction: PathArc.Counterclockwise
        }

        PathLine {
            x: 0
            y: notch.corner
        }

        PathArc {
            x: notch.corner
            y: 0
            radiusX: Math.max(0.01, notch.corner)
            radiusY: Math.max(0.01, notch.corner)
        }

        PathLine {
            x: notch.width - notch.corner
            y: 0
        }

        PathArc {
            x: notch.width
            y: notch.corner
            radiusX: Math.max(0.01, notch.corner)
            radiusY: Math.max(0.01, notch.corner)
        }

        PathLine {
            x: notch.width
            y: notch.height - notch.sweep
        }

        PathArc {
            x: notch.width + notch.sweep
            y: notch.height
            radiusX: Math.max(0.01, notch.sweep)
            radiusY: Math.max(0.01, notch.sweep)
            direction: PathArc.Counterclockwise
        }

    }

}
