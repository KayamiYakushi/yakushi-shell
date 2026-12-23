import QtQuick

// Header button with an icon and a short label (Reload, Undo...).
Plate {
    id: hb

    property string label: ""
    property string icon: ""
    signal activated()

    width: hbRow.implicitWidth + 24
    height: 30
    color: hbMouse.containsMouse ? Theme.tint(Theme.accent, 0.16) : Theme.card

    Row {
        id: hbRow

        anchors.centerIn: parent
        spacing: 8

        Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: hb.icon
            color: hbMouse.containsMouse ? Theme.accent : Theme.inkSoft
            font.family: Theme.glyphs
            font.pixelSize: 13

            Behavior on color {
                ColorAnimation { duration: Theme.tFast }
            }
        }

        Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: hb.label
            color: hbMouse.containsMouse ? Theme.ink : Theme.inkSoft
            font.family: Theme.mono
            font.pixelSize: 10
            font.letterSpacing: 0.6

            Behavior on color {
                ColorAnimation { duration: Theme.tFast }
            }
        }
    }

    MouseArea {
        id: hbMouse

        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: hb.activated()
    }
}
