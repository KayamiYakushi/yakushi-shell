import QtQuick
import Quickshell
import Quickshell.Io
import "../"

// Settings -> Appearance -> Apps
//
// How the programs you open look: light or dark, and GTK apps in the shell's
// colours (scripts/yakushi-schemectl.py, yakushi-gtkctl.py). The terminal has
// a tab of its own (TerminalPage).
Item {
    id: page

    property var hostWindow: null

    // ---- apps light / dark (scripts/yakushi-schemectl.py)
    property string scheme: ""          // "dark" | "light", "" until known
    property string schemeNote: ""

    function setScheme(value) {
        if (schemeJob.running || value === scheme)
            return
        scheme = value                  // the cards answer at once
        schemeJob.command = ["python3", Paths.script("yakushi-schemectl.py"), "set", value]
        schemeJob.running = true
    }

    Process {
        id: schemeJob

        command: ["python3", Paths.script("yakushi-schemectl.py"), "get"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var d = JSON.parse(text)
                    page.scheme = d.scheme
                    page.schemeNote = d.message
                        || (d.portal === false ? "Install xdg-desktop-portal-gtk so Files and other GTK4 apps follow too." : "")
                } catch (e) {
                    page.schemeNote = "Could not read the app theme."
                }
            }
        }
    }

    // first load
    Component.onCompleted: {
        schemeJob.running = true
        appsGet.running = true
        strengthJob.running = true
    }

    // ------------------------------------------------------------------
    // GTK apps: colours, file manager opacity and blur (yakushi-gtkctl.py)
    // ------------------------------------------------------------------
    property bool appsLoaded: false
    property bool appsColours: false
    property real filesOpacity: 1.0
    property bool filesBlur: true
    property int blurStrength: 3            // Hyprland's one strength, shared with the Terminal page
    property string appsStatus: ""
    property bool filesOpen: false          // Files (Nautilus) is running
    property bool appsChanged: false        // changed since this page opened

    function readApps(data) {
        if (typeof data.colours === "boolean")
            appsColours = data.colours
        if (typeof data.filesOpacity === "number")
            filesOpacity = data.filesOpacity
        if (typeof data.filesBlur === "boolean")
            filesBlur = data.filesBlur
        if (typeof data.filesOpen === "boolean")
            filesOpen = data.filesOpen
    }

    // GTK reads its style only at start-up: open Files windows keep the old
    // look until Files restarts. Done only on request (a running copy would
    // be cut short).
    function reopenFiles() {
        if (appsReopen.running)
            return
        appsStatus = "Reopening Files..."
        appsReopen.running = true
    }

    Process {
        id: appsReopen

        command: ["python3", Paths.script("yakushi-gtkctl.py"), "reopen"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var data = JSON.parse(text)
                    page.appsStatus = data.message || ""
                    page.appsChanged = false
                    if (typeof data.filesOpen === "boolean")
                        page.filesOpen = data.filesOpen
                } catch (e) {
                    page.appsStatus = "Could not reopen Files."
                }
            }
        }
    }

    function setAppsColours(on) {
        if (appsSet.running)
            return
        appsColours = on
        appsSet.command = ["python3", Paths.script("yakushi-gtkctl.py"), "set", "colours", on ? "on" : "off"]
        appsSet.running = true
    }

    function setFilesBlur(on) {
        if (appsSet.running)
            return
        filesBlur = on
        appsSet.command = ["python3", Paths.script("yakushi-gtkctl.py"), "set", "blur", on ? "on" : "off"]
        appsSet.running = true
    }

    // Kept by yakushi-termctl.py; one save at a time, the last value wins.
    property bool strengthWaiting: false

    function saveBlurStrength() {
        strengthDebounce.stop()
        if (strengthJob.running) {
            strengthWaiting = true
            return
        }
        strengthWaiting = false
        strengthJob.command = ["python3", Paths.script("yakushi-termctl.py"), "blur-strength", String(blurStrength)]
        strengthJob.running = true
    }

    Timer {
        id: strengthDebounce
        interval: 200
        onTriggered: page.saveBlurStrength()
    }

    Process {
        id: strengthJob

        command: ["python3", Paths.script("yakushi-termctl.py"), "status"]
        onRunningChanged: if (!running && page.strengthWaiting) Qt.callLater(page.saveBlurStrength)

        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var data = JSON.parse(text)
                    // the slider moved since: what it shows is newer than this
                    if (typeof data.blurStrength === "number" && !page.strengthWaiting && !strengthDebounce.running)
                        page.blurStrength = data.blurStrength
                    if (data.ok === false)
                        page.appsStatus = data.message || ""
                } catch (e) {
                    page.appsStatus = "Could not read or save the blur strength."
                }
            }
        }
    }

    function saveFilesOpacity() {
        if (appsSet.running) {
            filesOpacityDebounce.restart()      // after the save that is running
            return
        }
        appsSet.command = ["python3", Paths.script("yakushi-gtkctl.py"), "set", "opacity", filesOpacity.toFixed(2)]
        appsSet.running = true
    }

    Timer {
        id: filesOpacityDebounce
        interval: 200
        onTriggered: page.saveFilesOpacity()
    }

    Process {
        id: appsGet

        command: ["python3", Paths.script("yakushi-gtkctl.py"), "get"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var data = JSON.parse(text)
                    if (data.ok) {
                        page.readApps(data)
                        page.appsLoaded = true
                    } else {
                        page.appsStatus = data.message || ""
                    }
                } catch (e) {
                    page.appsStatus = "Could not read the app settings."
                }
            }
        }
    }

    Process {
        id: appsSet

        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var data = JSON.parse(text)
                    page.appsStatus = data.message || ""
                    if (data.ok) {
                        page.readApps(data)
                        page.appsChanged = true
                    } else {
                        appsGet.running = true
                    }
                } catch (e) {
                    page.appsStatus = "Could not save the app settings."
                }
            }
        }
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
                title: "APPS"
            }

            Divider {}

            // ---------------- Apps: light / dark ----------------
            SectionHead {
                text: "LIGHT OR DARK"
                hint: "GTK 3 · GTK 4 · Files · Firefox"
            }

            Row {
                id: schemeRow

                width: parent.width
                spacing: 10

                Repeater {
                    model: [
                        { key: "dark", label: "DARK", jp: "暗", hint: "Dark windows everywhere",
                          paper: "#161616", bar: "#262626", ink: "#e6e6e6" },
                        { key: "light", label: "LIGHT", jp: "明", hint: "Light windows everywhere",
                          paper: "#f4f4f4", bar: "#dcdcdc", ink: "#2a2a2a" }
                    ]

                    delegate: Plate {
                        id: schemeCard

                        required property var modelData
                        readonly property bool selected: page.scheme === modelData.key

                        width: (schemeRow.width - schemeRow.spacing) / 2
                        height: 64
                        color: selected ? Theme.tint(Theme.accent, 0.10) : Theme.card
                        border.width: 1
                        border.color: selected
                            ? Theme.accent
                            : (schemeMouse.containsMouse ? Theme.lineHot : Theme.line)

                        Behavior on color {
                            ColorAnimation { duration: Theme.tFast }
                        }

                        // a tiny app window in that scheme
                        Rectangle {
                            id: miniWindow

                            anchors.left: parent.left
                            anchors.leftMargin: 14
                            anchors.verticalCenter: parent.verticalCenter
                            width: 54
                            height: 38
                            color: schemeCard.modelData.paper
                            border.width: 1
                            border.color: schemeCard.selected ? Theme.accent : Theme.inkMute
                            clip: true

                            Rectangle {
                                width: parent.width
                                height: 9
                                color: schemeCard.modelData.bar
                            }

                            Repeater {
                                model: 3

                                Rectangle {
                                    required property int index

                                    x: 7
                                    y: 14 + index * 7
                                    width: index === 1 ? 26 : 36
                                    height: 3
                                    color: index === 0 && schemeCard.selected ? Theme.accent : schemeCard.modelData.ink
                                    opacity: index === 0 ? 1 : 0.55
                                }
                            }
                        }

                        Column {
                            anchors.left: miniWindow.right
                            anchors.leftMargin: 14
                            anchors.right: parent.right
                            anchors.rightMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 4

                            Row {
                                spacing: 8

                                Text {
                                    textFormat: Text.PlainText
                                    text: schemeCard.modelData.label
                                    color: schemeCard.selected ? Theme.accent : Theme.ink
                                    font.family: Theme.mono
                                    font.pixelSize: 12
                                    font.bold: true
                                    font.letterSpacing: 0.9
                                }

                                Text {
                                    textFormat: Text.PlainText
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: schemeCard.modelData.jp
                                    color: Theme.inkSoft
                                    font.family: "Noto Sans CJK JP"
                                    font.pixelSize: 11
                                }
                            }

                            Text {
                                textFormat: Text.PlainText
                                width: parent.width
                                text: schemeCard.modelData.hint
                                color: Theme.inkSoft
                                font.family: Theme.mono
                                font.pixelSize: 11
                                elide: Text.ElideRight
                            }
                        }

                        MouseArea {
                            id: schemeMouse

                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: page.setScheme(schemeCard.modelData.key)
                        }
                    }
                }
            }

            Note {
                visible: page.schemeNote !== ""
                text: page.schemeNote
            }

            Divider {}

            // ---------------- GTK apps in the shell's colours ----------------
            SectionHead {
                text: "COLOURS"
                hint: "Files, Celluloid, Meld and other GTK apps"
            }

            ToggleRow {
                width: parent.width
                icon: String.fromCodePoint(0xF024B)
                label: "Match app colours"
                checked: page.appsColours
                available: page.appsLoaded && !appsSet.running
                onToggled: page.setAppsColours(!page.appsColours)
            }

            Slider {
                width: parent.width
                // always shown, so it can be found; usable once the colours are on
                opacity: page.appsColours ? 1 : 0.35
                enabled: page.appsColours && page.appsLoaded
                label: "File manager opacity  " + Math.round(page.filesOpacity * 100) + "%"
                    + (page.appsColours ? "" : "   (turn on Match app colours)")
                icon: "◐"
                tint: Theme.accent
                value: (page.filesOpacity - 0.30) / 0.70

                onSliding: function(v) {
                    page.filesOpacity = 0.30 + v * 0.70
                    filesOpacityDebounce.restart()
                }

                onSettled: function(v) {
                    page.filesOpacity = 0.30 + v * 0.70
                    filesOpacityDebounce.stop()
                    page.saveFilesOpacity()
                }
            }

            ToggleRow {
                width: parent.width
                icon: String.fromCodePoint(0xF00B5)
                label: "File manager blur"
                checked: page.filesBlur
                available: page.appsColours && page.appsLoaded && !appsSet.running
                onToggled: page.setFilesBlur(!page.filesBlur)
            }

            Slider {
                width: parent.width
                visible: page.filesBlur
                opacity: page.appsColours ? 1 : 0.35
                enabled: page.appsColours && page.appsLoaded
                label: "File manager blur strength  " + page.blurStrength + "   (shared with terminal and launcher)"
                icon: "≋"
                tint: Theme.accent
                value: (page.blurStrength - 1) / 9

                onSliding: function(v) {
                    var next = Math.round(1 + v * 9)
                    if (next !== page.blurStrength) {
                        page.blurStrength = next
                        strengthDebounce.restart()
                    }
                }

                onSettled: function(v) {
                    page.blurStrength = Math.round(1 + v * 9)
                    page.saveBlurStrength()
                }
            }

            Note {
                text: page.appsStatus !== ""
                    ? page.appsStatus
                    : "Apps take the shell's surfaces and accent. The opacity is for the file manager only: its background lets the wallpaper through (blurred, if you like), text and icons stay solid. Apps that are open change when reopened. Off brings back plain Adwaita."
            }

            // open Files windows keep the old look until Files restarts
            Row {
                visible: page.appsChanged && page.filesOpen
                spacing: 12

                HeaderButton {
                    label: "REOPEN FILES"
                    icon: String.fromCodePoint(0xF0450)
                    onActivated: page.reopenFiles()
                }

                Text {
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Files is open with the old look"
                    color: Theme.inkSoft
                    font.family: Theme.mono
                    font.pixelSize: 11
                }
            }
        }
    }
}
