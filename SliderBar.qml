import QtQuick

// The bar every slider shares: a thin slanted track that thickens a little
// under the pointer, and a slanted knob. It only draws; the slider around it
// owns the value and the mouse.
Item {
    id: bar

    property real value: 0             // 0 .. 1
    property color tint: Theme.accent
    property bool hot: false           // the pointer is on it
    property bool held: false          // it is being dragged
    property bool small: false         // on the bar and its cards: a smaller knob

    implicitHeight: 18

    SlantBar {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        height: (bar.hot || bar.held) && !bar.small ? 5 : 3
        value: bar.value
        fillColor: bar.tint

        Behavior on height {
            NumberAnimation { duration: Theme.tFast; easing.type: Theme.ease }
        }
    }

    CutBox {
        // stays inside the track at both ends
        x: (bar.width - width) * Math.max(0, Math.min(1, bar.value))
        anchors.verticalCenter: parent.verticalCenter
        width: bar.small ? 9 : 13
        height: bar.small ? (bar.held ? 13 : bar.hot ? 11 : 9) : bar.held ? 18 : bar.hot ? 16 : 13
        cut: bar.small ? 4 : 6
        cutTopLeft: false
        cutBottomRight: false
        fill: Theme.ink

        Behavior on height {
            NumberAnimation { duration: Theme.tFast; easing.type: Theme.ease }
        }
    }
}
