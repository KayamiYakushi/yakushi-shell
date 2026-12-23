import QtQuick

// Labelled 0..1 slider used across Settings.
//
//   value       the caller's value (the slider never overwrites it)
//   sliding(v)  while dragging
//   settled(v)  once, when the button is released
Item {
    id: slider

    property string label: ""
    property string icon: ""
    property real value: 0
    property color tint: Theme.accent

    signal sliding(real value)
    signal settled(real value)

    // While dragging the knob follows the pointer, otherwise the caller.
    property bool dragging: false
    property real dragValue: 0
    readonly property real shown: Math.max(0, Math.min(1, dragging ? dragValue : value))

    implicitHeight: 50

    // ---- caption: glyph + label
    Text {
        id: glyph

        textFormat: Text.PlainText
        anchors.left: parent.left
        anchors.top: parent.top
        width: 26
        text: slider.icon
        color: slider.tint
        font.family: Theme.glyphs
        font.pixelSize: 15
    }

    Text {
        textFormat: Text.PlainText
        anchors.left: glyph.right
        anchors.right: parent.right
        anchors.verticalCenter: glyph.verticalCenter
        text: slider.label
        color: Theme.ink
        font.family: Theme.mono
        font.pixelSize: 13
        elide: Text.ElideRight
    }

    // ---- bar
    Item {
        id: bar

        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 2
        height: 18

        SliderBar {
            id: groove

            anchors.fill: parent
            value: slider.shown
            tint: slider.tint
            hot: barMouse.containsMouse
            held: slider.dragging

            Behavior on value {
                enabled: !slider.dragging
                NumberAnimation { duration: Theme.tMid; easing.type: Theme.ease }
            }
        }

        MouseArea {
            id: barMouse

            anchors.fill: parent
            anchors.margins: -6
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            preventStealing: true

            function follow(px) {
                slider.dragValue = Math.max(0, Math.min(1, px / Math.max(1, groove.width)))
                slider.sliding(slider.dragValue)
            }

            onPressed: function(mouse) {
                slider.dragging = true
                follow(mouse.x)
            }

            onPositionChanged: function(mouse) {
                if (pressed)
                    follow(mouse.x)
            }

            onReleased: {
                slider.settled(slider.dragValue)
                slider.dragging = false
            }

            onCanceled: slider.dragging = false
        }
    }
}
