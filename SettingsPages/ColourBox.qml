import QtQuick
import "../"

// Any colour: every shade of one hue in a field, the hues in a bar under it.
//
//   show(c)     the caller's colour (nothing is emitted)
//   colour      what is picked now
//   sliding()   while dragging
//   settled()   once, when the button is released
Item {
    id: box

    property real hue: 0
    property real sat: 0
    property real val: 1
    readonly property color colour: Qt.hsva(hue, sat, val, 1)
    readonly property bool held: fieldMouse.pressed || hueMouse.pressed

    signal sliding()
    signal settled()

    // Black has no hue and grey no strength: what was picked before is kept,
    // so the marks do not jump away under the pointer.
    function show(c) {
        if (Qt.colorEqual(c, colour))
            return
        if (c.hsvHue >= 0)
            hue = c.hsvHue
        if (c.hsvValue > 0)
            sat = c.hsvSaturation
        val = c.hsvValue
    }

    // where a mark of this size is when the pointer holds its middle, 0..1
    function along(at, length, mark) {
        return Math.max(0, Math.min(1, (at - mark / 2) / Math.max(1, length - mark)))
    }

    implicitWidth: 280
    implicitHeight: 172

    Item {
        id: field

        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: hues.top
        anchors.bottomMargin: 12

        // white to the pure hue, and black from below
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal

                GradientStop { position: 0; color: "#ffffff" }
                GradientStop { position: 1; color: Qt.hsva(box.hue, 1, 1, 1) }
            }
        }

        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: 1; color: "#000000" }
            }
        }

        Rectangle {
            anchors.fill: parent
            color: "transparent"
            border.width: 1
            border.color: fieldMouse.containsMouse ? Theme.lineHot : Theme.line
        }

        // a frame in a frame: readable on every colour
        Rectangle {
            x: box.sat * (field.width - width)
            y: (1 - box.val) * (field.height - height)
            width: 14
            height: 14
            color: box.colour
            border.width: 2
            border.color: Theme.ink

            Rectangle {
                anchors.fill: parent
                anchors.margins: -1
                color: "transparent"
                border.width: 1
                border.color: Theme.surface
            }
        }

        MouseArea {
            id: fieldMouse

            anchors.fill: parent
            anchors.margins: -5
            hoverEnabled: true
            cursorShape: Qt.CrossCursor
            preventStealing: true

            function follow(mouse) {
                box.sat = box.along(mouse.x - 5, field.width, 14)
                box.val = 1 - box.along(mouse.y - 5, field.height, 14)
                box.sliding()
            }

            onPressed: mouse => follow(mouse)
            onPositionChanged: mouse => { if (pressed) follow(mouse) }
            onReleased: box.settled()
            onCanceled: box.settled()
        }
    }

    Rectangle {
        id: hues

        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 2
        height: 12
        gradient: Gradient {
            orientation: Gradient.Horizontal

            GradientStop { position: 0; color: "#ff0000" }
            GradientStop { position: 1 / 6; color: "#ffff00" }
            GradientStop { position: 2 / 6; color: "#00ff00" }
            GradientStop { position: 3 / 6; color: "#00ffff" }
            GradientStop { position: 4 / 6; color: "#0000ff" }
            GradientStop { position: 5 / 6; color: "#ff00ff" }
            GradientStop { position: 1; color: "#ff0000" }
        }

        Rectangle {
            x: box.hue * (hues.width - width)
            anchors.verticalCenter: parent.verticalCenter
            width: 8
            height: 18
            color: Qt.hsva(box.hue, 1, 1, 1)
            border.width: 2
            border.color: Theme.ink

            Rectangle {
                anchors.fill: parent
                anchors.margins: -1
                color: "transparent"
                border.width: 1
                border.color: Theme.surface
            }
        }

        MouseArea {
            id: hueMouse

            anchors.fill: parent
            anchors.margins: -5
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            preventStealing: true

            function follow(mouse) {
                box.hue = box.along(mouse.x - 5, hues.width, 8)
                // on white, grey or black the bar alone would change nothing
                if (box.sat < 0.02)
                    box.sat = 1
                if (box.val < 0.02)
                    box.val = 1
                box.sliding()
            }

            onPressed: mouse => follow(mouse)
            onPositionChanged: mouse => { if (pressed) follow(mouse) }
            onReleased: box.settled()
            onCanceled: box.settled()
        }
    }
}
