import QtQuick
import QtQuick.Effects
import qs

// a picture gone over in ink: its colours out, bone on whatever is under it.
// for layer.effect on an icon an app brought along
MultiEffect {
    saturation: -1
    brightness: 0.12
    contrast: 0.3
    colorization: 1
    colorizationColor: "#e6d9d2"
}
