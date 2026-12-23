import QtQuick

// the login screen, cut from the same metal as the desktop behind it. all of its
// pictures sit beside it: sddm runs as its own user and cannot read a home folder
Rectangle {
    id: root

    readonly property real u: Math.max(0.5, Math.min(width / 1920, height / 1080))
    readonly property color bone: config.bone || "#e6d9d2"
    readonly property color dim: config.dim || "#a8949f"
    readonly property color yellow: config.yellow || "#e3d22e"
    readonly property color red: config.red || "#f1365e"
    property int user: 0
    property int session: 0
    property bool busy: false
    property string problem: ""
    property date now: new Date()
    readonly property var who: { users.count; return users.objectAt(root.user); }
    readonly property string account: root.who ? root.who.account : typed.text
    readonly property string shown: root.who ? (root.who.real || root.who.account) : ""

    function enter() {
        if (root.busy || root.account === "")
            return;

        root.busy = true;
        root.problem = "";
        sddm.login(root.account, password.text, root.session);
    }

    function pickUser(step) {
        if (users.count < 2)
            return;

        root.user = (root.user + step + users.count) % users.count;
        password.text = "";
        root.problem = "";
        password.forceActiveFocus();
    }

    width: 1920
    height: 1080
    color: "#0a080a"
    Component.onCompleted: {
        root.user = Math.max(0, userModel.lastIndex);
        root.session = Math.max(0, sessionModel.lastIndex);
        (users.count > 0 ? password : typed).forceActiveFocus();
    }

    Instantiator {
        id: users

        model: userModel
        delegate: QtObject {
            required property var model
            readonly property string account: model.name || ""
            readonly property string real: model.realName || ""
        }
    }

    Instantiator {
        id: sessions

        model: sessionModel
        delegate: QtObject {
            required property var model
            readonly property string title: model.name || ""
        }
    }

    Connections {
        target: sddm

        function onLoginFailed() {
            root.busy = false;
            root.problem = "Wrong password. Try again.";
            password.text = "";
            password.forceActiveFocus();
            shake.restart();
        }

        function onLoginSucceeded() {
            root.problem = "";
        }
    }

    // an answer that never comes must not lock the field for good
    Timer { interval: 15000; running: root.busy; onTriggered: root.busy = false }
    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = new Date() }

    Image {
        anchors.fill: parent
        source: config.background
        fillMode: Image.PreserveAspectCrop
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#a00a080a" }
            GradientStop { position: 0.35; color: "#700a080a" }
            GradientStop { position: 1; color: "#d00a080a" }
        }
    }

    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: card.top
        anchors.bottomMargin: 44 * root.u

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Qt.formatTime(root.now, Qt.locale().timeFormat(Locale.ShortFormat).toLowerCase().indexOf("a") >= 0 ? "h:mm" : "HH:mm")
            color: root.yellow
            font { family: config.font; pixelSize: 150 * root.u; weight: Font.ExtraBold }
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Qt.formatDate(root.now, "dddd, d MMMM").toUpperCase()
            color: root.bone
            font { family: config.font; pixelSize: 20 * root.u; weight: Font.Bold; letterSpacing: 2 }
        }
    }

    Item {
        id: card

        property real shift: 0

        width: 780 * root.u
        height: 372 * root.u
        x: (parent.width - width) / 2 + shift
        y: parent.height * 0.42

        SequentialAnimation {
            id: shake

            loops: 2
            NumberAnimation { target: card; property: "shift"; to: 12 * root.u; duration: 45 }
            NumberAnimation { target: card; property: "shift"; to: -12 * root.u; duration: 80 }
            NumberAnimation { target: card; property: "shift"; to: 0; duration: 45 }
        }

        Plate { anchors.fill: parent; per: 1 / root.u }

        // the man behind the visor
        Image {
            anchors { right: parent.right; bottom: parent.bottom; margins: 16 * root.u }
            height: parent.height - 32 * root.u
            width: height * 484 / 520
            source: "art/figure.png"
            mipmap: true
        }

        // a torn swipe of paint, hanging off the frame
        Item {
            x: -30 * root.u
            y: 34 * root.u
            width: hello.implicitWidth + 150 * root.u
            height: 58 * root.u

            Plate { anchors.fill: parent; art: "strip"; stretch: true; cut: [60, 0, 230, 0]; per: 80 / height }
            Text {
                id: hello

                x: 66 * root.u
                anchors.verticalCenter: parent.verticalCenter
                text: (config.greeting + (root.shown !== "" ? ", " + root.shown : "")).toUpperCase()
                color: "white"
                font { family: config.font; pixelSize: 27 * root.u; weight: Font.ExtraBold }
            }
        }

        Column {
            x: 40 * root.u
            y: 118 * root.u
            width: 400 * root.u
            spacing: 18 * root.u

            Row {
                spacing: 16 * root.u

                Item {
                    width: 64 * root.u
                    height: width

                    Plate { anchors.fill: parent; art: "slab-r"; cut: [40, 30, 40, 30]; per: 1.6 / root.u }
                    Text { anchors.centerIn: parent; text: (root.shown || "?").slice(0, 2).toUpperCase(); color: "white"; font { family: config.font; pixelSize: 22 * root.u; weight: Font.ExtraBold } }
                }

                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 3 * root.u

                    Text { visible: users.count > 0; text: root.shown; color: root.bone; font { family: config.font; pixelSize: 22 * root.u; weight: Font.Bold } }
                    TextInput {
                        id: typed

                        visible: users.count === 0
                        width: 250 * root.u
                        color: root.bone
                        font { family: config.font; pixelSize: 22 * root.u }
                        onAccepted: password.forceActiveFocus()
                        Text { visible: typed.text === ""; text: "User name"; color: root.dim; font: typed.font }
                    }
                    Text {
                        text: users.count > 1 ? "Click to switch user" : (sessions.count > root.session && sessions.objectAt(root.session) ? sessions.objectAt(root.session).title : "")
                        color: root.dim
                        font { family: config.font; pixelSize: 13 * root.u }
                        MouseArea { anchors.fill: parent; enabled: users.count > 1; cursorShape: Qt.PointingHandCursor; onClicked: root.pickUser(1) }
                    }
                }
            }

            Row {
                spacing: 10 * root.u

                Item {
                    width: 330 * root.u
                    height: 60 * root.u

                    Plate { anchors.fill: parent; art: "field"; stretch: true; cut: [60, 30, 60, 30]; per: 82 / height }
                    Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 14 * root.u; rightMargin: 26 * root.u; bottomMargin: 5 * root.u } height: 2 * root.u; color: root.problem !== "" ? root.red : root.yellow; opacity: password.activeFocus ? 1 : 0.3 }

                    TextInput {
                        id: password

                        anchors { fill: parent; leftMargin: 22 * root.u; rightMargin: 22 * root.u }
                        verticalAlignment: TextInput.AlignVCenter
                        clip: true
                        enabled: !root.busy
                        echoMode: TextInput.Password
                        passwordCharacter: "■"
                        color: root.bone
                        selectionColor: "#a82238"
                        font { family: config.font; pixelSize: 19 * root.u; letterSpacing: 3 }
                        onAccepted: root.enter()
                        onTextEdited: root.problem = ""
                        Keys.onUpPressed: root.pickUser(-1)
                        Keys.onDownPressed: root.pickUser(1)
                    }

                    Text { visible: password.text === ""; x: 22 * root.u; anchors.verticalCenter: parent.verticalCenter; text: root.busy ? "Checking…" : "Password"; color: root.dim; font { family: config.font; pixelSize: 17 * root.u } }
                }

                Slab { u: root.u; row: true; idle: "y"; glyph: "\u{f0054}"; width: 60 * root.u; height: 60 * root.u; onClicked: root.enter() }
            }

            Text {
                text: root.problem !== "" ? root.problem : (keyboard.capsLock ? "Caps Lock is on" : " ")
                color: root.problem !== "" ? root.red : root.yellow
                font { family: config.font; pixelSize: 15 * root.u; weight: Font.Bold }
            }
        }
    }

    Row {
        anchors { left: parent.left; bottom: parent.bottom; margins: 44 * root.u }
        spacing: 14 * root.u

        Slab {
            u: root.u
            row: true
            glyph: "\u{f0379}"
            label: sessions.count > root.session && sessions.objectAt(root.session) ? sessions.objectAt(root.session).title : "Session"
            onClicked: if (sessions.count > 0) root.session = (root.session + 1) % sessions.count
        }

        Slab {
            readonly property var layout: keyboard.layouts && keyboard.layouts.length > 0 ? keyboard.layouts[keyboard.currentLayout] : null

            u: root.u
            row: true
            visible: layout !== null && layout !== undefined && layout.shortName !== ""
            glyph: "\u{f030c}"
            label: layout ? layout.shortName : ""
            onClicked: keyboard.currentLayout = (keyboard.currentLayout + 1) % keyboard.layouts.length
        }
    }

    Row {
        anchors { right: parent.right; bottom: parent.bottom; rightMargin: 44 * root.u; bottomMargin: 66 * root.u }
        spacing: 22 * root.u

        Slab { u: root.u; visible: sddm.canSuspend; glyph: "\u{f04b2}"; label: "Sleep"; onClicked: sddm.suspend() }
        Slab { u: root.u; visible: sddm.canReboot; glyph: "\u{f0709}"; label: "Restart"; onClicked: sddm.reboot() }
        Slab { u: root.u; visible: sddm.canPowerOff; glyph: "\u{f0425}"; label: "Shut down"; ink: root.red; onClicked: sddm.powerOff() }
    }
}
