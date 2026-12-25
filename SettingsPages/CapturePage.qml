import QtQuick
import "../"

// Settings -> Environment -> Screenshots & Clipboard
Item {
    id: page

    property var hostWindow: null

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
                title: "SCREENSHOTS & CLIPBOARD"
            }

            Divider {}

            ScreenshotsSection {
                width: parent.width
            }

            Divider {}

            ClipboardSection {
                width: parent.width
            }
        }
    }
}
