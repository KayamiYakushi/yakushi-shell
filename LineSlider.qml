import QtQuick

// Compact slider without a header (SliderBar). `value` is owned
// by the caller; `sliding` fires while dragging, `settled` on release.
Item {
    id: root

    property real value: 0
    property color tint: Theme.accent
    property bool dimmed: false

    signal sliding(real value)
    signal settled(real value)

    implicitHeight: 18

    readonly property real shown: Math.max(0, Math.min(1, value))

    SliderBar {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        value: root.shown
        tint: root.dimmed ? Theme.inkMute : root.tint
        hot: mouse.containsMouse
        held: mouse.pressed
    }

    MouseArea {
        id: mouse

        anchors.fill: parent
        anchors.topMargin: -4
        anchors.bottomMargin: -4
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        preventStealing: true

        function valueAt(x) {
            return Math.max(0, Math.min(1, x / Math.max(1, width)))
        }

        onPressed: function(event) { root.sliding(valueAt(event.x)) }
        onPositionChanged: function(event) { if (pressed) root.sliding(valueAt(event.x)) }
        onReleased: function(event) { root.settled(valueAt(event.x)) }
    }
}
