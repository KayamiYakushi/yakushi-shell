import QtQuick
import "../"

// Icon + label + switch, in the same visual language as the
// sliders. Emits `toggled` on click; the caller owns `checked`.
Item {
    id: row

    property string icon: ""
    property string label: ""
    property string note: ""           // a quiet remark after the label
    property bool checked: false
    property bool available: true

    signal toggled()

    implicitHeight: 30
    opacity: available ? 1.0 : 0.35

    Behavior on opacity {
        NumberAnimation { duration: Theme.tFast }
    }

    Text {
        id: iconText

        textFormat: Text.PlainText
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        width: 26
        text: row.icon
        color: Theme.accent
        font.family: Theme.glyphs
        font.pixelSize: 15
    }

    Text {
        id: labelText

        textFormat: Text.PlainText
        anchors.left: iconText.right
        anchors.verticalCenter: parent.verticalCenter
        width: Math.min(implicitWidth, track.x - 12 - x)
        text: row.label
        elide: Text.ElideRight
        color: Theme.ink
        font.family: Theme.mono
        font.pixelSize: 13
    }

    Text {
        textFormat: Text.PlainText
        visible: row.note !== ""
        anchors.left: labelText.right
        anchors.leftMargin: 12
        anchors.right: track.left
        anchors.rightMargin: 14
        anchors.baseline: labelText.baseline
        text: row.note
        elide: Text.ElideRight
        color: Theme.inkMute
        font.family: Theme.mono
        font.pixelSize: 11
    }

    Switch {
        id: track

        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        checked: row.checked
        hot: mouse.containsMouse
        still: true
    }

    MouseArea {
        id: mouse

        anchors.fill: parent
        hoverEnabled: true
        enabled: row.available
        cursorShape: Qt.PointingHandCursor
        onClicked: row.toggled()
    }
}
