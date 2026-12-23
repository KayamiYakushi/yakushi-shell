import QtQuick
import Quickshell.Io
import "../"

// Settings -> Appearance -> Lights: the lights of the keyboard, the mouse, the
// mainboard, the memory... Pick a device (or all), an effect and a colour;
// click or drag over single lights to colour only those.
//
// scripts/yakushi-lightsctl.py talks to the devices (through OpenRGB) while the
// page is open; what goes back and forth is described at its top. The page
// owns nothing: it sends orders and shows how the devices look afterwards.
Item {
    id: page

    property var hostWindow: null

    // ------------------------------------------------------------------
    // What the helper says
    // ------------------------------------------------------------------
    property var status: ({ status: "starting" })
    property var settings: ({ on: true, restore: true, keep: false })
    property var devices: []
    property var looks: ({})                     // by device id
    readonly property bool ready: status.status === "ready"
    readonly property bool live: ready && settings.on && devices.length > 0

    function hexOf(c) {
        function h(v) {
            var s = Math.round(v * 255).toString(16)
            return s.length < 2 ? "0" + s : s
        }
        return "#" + h(c.r) + h(c.g) + h(c.b)
    }

    function send(order) {
        if (helper.running)
            helper.write(JSON.stringify(order) + "\n")
    }

    function hear(news) {
        if (news.status) {
            status = news
            if (news.status === "starting")      // it may not be saved yet
                send({ do: "accent", colour: hexOf(Theme.accent) })
        } else if (news.settings) {
            settings = news.settings
        } else if (news.devices) {
            devices = news.devices
            picked = picked.filter(function(led) { return device && led < device.leds.length })
        } else if (news.looks) {
            var byId = {}
            news.looks.forEach(function(look) { byId[look.id] = look })
            looks = byId
        }
    }

    Process {
        id: helper

        command: ["python3", Paths.script("yakushi-lightsctl.py"), "stream"]
        running: true
        stdinEnabled: true

        stdout: SplitParser {
            onRead: function(line) {
                try {
                    var news = JSON.parse(line)
                } catch (e) {
                    return
                }
                page.hear(news)
            }
        }

        onExited: if (!retry.running) page.status = { status: "failed", what: "" }
    }

    // once more, from the start (openrgb was installed, or it did not start)
    function again() {
        status = { status: "starting" }
        helper.running = false
        retry.restart()
    }

    Timer {
        id: retry
        interval: 300
        onTriggered: helper.running = true
    }

    Connections {
        target: Theme

        function onAccentChanged() {
            page.send({ do: "accent", colour: page.hexOf(Theme.accent) })
            page.showTarget()
        }
    }

    // ------------------------------------------------------------------
    // What is being changed: one device or all, some of its lights or all
    // ------------------------------------------------------------------
    property int chosen: -1                      // a device id, -1: all
    property var picked: []                      // lights of the chosen device
    property int slot: 0                         // which colour of an effect with several

    readonly property var device: {
        if (devices.length === 1)
            return devices[0]
        for (var i = 0; i < devices.length; i++)
            if (devices[i].id === chosen)
                return devices[i]
        return null
    }
    readonly property var scope: device ? [device] : devices

    onChosenChanged: {
        picked = []
        slot = 0
    }

    function lookOf(d) {
        return d && looks[d.id] || null
    }

    function modeOf(d) {
        var look = lookOf(d)
        return look && d.modes[look.mode] || null
    }

    // the first device in question whose effect has this (a speed, ...)
    function having(what) {
        for (var i = 0; i < scope.length; i++) {
            var mode = modeOf(scope[i])
            if (mode && (what === "directions" ? mode.directions.length > 0 : mode[what]))
                return scope[i]
        }
        return null
    }

    function change(what) {
        what.do = "change"
        what.device = device ? device.id : null
        send(what)
    }

    // the effects to choose from: of all devices, the ones at least two share
    readonly property var effects: {
        var names = [], times = {}
        scope.forEach(function(d) {
            d.modes.forEach(function(mode) {
                if (!times[mode.name])
                    names.push(mode.name)
                times[mode.name] = (times[mode.name] || 0) + 1
            })
        })
        if (scope.length > 1) {
            names = names.filter(function(name) { return times[name] > 1 })
            var first = names.slice()            // the same number: in the devices' own order
            names.sort(function(a, b) { return times[b] - times[a] || first.indexOf(a) - first.indexOf(b) })
        }
        return names.map(function(name) { return { name: name, times: times[name] } })
    }

    function showing(effect) {
        var some = false
        for (var i = 0; i < scope.length; i++) {
            var mode = modeOf(scope[i])
            if (mode && mode.name === effect)
                some = true
            else if (scope[i].modes.some(function(m) { return m.name === effect }))
                return false
        }
        return some
    }

    // ------------------------------------------------------------------
    // Colours
    // ------------------------------------------------------------------

    // the colours of an effect that has several, else []
    readonly property var slots: {
        var look = lookOf(device), mode = modeOf(device)
        return look && mode && mode.slots && mode.slots[1] > 1 && look.colouring === 2 ? look.slots : []
    }

    // the colour there is now: "#rrggbb", "accent", "" when the effect has none
    readonly property string target: {
        var look = lookOf(device || devices[0])
        if (!look)
            return ""
        if (look.colouring === 2)
            return look.slots[slots.length ? Math.min(slot, slots.length - 1) : 0] || ""
        if (look.colouring !== 1 || !look.colours)
            return ""
        var led = device && picked.length ? picked[0] : 0
        return look.linked ? "accent" : "#" + look.colours.substr(led * 6, 6)
    }

    onTargetChanged: showTarget()

    function showTarget() {
        if (target !== "" && !mixer.held)
            mixer.show(target === "accent" ? Theme.accent : Qt.color(target))
    }

    function paint(colour, live) {
        var order
        if (device && !picked.length && slots.length) {
            var next = slots.slice()
            next[Math.min(slot, next.length - 1)] = colour
            order = { do: "change", device: device.id, slots: next }
        } else {
            order = { do: "paint", device: device ? device.id : null, leds: picked.length ? picked : null, colour: colour }
        }
        if (live)
            order.live = true
        send(order)
    }

    // every light of a device as "#rrggbb", "" for a dark one. The effects
    // move on the device, not here: this shows the colours they are made of.
    function coloursOf(d) {
        var look = lookOf(d), mode = modeOf(d), count = d ? d.leds.length : 0, out = []
        for (var i = 0; i < count; i++) {
            var c = ""
            if (!look || !settings.on || !mode || mode.name === "Off")
                c = ""
            else if (look.colouring === 1)
                c = "#" + look.colours.substr(i * 6, 6)
            else if (look.colouring === 2 && look.slots.length)
                c = look.slots[Math.floor(i * look.slots.length / count)]
            else
                c = hexOf(Qt.hsva(i / Math.max(2, count), 0.75, 1, 1))
            out.push(c === "accent" ? hexOf(Theme.accent) : c === "#000000" ? "" : c)
        }
        return out
    }

    // OpenRGB's kinds of devices -> what to call them, and their glyphs
    readonly property var kinds: [
        ["Mainboard", 0xF0697], ["Memory", 0xF035B], ["Graphics card", 0xF0FB2], ["Cooler", 0xF0210],
        ["LED strip", 0xF1051], ["Keyboard", 0xF030C], ["Mouse", 0xF037D], ["Mouse mat", 0xF1475],
        ["Headset", 0xF02CB], ["Headset stand", 0xF02CB], ["Game controller", 0xF0297], ["Light", 0xF0335],
        ["Speaker", 0xF04C3], ["Virtual", 0xF01A7], ["Storage", 0xF02CA], ["Case", 0xF01C5],
        ["Microphone", 0xF036C], ["Accessory", 0xF061A], ["Keypad", 0xF061C], ["Laptop", 0xF0322],
        ["Monitor", 0xF0379]
    ]

    function kindOf(d) {
        var kind = kinds[d.kind] || ["Device", 0xF0FB0]
        return { name: kind[0], glyph: String.fromCodePoint(kind[1]) }
    }

    // ------------------------------------------------------------------
    // Parts
    // ------------------------------------------------------------------

    // a device: glyph, name, what it does, and its lights as a thin strip
    component Tile: Rectangle {
        id: tile

        property string glyph: ""
        property string name: ""
        property string detail: ""
        property var colours: []
        property bool on: false
        readonly property int bits: Math.min(24, colours.length)

        signal activated()

        height: 52
        color: on ? Theme.tint(Theme.accent, 0.10) : Theme.card
        border.width: 1
        border.color: on ? Theme.accent : tileMouse.containsMouse ? Theme.lineHot : Theme.line

        Behavior on border.color {
            ColorAnimation { duration: Theme.tFast }
        }

        Text {
            id: tileGlyph

            textFormat: Text.PlainText
            x: 12
            y: 14
            width: 26
            text: tile.glyph
            color: tile.on ? Theme.accent : Theme.inkSoft
            font.family: Theme.glyphs
            font.pixelSize: 17
        }

        Text {
            textFormat: Text.PlainText
            anchors.left: tileGlyph.right
            anchors.right: parent.right
            anchors.rightMargin: 10
            y: 9
            text: tile.name
            elide: Text.ElideRight
            color: tile.on || tileMouse.containsMouse ? Theme.ink : Theme.inkSoft
            font.family: Theme.mono
            font.pixelSize: 11
        }

        Text {
            textFormat: Text.PlainText
            anchors.left: tileGlyph.right
            anchors.right: parent.right
            anchors.rightMargin: 10
            y: 25
            text: tile.detail
            elide: Text.ElideRight
            color: Theme.inkMute
            font.family: Theme.mono
            font.pixelSize: 9
        }

        Row {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 1

            Repeater {
                model: tile.bits

                delegate: Rectangle {
                    required property int index
                    readonly property string shine: tile.colours[Math.floor(index * tile.colours.length / tile.bits)] || ""

                    width: (tile.width - 2) / tile.bits
                    height: 3
                    color: shine === "" ? Theme.groove : shine
                }
            }
        }

        MouseArea {
            id: tileMouse

            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: tile.activated()
        }
    }

    // an effect
    component Chip: Rectangle {
        id: chip

        property string label: ""
        property string count: ""
        property bool on: false

        signal activated()

        width: Math.ceil(chipRow.implicitWidth) + 24
        height: 28
        color: on ? Theme.tint(Theme.accent, 0.14) : chipMouse.containsMouse ? Theme.tint(Theme.ink, 0.05) : Theme.card
        border.width: 1
        border.color: on ? Theme.accent : chipMouse.containsMouse ? Theme.lineHot : Theme.line

        Behavior on border.color {
            ColorAnimation { duration: Theme.tFast }
        }

        Row {
            id: chipRow

            anchors.centerIn: parent
            spacing: 8

            Text {
                textFormat: Text.PlainText
                text: chip.label
                color: chip.on || chipMouse.containsMouse ? Theme.ink : Theme.inkSoft
                font.family: Theme.mono
                font.pixelSize: 10
                font.letterSpacing: 1
            }

            Text {
                visible: text !== ""
                textFormat: Text.PlainText
                text: chip.count
                color: Theme.inkMute
                font.family: Theme.mono
                font.pixelSize: 10
            }
        }

        MouseArea {
            id: chipMouse

            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: chip.activated()
        }
    }

    // ------------------------------------------------------------------
    // Layout
    // ------------------------------------------------------------------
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
                title: "LIGHTS"
            }

            Divider {}

            ToggleRow {
                visible: page.status.status !== "missing" && !notice.visible
                width: parent.width
                icon: String.fromCodePoint(0xF0335)
                label: "All lights"
                note: page.settings.on ? "" : "Dark. They come back as they were."
                checked: page.settings.on
                onToggled: page.send({ do: "set", on: !page.settings.on })
            }

            // ---------------- nothing to change (yet) ----------------
            Column {
                id: notice

                readonly property string phase: page.status.status
                readonly property bool busy: phase === "starting" || phase === "looking"

                visible: !page.ready || page.devices.length === 0
                width: parent.width
                topPadding: 40
                spacing: 10

                Text {
                    textFormat: Text.PlainText
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: String.fromCodePoint(0xF0335)
                    color: notice.busy ? Theme.accent : Theme.inkSoft
                    font.family: Theme.glyphs
                    font.pixelSize: 24
                }

                Text {
                    textFormat: Text.PlainText
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: notice.busy ? "LOOKING FOR YOUR DEVICES"
                        : notice.phase === "missing" ? "OPENRGB IS NOT INSTALLED"
                        : notice.phase === "failed" ? "OPENRGB DOES NOT ANSWER"
                        : "NO DEVICE WITH LIGHTS FOUND"
                    color: Theme.inkSoft
                    font.family: Theme.mono
                    font.pixelSize: 11
                    font.letterSpacing: 1
                }

                SlantBar {
                    visible: notice.busy
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 240
                    height: 6
                    value: (page.status.percent || 0) / 100
                }

                Text {
                    textFormat: Text.PlainText
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(implicitWidth, notice.width - 80)
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    lineHeight: 1.4
                    text: notice.busy ? page.status.what || " "
                        : notice.phase === "missing" ? "It is in the official repositories and knows the devices:  sudo pacman -S openrgb"
                        : notice.phase === "failed" ? page.status.what || " "
                        : "If OpenRGB was only just installed, restart the computer once: only then may it reach the devices."
                    color: Theme.inkMute
                    font.family: Theme.mono
                    font.pixelSize: 9
                }

                HeaderButton {
                    visible: !notice.busy
                    anchors.horizontalCenter: parent.horizontalCenter
                    icon: String.fromCodePoint(0xF0349)
                    label: "LOOK AGAIN"
                    onActivated: page.ready ? page.send({ do: "rescan" }) : page.again()
                }
            }

            // ---------------- everything else ----------------
            Column {
                visible: !notice.visible
                width: parent.width
                spacing: 16
                enabled: page.live
                opacity: page.live ? 1 : 0.35

                Behavior on opacity {
                    NumberAnimation { duration: Theme.tFast }
                }

                Divider {}

                SectionHead {
                    text: "DEVICES"
                    action: "LOOK AGAIN"
                    onActivated: page.send({ do: "rescan" })
                }

                Grid {
                    id: tiles

                    width: parent.width
                    columns: 3
                    columnSpacing: 10
                    rowSpacing: 10

                    Tile {
                        visible: page.devices.length > 1
                        width: (tiles.width - 20) / 3
                        glyph: String.fromCodePoint(0xF0FB0)
                        name: "All devices"
                        detail: page.devices.length + " devices"
                        colours: page.devices.map(function(d) { return page.coloursOf(d)[0] || "" })
                        on: page.device === null
                        onActivated: page.chosen = -1
                    }

                    Repeater {
                        model: page.devices

                        delegate: Tile {
                            required property var modelData
                            readonly property var kind: page.kindOf(modelData)
                            readonly property var mode: page.modeOf(modelData)

                            width: (tiles.width - 20) / 3
                            glyph: kind.glyph
                            name: modelData.name
                            detail: kind.name + (modelData.asleep ? "  ·  Asleep or off" : mode ? "  ·  " + mode.name : "")
                            colours: page.coloursOf(modelData)
                            on: !!page.device && page.device.id === modelData.id
                            onActivated: page.chosen = modelData.id
                        }
                    }
                }

                // ---------------- the lights of one device ----------------
                Divider {
                    visible: stage.visible
                }

                SectionHead {
                    visible: stage.visible
                    text: "LIGHTS"
                    hint: stage.hovered !== "" ? stage.hovered
                        : page.picked.length ? page.picked.length + " picked: a colour goes only to " + (page.picked.length > 1 ? "them" : "it")
                        : "Click or drag over some to colour only those"
                    action: page.picked.length ? "PICK NONE" : ""
                    onActivated: page.picked = []
                }

                LightsStage {
                    id: stage

                    visible: !!page.device && page.device.leds.length > 1
                    width: parent.width
                    device: page.device
                    colours: page.device ? page.coloursOf(page.device) : []
                    picked: page.picked
                    onChose: function(leds, on) {
                        page.picked = on
                            ? page.picked.concat(leds.filter(function(led) { return page.picked.indexOf(led) < 0 }))
                            : page.picked.filter(function(led) { return leds.indexOf(led) < 0 })
                    }
                }

                // ---------------- colour (beside the lights: both in view) ----------------
                Divider {}

                SectionHead {
                    text: "COLOUR"
                    hint: page.target === "" ? "This effect has its own colours; choose one to leave it"
                        : page.picked.length ? "For the picked lights"
                        : page.slots.length ? "Colour " + (Math.min(page.slot, page.slots.length - 1) + 1) + " of the effect"
                        : page.device ? "" : "For all devices"
                }

                Item {
                    width: parent.width
                    height: Math.max(mixer.height, choices.height)

                    ColourBox {
                        id: mixer

                        width: Math.round(parent.width * 0.42)
                        height: Math.max(172, choices.height)
                        onSliding: page.paint(page.hexOf(colour), true)
                        onSettled: {
                            page.paint(page.hexOf(colour), false)
                            Qt.callLater(page.showTarget)
                        }
                        Component.onCompleted: page.showTarget()
                    }

                    Column {
                        id: choices

                        anchors.left: mixer.right
                        anchors.leftMargin: 20
                        anchors.right: parent.right
                        spacing: 10

                        // the colours an effect goes through: choose the one to change
                        Row {
                            readonly property var range: page.slots.length ? page.modeOf(page.device).slots : [0, 0]

                            visible: page.slots.length > 0 && !page.picked.length
                            spacing: 8

                            Repeater {
                                model: page.slots.length

                                delegate: Rectangle {
                                    required property int index
                                    readonly property bool on: Math.min(page.slot, page.slots.length - 1) === index
                                    readonly property string shine: page.slots[index] || ""

                                    width: 26
                                    height: 26
                                    color: "transparent"
                                    border.width: on ? 2 : 1
                                    border.color: on ? Theme.ink : slotMouse.containsMouse ? Theme.inkSoft : Theme.lineHot

                                    Rectangle {
                                        anchors.fill: parent
                                        anchors.margins: parent.on ? 4 : 1
                                        color: parent.shine === "accent" ? Theme.accent : parent.shine || "transparent"
                                    }

                                    MouseArea {
                                        id: slotMouse

                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: page.slot = index
                                    }
                                }
                            }

                            IconButton {
                                visible: parent.range[0] < parent.range[1]
                                width: 26
                                height: 26
                                glyph: "+"
                                available: page.slots.length < parent.range[1]
                                onActivated: {
                                    page.change({ slots: page.slots.concat([page.slots[page.slots.length - 1]]) })
                                    page.slot = page.slots.length
                                }
                            }

                            IconButton {
                                visible: parent.range[0] < parent.range[1]
                                width: 26
                                height: 26
                                glyph: "−"
                                available: page.slots.length > Math.max(1, parent.range[0])
                                onActivated: {
                                    var rest = page.slots.slice()
                                    rest.splice(Math.min(page.slot, rest.length - 1), 1)
                                    page.change({ slots: rest })
                                }
                            }
                        }

                        Grid {
                            id: swatches

                            width: parent.width
                            columns: 4
                            columnSpacing: 8
                            rowSpacing: 8

                            Repeater {
                                // the accent first: it is followed when it changes
                                model: [{ name: "ACCENT", accent: "accent" }].concat(Theme.presets, [{ name: "DARK", accent: "#000000" }])

                                delegate: Rectangle {
                                    id: swatch

                                    required property var modelData
                                    readonly property bool on: page.target === modelData.accent
                                    readonly property color shine: modelData.accent === "accent" ? Theme.accent : modelData.accent

                                    width: (swatches.width - 24) / 4
                                    height: 32
                                    color: Theme.card
                                    border.width: 1
                                    border.color: on ? (modelData.accent === "#000000" ? Theme.ink : shine)
                                        : swatchMouse.containsMouse ? Theme.lineHot : Theme.line

                                    Behavior on border.color {
                                        ColorAnimation { duration: Theme.tFast }
                                    }

                                    Row {
                                        anchors.centerIn: parent
                                        spacing: 7

                                        Rectangle {
                                            anchors.verticalCenter: parent.verticalCenter
                                            width: 12
                                            height: 12
                                            color: swatch.shine
                                            border.width: 1
                                            border.color: Theme.inkSoft
                                        }

                                        Text {
                                            anchors.verticalCenter: parent.verticalCenter
                                            textFormat: Text.PlainText
                                            text: swatch.modelData.name
                                            color: swatch.on ? Theme.ink : Theme.inkSoft
                                            font.family: Theme.mono
                                            font.pixelSize: 10
                                            font.letterSpacing: 1
                                        }
                                    }

                                    MouseArea {
                                        id: swatchMouse

                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: page.paint(swatch.modelData.accent, false)
                                    }
                                }
                            }
                        }

                        Rectangle {
                            id: hexField

                            property bool invalid: false
                            readonly property string now: page.target === "accent" ? page.hexOf(Theme.accent) : page.target

                            width: 132
                            height: 26
                            color: Theme.groove
                            border.width: 1
                            border.color: invalid ? Theme.alert : hexInput.activeFocus ? Theme.accent : Theme.line

                            Rectangle {
                                id: hexSwatch

                                anchors.left: parent.left
                                anchors.leftMargin: 7
                                anchors.verticalCenter: parent.verticalCenter
                                width: 12
                                height: 12
                                color: hexField.now === "" ? "transparent" : hexField.now
                                border.width: 1
                                border.color: Theme.lineHot
                            }

                            TextInput {
                                id: hexInput

                                anchors.left: hexSwatch.right
                                anchors.leftMargin: 8
                                anchors.right: parent.right
                                anchors.rightMargin: 8
                                anchors.verticalCenter: parent.verticalCenter
                                text: hexField.now
                                maximumLength: 7
                                color: Theme.ink
                                selectionColor: Theme.tint(Theme.accent, 0.4)
                                font.family: Theme.mono
                                font.pixelSize: 11
                                font.letterSpacing: 1
                                selectByMouse: true

                                onTextEdited: hexField.invalid = false

                                onAccepted: {
                                    var value = text.trim().replace(/^#?/, "#").toLowerCase()
                                    hexField.invalid = !/^#[0-9a-f]{6}$/.test(value)
                                    if (!hexField.invalid) {
                                        page.paint(value, false)
                                        focus = false
                                    }
                                }

                                onActiveFocusChanged: {
                                    if (!activeFocus) {
                                        hexField.invalid = false
                                        text = Qt.binding(function() { return hexField.now })
                                    }
                                }
                            }
                        }
                    }
                }

                // ---------------- effect ----------------
                Divider {}

                SectionHead {
                    readonly property var mode: page.modeOf(page.device)

                    text: "EFFECT"
                    // into the device's own memory: it shows it on any computer
                    action: mode && mode.store ? "STORE IN DEVICE" : ""
                    onActivated: {
                        page.send({ do: "store", device: page.device.id })
                        stored.restart()
                    }
                    hint: stored.running ? "Stored: the device shows it on any computer" : ""

                    Timer {
                        id: stored
                        interval: 3000
                    }
                }

                Flow {
                    width: parent.width
                    spacing: 8

                    Repeater {
                        model: page.effects

                        delegate: Chip {
                            required property var modelData

                            label: modelData.name.toUpperCase()
                            // of all devices: how many have it
                            count: modelData.times < page.scope.length ? String(modelData.times) : ""
                            on: page.showing(modelData.name)
                            onActivated: page.change({ mode: modelData.name })
                        }
                    }
                }

                Row {
                    id: strengths

                    readonly property var fast: page.having("speed")
                    readonly property var bright: page.having("brightness")
                    readonly property int each: fast && bright ? (width - 30) / 2 : width

                    visible: !!fast || !!bright
                    width: parent.width
                    spacing: 30

                    Slider {
                        readonly property real now: strengths.fast ? page.lookOf(strengths.fast).speed : 0

                        visible: !!strengths.fast
                        width: strengths.each
                        label: "Speed  " + Math.round(shown * 100) + "%"
                        icon: String.fromCodePoint(0xF04C5)
                        value: now
                        onSliding: v => page.change({ speed: v, live: true })
                        onSettled: v => page.change({ speed: v })
                    }

                    Slider {
                        readonly property real now: strengths.bright ? page.lookOf(strengths.bright).brightness : 0

                        visible: !!strengths.bright
                        width: strengths.each
                        label: "Brightness  " + Math.round(shown * 100) + "%"
                        icon: String.fromCodePoint(0xF00DF)
                        value: now
                        onSliding: v => page.change({ brightness: v, live: true })
                        onSettled: v => page.change({ brightness: v })
                    }
                }

                Item {
                    id: ways

                    readonly property var turning: page.having("directions")
                    // as text: the buttons are rebuilt only when it changes
                    readonly property string offered: turning ? page.modeOf(turning).directions.join("") : ""
                    readonly property var names: ["←  LEFT", "→  RIGHT", "↑  UP", "↓  DOWN", "↔  ACROSS", "↕  UP AND DOWN"]

                    visible: offered !== ""
                    width: parent.width
                    height: 36

                    Text {
                        id: waysIcon

                        textFormat: Text.PlainText
                        anchors.verticalCenter: parent.verticalCenter
                        width: 22
                        text: String.fromCodePoint(0xF049D)
                        color: Theme.accent
                        font.family: Theme.glyphs
                        font.pixelSize: 14
                    }

                    Text {
                        textFormat: Text.PlainText
                        anchors.left: waysIcon.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: "Direction"
                        color: Theme.ink
                        font.family: Theme.mono
                        font.pixelSize: 12
                        font.letterSpacing: 1
                    }

                    Segmented {
                        anchors.right: parent.right
                        options: ways.offered.split("").filter(function(n) { return n !== "" })
                            .map(function(n) { return [n, ways.names[Number(n)]] })
                        current: ways.turning ? String(page.lookOf(ways.turning).direction) : ""
                        onChose: key => page.change({ direction: Number(key) })
                    }
                }

                ToggleRow {
                    readonly property var able: page.having("random")

                    visible: !!able
                    width: parent.width
                    icon: String.fromCodePoint(0xF076E)
                    label: "Random colours"
                    checked: !!able && page.lookOf(able).colouring === 3
                    onToggled: page.change({ random: !checked })
                }

                // ---------------- strips on a header ----------------
                Divider {
                    visible: strips.visible
                }

                SectionHead {
                    visible: strips.visible
                    text: "STRIPS"
                    hint: "How many LEDs hang on each connector: the board cannot tell"
                }

                Column {
                    id: strips

                    readonly property var zones: {
                        var out = []
                        if (page.device)
                            page.device.zones.forEach(function(z, i) {
                                if (z.sizes)
                                    out.push({ zone: i, name: z.name, count: z.count, low: z.sizes[0], high: z.sizes[1] })
                            })
                        return out
                    }

                    visible: zones.length > 0
                    width: parent.width
                    spacing: 6

                    Repeater {
                        // by number: a row stays the same one when the answer comes,
                        // or it would swallow the click that is under way
                        model: strips.zones.length

                        delegate: Item {
                            id: strip

                            required property int index
                            readonly property var zone: strips.zones[index] || ({ zone: -1, name: "", count: 0, low: 0, high: 0 })
                            readonly property string which: (page.device ? page.device.id : "") + ":" + zone.zone
                            readonly property int count: zone.count
                            property int wanted: 0

                            onWhichChanged: {
                                apply.stop()
                                wanted = count
                            }
                            onCountChanged: if (!apply.running) wanted = count
                            Component.onCompleted: wanted = count

                            function want(count) {
                                wanted = Math.max(zone.low, Math.min(zone.high, count))
                                apply.restart()
                            }

                            width: strips.width
                            height: 30

                            // OpenRGB starts the strip anew for every number: wait for the last click
                            Timer {
                                id: apply
                                interval: 500
                                onTriggered: if (strip.wanted !== strip.count)
                                    page.send({ do: "resize", device: page.device.id, zone: strip.zone.zone, count: strip.wanted })
                            }

                            Text {
                                anchors.left: parent.left
                                anchors.right: stepper.left
                                anchors.rightMargin: 12
                                anchors.verticalCenter: parent.verticalCenter
                                textFormat: Text.PlainText
                                text: strip.zone.name
                                elide: Text.ElideRight
                                color: Theme.ink
                                font.family: Theme.mono
                                font.pixelSize: 12
                            }

                            Row {
                                id: stepper

                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 6

                                IconButton {
                                    width: 26
                                    height: 26
                                    glyph: "−"
                                    available: strip.wanted > strip.zone.low
                                    onActivated: strip.want(strip.wanted - 1)
                                }

                                Rectangle {
                                    width: 56
                                    height: 26
                                    color: Theme.groove
                                    border.width: 1
                                    border.color: countInput.activeFocus ? Theme.accent : Theme.line

                                    TextInput {
                                        id: countInput

                                        anchors.fill: parent
                                        horizontalAlignment: TextInput.AlignHCenter
                                        verticalAlignment: TextInput.AlignVCenter
                                        text: String(strip.wanted)
                                        maximumLength: 5
                                        validator: IntValidator { bottom: 0 }
                                        color: Theme.ink
                                        selectionColor: Theme.tint(Theme.accent, 0.4)
                                        font.family: Theme.mono
                                        font.pixelSize: 11
                                        selectByMouse: true

                                        onAccepted: focus = false
                                        onActiveFocusChanged: {
                                            if (activeFocus) {
                                                selectAll()
                                                return
                                            }
                                            if (text !== "")
                                                strip.want(Number(text))
                                            text = Qt.binding(function() { return String(strip.wanted) })
                                        }
                                    }
                                }

                                IconButton {
                                    width: 26
                                    height: 26
                                    glyph: "+"
                                    available: strip.wanted < strip.zone.high
                                    onActivated: strip.want(strip.wanted + 1)
                                }
                            }
                        }
                    }
                }
            }

            // ---------------- when no page is open ----------------
            Divider {
                visible: !notice.visible
            }

            Column {
                visible: !notice.visible
                width: parent.width
                spacing: 6

                ToggleRow {
                    width: parent.width
                    icon: String.fromCodePoint(0xF099B)
                    label: "Put back at login"
                    note: "And after sleep: many devices forget their colours"
                    checked: page.settings.restore
                    onToggled: page.send({ do: "set", restore: !page.settings.restore })
                }

                ToggleRow {
                    width: parent.width
                    icon: String.fromCodePoint(0xF0337)
                    label: "Stay connected"
                    note: "Only for lights that fall back to their own effect when this page closes"
                    checked: page.settings.keep
                    onToggled: page.send({ do: "set", keep: !page.settings.keep })
                }
            }
        }
    }
}
