import QtQuick

// A surface inside the panel: a row, a tile, a button, a field. It takes
// what a Rectangle takes (color, border.width, border.color) and draws it in
// the shell's shape: top-right and bottom-left corners cut.
//
// It decides how much of a border is worth seeing. A quiet one (Theme.line,
// Theme.lineHot, any faint ink) is not drawn at all, the fill says enough; a
// coloured one, on something chosen, focused or dangerous, is a soft line.
// Colours never jump: every change eases.
Item {
    id: plate

    property color color: Theme.card
    property alias border: edge.border
    property real cut: Math.min(Theme.cutSmall, Math.round(Math.min(width, height) * 0.28))
    property bool cutTopLeft: false
    property bool cutTopRight: true
    property bool cutBottomRight: false
    property bool cutBottomLeft: true

    readonly property bool lined: border.width > 0 && border.color.a >= 0.2

    // only holds the border's values
    Rectangle {
        id: edge

        visible: false
        border.width: 0
        border.color: Theme.line
    }

    CutBox {
        anchors.fill: parent
        cut: plate.cut
        cutTopLeft: plate.cutTopLeft
        cutTopRight: plate.cutTopRight
        cutBottomRight: plate.cutBottomRight
        cutBottomLeft: plate.cutBottomLeft
        strokeWidth: Math.max(1, plate.border.width)

        // an outline with nothing in it still needs a body once its line is gone
        fill: plate.color.a > 0 || plate.border.width === 0 ? plate.color
            : plate.lined ? Theme.tint(plate.border.color, 0.09) : Theme.card
        stroke: plate.lined ? Theme.tint(plate.border.color, plate.border.color.a * 0.5) : Theme.tint(plate.border.color, 0)

        Behavior on fill {
            ColorAnimation { duration: Theme.tFast; easing.type: Easing.OutCubic }
        }
        Behavior on stroke {
            ColorAnimation { duration: Theme.tFast; easing.type: Easing.OutCubic }
        }
    }
}
