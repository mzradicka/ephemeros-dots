import QtQuick
import qs

// a heading over a bad line, for the neon look: red and cyan come apart from it
// for a moment as it shows, and once in a while after. put it over a Text
Item {
    id: glitch

    required property Text on
    property bool live: visible
    property real slip: 0
    property int beat: 0

    anchors.fill: on
    visible: Theme.neon && glitch.on.visible

    onLiveChanged: {
        if (glitch.live)
            burst.restart();

    }

    component Ghost: Text {
        text: glitch.on.text
        font: glitch.on.font
        horizontalAlignment: glitch.on.horizontalAlignment
        verticalAlignment: glitch.on.verticalAlignment
        width: glitch.width
        height: glitch.height
        elide: glitch.on.elide
        opacity: glitch.slip === 0 ? 0 : 0.75
    }

    Ghost {
        x: -glitch.slip
        color: "#ff003c"
    }

    Ghost {
        x: glitch.slip
        y: glitch.slip / 3
        color: "#00f0ff"
    }

    Timer {
        id: burst

        interval: 45
        repeat: true
        onTriggered: {
            glitch.beat = (glitch.beat + 1) % 9;
            glitch.slip = glitch.beat === 0 ? 0 : (Math.random() - 0.4) * Theme.dp(9);
            if (glitch.beat === 0) {
                stop();
                again.restart();
            }
        }
    }

    Timer {
        id: again

        interval: 4000 + Math.random() * 6000
        onTriggered: {
            if (glitch.live)
                burst.restart();

        }
    }

}
