import QtQuick
import Quickshell
import Quickshell.Io
import "../"

// Settings -> Appearance -> Launcher
//
// How fast the launcher (and the wallpaper picker) opens, and how see-through
// its card is (scripts/yakushi-launchctl.py).
Item {
    id: page

    property var hostWindow: null

    // ---- launcher animation (scripts/yakushi-launchctl.py)
    property bool launcherLoaded: false
    property int launcherAnim: 480
    function saveLauncherAnim() {
        if (launcherSet.running) {
            launcherSave.restart()          // try again once the last save is done
            return
        }
        launcherSet.command = ["python3", Paths.script("yakushi-launchctl.py"), "set", "animation", String(launcherAnim)]
        launcherSet.running = true
    }

    Process {
        id: launcherGet

        running: true
        command: ["python3", Paths.script("yakushi-launchctl.py"), "get"]

        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var data = JSON.parse(text)
                    if (data.ok && typeof data.animationMs === "number")
                        page.launcherAnim = data.animationMs
                    if (data.ok && typeof data.opacity === "number") {
                        page.launcherOpacity = data.opacity
                        page.launcherOpacitySet = true
                    }
                } catch (e) {
                }
                page.launcherLoaded = true
            }
        }
    }

    Process {
        id: launcherSet
    }

    Timer {
        id: launcherSave
        interval: 150
        onTriggered: page.saveLauncherAnim()
    }

    // ---- launcher card opacity; until set it follows Panel opacity
    property bool launcherOpacitySet: false
    property real launcherOpacity: 0.8
    readonly property real launcherOpacityShown: launcherOpacitySet ? launcherOpacity : Theme.glass

    function saveLauncherOpacity() {
        if (launcherOpacityProc.running) {
            launcherOpacitySave.restart()
            return
        }
        launcherOpacityProc.command = ["python3", Paths.script("yakushi-launchctl.py"), "set", "opacity", launcherOpacity.toFixed(2)]
        launcherOpacityProc.running = true
    }

    Process {
        id: launcherOpacityProc
    }

    Timer {
        id: launcherOpacitySave
        interval: 150
        onTriggered: page.saveLauncherOpacity()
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
                title: "LAUNCHER"
            }

            Divider {}

            SectionHead {
                text: "OPENING"
                action: "TRY IT"
                // open the launcher to see the new speed and opacity
                onActivated: Quickshell.execDetached([Paths.shell + "/bin/yakushi", "launcher"])
            }

            Slider {
                width: parent.width
                opacity: page.launcherLoaded ? 1 : 0.35
                enabled: page.launcherLoaded
                label: "Opening animation  " + (page.launcherAnim > 0 ? page.launcherAnim + " ms" : "off")
                icon: String.fromCodePoint(0xF0954)
                tint: Theme.accent
                value: page.launcherAnim / 1000

                // in steps of 20 ms
                onSliding: function(v) {
                    var next = Math.round(v * 50) * 20
                    if (next !== page.launcherAnim) {
                        page.launcherAnim = next
                        launcherSave.restart()
                    }
                }

                onSettled: function(v) {
                    page.launcherAnim = Math.round(v * 50) * 20
                    launcherSave.stop()
                    page.saveLauncherAnim()
                }
            }

            Slider {
                width: parent.width
                opacity: page.launcherLoaded ? 1 : 0.35
                enabled: page.launcherLoaded
                label: "Launcher opacity  " + Math.round(page.launcherOpacityShown * 100) + "%"
                icon: "◐"
                tint: Theme.accent
                value: (page.launcherOpacityShown - 0.30) / 0.70

                // in steps of 1 %
                onSliding: function(v) {
                    var next = Math.round(30 + v * 70) / 100
                    if (next !== page.launcherOpacity || !page.launcherOpacitySet) {
                        page.launcherOpacity = next
                        page.launcherOpacitySet = true
                        launcherOpacitySave.restart()
                    }
                }

                onSettled: function(v) {
                    page.launcherOpacity = Math.round(30 + v * 70) / 100
                    page.launcherOpacitySet = true
                    launcherOpacitySave.stop()
                    page.saveLauncherOpacity()
                }
            }
        }
    }
}
