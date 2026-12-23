import QtQuick

// Page heading used at the top of each Settings page: a slanted accent mark
// and the title.
//
// When the page is one tab of a group in the page list (Programs, Appearance,
// Input: SettingsWindow `pages[].tabs`), the heading names the group's tabs
// instead: the open one as the title, with the accent mark under it, its
// siblings smaller beside it, in the list's order. Click one to open it
// (Ctrl + Tab does the same).
Item {
    id: heading

    property string title: ""

    // the Settings window, from the page this heading sits on
    readonly property var host: {
        for (var p = heading.parent; p; p = p.parent)
            if (p.hostWindow !== undefined)
                return p.hostWindow
        return null
    }
    readonly property var tabs: host && host.pages[host.page].tabs ? host.pages[host.page].tabs : null

    implicitHeight: 28

    // the width the heading needs (to place things beside it)
    readonly property real needed: (tabs ? tabRow.width : label.x + label.implicitWidth) + 24

    CutBox {
        visible: !heading.tabs
        anchors.verticalCenter: parent.verticalCenter
        width: 9
        height: 18
        cut: 6
        cutTopLeft: false
        cutBottomRight: false
        fill: Theme.accent
    }

    Text {
        id: label

        visible: !heading.tabs
        textFormat: Text.PlainText
        x: 20
        anchors.verticalCenter: parent.verticalCenter
        text: heading.title
        color: Theme.ink
        font.family: Theme.mono
        font.pixelSize: 20
        font.bold: true
        font.letterSpacing: 2
    }

    Row {
        id: tabRow

        visible: !!heading.tabs
        anchors.verticalCenter: parent.verticalCenter
        spacing: 20

        Repeater {
            model: heading.tabs || []

            delegate: Text {
                id: tab

                required property var modelData
                required property int index
                readonly property bool here: heading.host && heading.host.tab === index

                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: modelData.name.toUpperCase()
                color: here ? Theme.ink : tabMouse.containsMouse ? Theme.inkSoft : Theme.inkMute
                font.family: Theme.mono
                font.pixelSize: here ? 20 : 11
                font.bold: true
                font.letterSpacing: here ? 2 : 0.8

                Behavior on color {
                    ColorAnimation { duration: Theme.tFast }
                }

                // the mark grows in under the open tab, as wide as its name
                CutBox {
                    property real grown: 1

                    y: parent.height + 2
                    // (the last letter's spacing is not part of the name)
                    width: tab.here ? (tab.width - tab.font.letterSpacing) * grown : 0
                    height: 4
                    cut: 4
                    cutTopLeft: false
                    cutBottomRight: false
                    fill: Theme.accent
                    visible: width > 4

                    NumberAnimation on grown {
                        running: tab.here
                        from: 0.2
                        to: 1
                        duration: Theme.tSlow
                        easing.type: Theme.ease
                    }
                }

                MouseArea {
                    id: tabMouse

                    enabled: !tab.here
                    anchors.fill: parent
                    anchors.margins: -8
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: heading.host.tab = tab.index
                }
            }
        }
    }
}
