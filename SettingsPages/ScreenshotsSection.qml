import QtQuick
import Quickshell
import Quickshell.Io
import "../"

// Settings -> Programs -> Default Apps -> Screenshots (the section at the bottom)
//
// Every screenshot goes to the clipboard. Writing it to a file as well is
// off until you turn it on here, so no folder fills up on its own. Saved by
// scripts/yakushi-screenshot.py; the next screenshot follows the switch.
Column {
    id: page

    spacing: 16

    readonly property string helper: Paths.script("yakushi-screenshot.py")

    property bool loaded: false
    property bool save: false
    property string folder: ""
    property string status: ""

    function apply(data) {
        if (typeof data.save === "boolean")
            save = data.save
        if (typeof data.folder === "string")
            folder = data.folder
        loaded = true
    }

    function shortPath(path) {
        var home = Paths.home
        return home !== "" && path.indexOf(home + "/") === 0 ? "~" + path.slice(home.length) : path
    }

    Process {
        id: getProc

        running: true
        command: ["python3", page.helper, "get"]

        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var data = JSON.parse(text)
                    if (data.ok)
                        page.apply(data)
                    else
                        page.status = data.message || ""
                } catch (e) {
                    page.status = "Could not read the screenshot settings."
                }
            }
        }
    }

    Process {
        id: setProc

        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var data = JSON.parse(text)
                    page.status = data.message || ""
                    if (data.ok)
                        page.apply(data)
                    else
                        getProc.running = true
                } catch (e) {
                    page.status = "Could not save the screenshot settings."
                }
            }
        }
    }

    component KeyRow: Item {
        property string keys: ""
        property string what: ""

        width: parent ? parent.width : 0
        height: 24

        Text {
            textFormat: Text.PlainText
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            width: 180
            text: parent.keys
            color: Theme.accent
            font.family: Theme.mono
            font.pixelSize: 11
            font.letterSpacing: 0.4
        }

        Text {
            textFormat: Text.PlainText
            anchors.left: parent.left
            anchors.leftMargin: 180
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            text: parent.what
            color: Theme.inkSoft
            font.family: Theme.mono
            font.pixelSize: 11
            elide: Text.ElideRight
        }
    }

    Text {
        textFormat: Text.PlainText
        text: "SCREENSHOTS"
        color: Theme.inkSoft
        font.family: Theme.mono
        font.pixelSize: 11
        font.letterSpacing: 0.9
    }

    ToggleRow {
        width: parent.width
        icon: String.fromCodePoint(0xF024B)
        label: "Also save to a folder"
        checked: page.save
        available: page.loaded && !setProc.running

        onToggled: {
            page.save = !page.save
            setProc.command = ["python3", page.helper, "set", "save", page.save ? "on" : "off"]
            setProc.running = true
        }
    }

    Text {
        textFormat: Text.PlainText
        width: parent.width
        wrapMode: Text.Wrap
        text: page.save
            ? "Every screenshot is copied to the clipboard and kept as a PNG in " + page.shortPath(page.folder) + "."
            : "Screenshots go to the clipboard only: paste them where you need them. Nothing is written to disk."
        color: Theme.inkMute
        font.family: Theme.mono
        font.pixelSize: 11
        lineHeight: 1.2
    }

    Rectangle {
        width: parent.width
        height: 1
        color: Theme.line
    }

    Column {
        width: parent.width
        spacing: 2

        KeyRow { keys: "SUPER + SHIFT + S"; what: "Area (drag; Esc cancels)" }
        KeyRow { keys: "SUPER + CTRL + S"; what: "Focused window" }
        KeyRow { keys: "SUPER + DELETE"; what: "Whole screen (the one you are on)" }
    }

    Text {
        textFormat: Text.PlainText
        width: parent.width
        wrapMode: Text.Wrap
        text: "Change the keys in Settings -> Input -> Keybinds."
        color: Theme.inkMute
        font.family: Theme.mono
        font.pixelSize: 10
    }

    Text {
        textFormat: Text.PlainText
        width: parent.width
        visible: page.status !== ""
        wrapMode: Text.Wrap
        text: page.status
        color: Theme.inkSoft
        font.family: Theme.mono
        font.pixelSize: 11
    }
}
