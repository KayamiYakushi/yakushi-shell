import QtQuick
import "../"

// Settings -> Appearance -> Theme
//
// The accent colour (presets or any #rrggbb) and how see-through the shell's
// panels are. Both live in Theme and are saved by ThemeState when Settings
// closes.
Item {
    id: page

    property var hostWindow: null

    // ------------------------------------------------------------------
    // Accent
    // ------------------------------------------------------------------
    function hexOf(c) {
        function h(v) {
            var s = Math.round(v * 255).toString(16)
            return s.length < 2 ? "0" + s : s
        }
        return "#" + h(c.r) + h(c.g) + h(c.b)
    }

    function applyCustom(raw) {
        var value = raw.trim()
        if (value.charAt(0) !== "#")
            value = "#" + value
        if (/^#[0-9a-fA-F]{6}$/.test(value)) {
            Theme.accent = value.toLowerCase()
            return true
        }
        return false
    }

    ScrollHint {
        flick: flick
    }

    Flickable {
        id: flick

        anchors.fill: parent
        contentWidth: width
        contentHeight: body.height + 8
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        Column {
            id: body

            width: flick.width
            spacing: 16

            PageTitle {
                width: parent.width
                title: "THEME"
            }

            Divider {}

            SectionHead { text: "ACCENT" }

            Grid {
                id: presetGrid

                width: parent.width
                columns: 5
                columnSpacing: 10
                rowSpacing: 10

                Repeater {
                    model: Theme.presets

                    delegate: Plate {
                        required property var modelData
                        readonly property bool selected: Qt.colorEqual(Theme.accent, modelData.accent)

                        width: (presetGrid.width - 4 * presetGrid.columnSpacing) / 5
                        height: 40
                        color: Theme.card
                        border.width: 1
                        border.color: selected
                            ? modelData.accent
                            : (presetMouse.containsMouse ? Theme.lineHot : Theme.line)

                        Behavior on border.color {
                            ColorAnimation { duration: Theme.tFast }
                        }

                        Row {
                            anchors.centerIn: parent
                            spacing: 8

                            Plate {
                                width: 12
                                height: 12
                                color: modelData.accent
                                border.width: 1
                                border.color: Theme.inkSoft
                                anchors.verticalCenter: parent.verticalCenter
                            }

                            Text {
                                textFormat: Text.PlainText
                                text: modelData.name
                                color: parent.parent.selected ? Theme.ink : Theme.inkSoft
                                font.family: Theme.mono
                                font.pixelSize: 11
                                font.letterSpacing: 0.4
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }

                        MouseArea {
                            id: presetMouse

                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: Theme.accent = modelData.accent
                        }
                    }
                }
            }

            // Custom colour: any #rrggbb
            Item {
                width: parent.width
                height: 30

                Text {
                    id: customIcon

                    textFormat: Text.PlainText
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    width: 22
                    text: String.fromCodePoint(0xF03D8)
                    color: Theme.accent
                    font.family: Theme.glyphs
                    font.pixelSize: 14
                }

                Text {
                    textFormat: Text.PlainText
                    anchors.left: customIcon.right
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Custom colour"
                    color: Theme.ink
                    font.family: Theme.mono
                    font.pixelSize: 13
                    font.letterSpacing: 0.3
                }

                Plate {
                    id: hexField

                    property bool invalid: false

                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    width: 132
                    height: 26
                    color: Theme.groove
                    border.width: 1
                    border.color: invalid
                        ? Theme.alert
                        : (hexInput.activeFocus ? Theme.accent : Theme.line)

                    Rectangle {
                        id: swatch

                        anchors.left: parent.left
                        anchors.leftMargin: 7
                        anchors.verticalCenter: parent.verticalCenter
                        width: 12
                        height: 12
                        color: Theme.accent
                    }

                    TextInput {
                        id: hexInput

                        anchors.left: swatch.right
                        anchors.leftMargin: 8
                        anchors.right: parent.right
                        anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        text: page.hexOf(Theme.accent)
                        maximumLength: 7
                        color: Theme.ink
                        selectionColor: Theme.tint(Theme.accent, 0.4)
                        font.family: Theme.mono
                        font.pixelSize: 11
                        font.letterSpacing: 0.4
                        selectByMouse: true

                        onTextEdited: hexField.invalid = false

                        onAccepted: {
                            hexField.invalid = !page.applyCustom(text)
                            if (!hexField.invalid)
                                focus = false
                        }

                        onActiveFocusChanged: {
                            if (!activeFocus) {
                                hexField.invalid = false
                                text = Qt.binding(function() { return page.hexOf(Theme.accent) })
                            }
                        }
                    }
                }
            }

            Divider {}

            SectionHead { text: "GLASS" }

            Slider {
                width: parent.width
                label: "Panel opacity  " + Math.round(Theme.glass * 100) + "%"
                icon: "◐"
                tint: Theme.accent
                value: (Theme.glass - 0.40) / 0.60

                onSliding: function(v) {
                    Theme.glass = 0.40 + (v * 0.60)
                }

                onSettled: function(v) {
                    Theme.glass = 0.40 + (v * 0.60)
                }
            }
        }
    }
}
