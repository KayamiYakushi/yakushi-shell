import QtQuick
import "../"

// One strip of options (Tasks, Programs): the chosen one lies on an accent
// plate that slides to the next choice. `options` should stay constant (a new
// array rebuilds the buttons); put numbers that change in `counts`.
Plate {
    id: seg

    property var options: []           // [[key, label], ...]
    property var counts: ({})          // key -> number shown after the label
    property string current: ""

    signal chose(string key)

    width: segRow.width + 6
    height: 36
    cut: 9

    readonly property Item chosen: {
        for (var i = 0; i < buttons.count; i++) {
            var b = buttons.itemAt(i)
            if (b && b.on)
                return b
        }
        return null
    }

    CutBox {
        id: slide

        // no gliding in when the strip first appears
        property bool ready: false
        Component.onCompleted: Qt.callLater(function() { slide.ready = true })

        visible: seg.chosen !== null
        x: 3 + (seg.chosen ? seg.chosen.x : 0)
        y: 3
        width: seg.chosen ? seg.chosen.width : 0
        height: seg.height - 6
        cut: 7
        cutTopLeft: false
        cutBottomRight: false
        fill: Theme.tint(Theme.accent, 0.22)

        Behavior on x {
            enabled: slide.ready
            NumberAnimation { duration: Theme.tMid; easing.type: Theme.ease }
        }
        Behavior on width {
            enabled: slide.ready
            NumberAnimation { duration: Theme.tMid; easing.type: Theme.ease }
        }
    }

    Row {
        id: segRow

        x: 3
        y: 3

        Repeater {
            id: buttons

            model: seg.options

            delegate: Item {
                id: option

                required property var modelData
                required property int index
                readonly property bool on: seg.current === modelData[0]

                width: Math.ceil(optionText.implicitWidth) + 28
                height: seg.height - 6

                Text {
                    id: optionText

                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    text: option.modelData[1] + (seg.counts[option.modelData[0]] !== undefined ? "  " + seg.counts[option.modelData[0]] : "")
                    color: option.on || optionMouse.containsMouse ? Theme.ink : Theme.inkSoft
                    font.family: Theme.mono
                    font.pixelSize: 11
                    font.letterSpacing: 0.5
                    font.bold: option.on

                    Behavior on color {
                        ColorAnimation { duration: Theme.tFast }
                    }
                }

                MouseArea {
                    id: optionMouse

                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: seg.chose(option.modelData[0])
                }
            }
        }
    }
}
