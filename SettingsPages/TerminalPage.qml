import QtQuick
import Quickshell
import Quickshell.Io
import "../"

// Settings -> Appearance -> Terminal
//
// The terminal and the shell in the shell's colours, its opacity, padding and
// blur (scripts/yakushi-termctl.py; the terminals it knows are in
// scripts/yakushi_terminals.py).
Item {
    id: page

    property var hostWindow: null

    readonly property string helper: Paths.script("yakushi-termctl.py")

    property bool loaded: false
    property bool matching: false
    property string detected: ""
    property string status: ""
    property real termOpacity: 1.0
    property int padding: 0
    property bool blur: true
    property int blurStrength: 3
    property bool hasPadding: true          // your terminal has a padding we can set

    // ------------------------------------------------------------------
    // Saving: one helper at a time, each setting's last value only. The
    // helper writes the whole terminal section, so two at once could undo
    // each other.
    // ------------------------------------------------------------------
    property var waiting: []                // [["opacity", "0.85"], ["enable"], ...]
    readonly property bool switching: job.running && ["enable", "disable", "blur"].indexOf(job.command[2]) >= 0

    function save(args, now) {
        waiting = waiting.filter(function(w) { return w[0] !== args[0] }).concat([args])
        if (now) {
            settle.stop()
            next()
        } else {
            settle.restart()
        }
    }

    function next() {
        if (job.running || waiting.length === 0)
            return
        job.command = ["python3", helper].concat(waiting[0])
        waiting = waiting.slice(1)
        job.running = true
    }

    function read(data) {
        if (typeof data.enabled === "boolean")
            matching = data.enabled
        if (typeof data.opacity === "number")
            termOpacity = data.opacity
        if (typeof data.padding === "number")
            padding = data.padding
        if (typeof data.blur === "boolean")
            blur = data.blur
        if (typeof data.blurStrength === "number")
            blurStrength = data.blurStrength
        if (data.terminals !== undefined)
            describe(data)
    }

    function describe(data) {
        var parts = []
        var term = data.terminal || ""
        hasPadding = data.terminalPadding !== false
        if (term !== "")
            parts.push(term + " (default" + (data.terminalColours === false ? ", blur + opacity only" : "") + ")")
        var others = data.terminals.filter(function(t) { return t !== term })
        if (others.length > 0)
            parts.push(others.join(", "))
        if (data.fish)
            parts.push(data.shell === "fish" ? "fish (login shell)" : "fish")
        detected = parts.length > 0 ? parts.join("  ·  ") : "no terminal found"
    }

    Timer {
        id: settle
        interval: 200
        onTriggered: page.next()
    }

    Process {
        id: job

        running: true
        command: ["python3", page.helper, "status"]
        onRunningChanged: if (!running && !settle.running) Qt.callLater(page.next)

        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var data = JSON.parse(text)
                    // a slider moved since: what it shows is newer than this
                    if (page.waiting.length === 0)
                        page.read(data)
                    page.status = data.message || ""
                    page.loaded = true
                } catch (e) {
                    page.status = page.loaded ? "Could not change the terminal." : "Could not read the terminal settings."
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
                title: "TERMINAL"
            }

            Divider {}

            SectionHead {
                text: "COLOURS"
                hint: page.detected
            }

            ToggleRow {
                width: parent.width
                icon: String.fromCodePoint(0xF018D)
                label: "Match terminal colours"
                checked: page.matching
                available: page.loaded && !page.switching
                onToggled: {
                    page.matching = !page.matching
                    page.status = page.matching ? "Applying colours..." : "Restoring colours..."
                    page.save([page.matching ? "enable" : "disable"], true)
                }
            }

            Slider {
                width: parent.width
                visible: page.matching
                label: "Terminal opacity  " + Math.round(page.termOpacity * 100) + "%"
                icon: "◐"
                tint: Theme.accent
                value: (page.termOpacity - 0.30) / 0.70

                onSliding: function(v) {
                    page.termOpacity = 0.30 + v * 0.70
                    page.save(["opacity", page.termOpacity.toFixed(2)], false)
                }

                onSettled: function(v) {
                    page.termOpacity = 0.30 + v * 0.70
                    page.save(["opacity", page.termOpacity.toFixed(2)], true)
                }
            }

            Slider {
                width: parent.width
                visible: page.matching && page.hasPadding
                label: "Terminal padding  " + page.padding + "px"
                icon: "▣"
                tint: Theme.accent
                value: page.padding / 40

                onSliding: function(v) {
                    var px = Math.round(v * 40)
                    if (px !== page.padding) {
                        page.padding = px
                        page.save(["padding", String(px)], false)
                    }
                }

                onSettled: function(v) {
                    page.padding = Math.round(v * 40)
                    page.save(["padding", String(page.padding)], true)
                }
            }

            ToggleRow {
                width: parent.width
                visible: page.matching
                icon: String.fromCodePoint(0xF00B5)
                label: "Background blur"
                checked: page.blur
                available: !page.switching
                onToggled: {
                    page.blur = !page.blur
                    page.save(["blur", page.blur ? "on" : "off"], true)
                }
            }

            Slider {
                width: parent.width
                visible: page.matching && page.blur
                label: "Blur strength  " + page.blurStrength
                icon: "≋"
                tint: Theme.accent
                value: (page.blurStrength - 1) / 9

                onSliding: function(v) {
                    var next = Math.round(1 + v * 9)
                    if (next !== page.blurStrength) {
                        page.blurStrength = next
                        page.save(["blur-strength", String(next)], false)
                    }
                }

                onSettled: function(v) {
                    page.blurStrength = Math.round(1 + v * 9)
                    page.save(["blur-strength", String(page.blurStrength)], true)
                }
            }

            Note {
                text: page.status !== ""
                    ? page.status
                    : "Background, palette, cursor and selection follow the accent, in any terminal; with fish, command colours do too. A terminal without a config file for its colours is told them by your shell (for bash and zsh, one line in ~/.bashrc or ~/.zshrc). Blur is done by Hyprland and shows when opacity is below 100%. The first time, open a new terminal window. Off restores everything."
            }
        }
    }
}
