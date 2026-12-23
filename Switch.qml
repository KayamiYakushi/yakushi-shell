import QtQuick

// The on/off switch: a slanted track with a slanted knob, filled with the
// accent while on. The caller owns `checked` and reacts to `toggled`.
Item {
    id: sw

    property bool checked: false
    property bool available: true
    property bool still: false          // the row around it takes the clicks (ToggleRow)
    property bool hot: mouse.containsMouse

    signal toggled()

    implicitWidth: 38
    implicitHeight: 22
    opacity: available ? 1 : 0.4

    CutBox {
        id: track

        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        width: 38
        height: 18
        cut: 7
        cutTopLeft: false
        cutBottomRight: false
        fill: sw.checked ? Theme.accent : Theme.tint(Theme.ink, sw.hot ? 0.18 : 0.11)

        Behavior on fill {
            ColorAnimation { duration: Theme.tMid; easing.type: Easing.OutCubic }
        }

        CutBox {
            x: sw.checked ? parent.width - width - 3 : 3
            anchors.verticalCenter: parent.verticalCenter
            width: sw.hot ? 17 : 15
            height: 12
            cut: 5
            cutTopLeft: false
            cutBottomRight: false
            fill: sw.checked ? Theme.onAccent : Theme.inkSoft

            Behavior on x {
                NumberAnimation { duration: Theme.tMid; easing.type: Theme.ease }
            }
            Behavior on width {
                NumberAnimation { duration: Theme.tFast; easing.type: Theme.ease }
            }
            Behavior on fill {
                ColorAnimation { duration: Theme.tMid }
            }
        }
    }

    MouseArea {
        id: mouse

        anchors.fill: parent
        anchors.margins: -4
        hoverEnabled: true
        enabled: sw.available && !sw.still
        cursorShape: Qt.PointingHandCursor
        onClicked: sw.toggled()
    }
}
