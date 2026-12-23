import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.UPower
import "../"

// Settings -> Network -> Device Batteries: how charged the connected devices
// are (mouse, keyboard, headphones, controller, phone...), whether they came
// over Bluetooth, a USB receiver or a cable. UPower lists them and sends every
// change, nothing here polls; the daemon is asked only once this page opens.
// Wireless headsets that tell UPower nothing are asked through their receiver,
// while the page is open: scripts/yakushi-headsetctl.py, with HeadsetControl.
// The computer's own battery is not a device: the top bar shows that one.
Item {
    id: page

    property var hostWindow: null

    readonly property var devices: UPower.devices.values.filter(function(d) {
        return d.type !== UPowerDeviceType.LinePower && !d.isLaptopBattery
    })

    // the headsets that were asked: { name, level (null: asleep or off),
    // charging, minutes (to full or empty, 0: unknown), access }
    property var asked: []
    property bool askedOnce: false

    // one that UPower lists too (some Logitechs; any that is on Bluetooth
    // while its receiver idles) is shown once, as UPower's
    readonly property var headsets: asked.filter(function(h) {
        var name = h.name.toLowerCase()
        return !devices.some(function(d) {
            var model = d.model.toLowerCase()
            return model !== "" && (model.indexOf(name) >= 0 || name.indexOf(model) >= 0)
        })
    })

    readonly property bool none: devices.length === 0 && headsets.length === 0

    Process {
        command: ["python3", Paths.script("yakushi-headsetctl.py"), "stream"]
        running: true

        stdout: SplitParser {
            onRead: function(line) {
                try {
                    page.asked = JSON.parse(line).headsets || []
                } catch (e) {
                    return
                }
                page.askedOnce = true
            }
        }
    }

    // the answers come a moment after the page opens: say nothing until then
    Timer {
        id: patience

        property bool over: false

        interval: 1500
        running: true
        onTriggered: over = true
    }

    // UPower's type -> what to call it, and its glyph
    readonly property var kinds: [
        [UPowerDeviceType.Mouse, "Mouse", 0xF037D], [UPowerDeviceType.Keyboard, "Keyboard", 0xF030C],
        [UPowerDeviceType.Touchpad, "Touchpad", 0xF07F8], [UPowerDeviceType.Pen, "Pen", 0xF03EA],
        [UPowerDeviceType.GamingInput, "Game controller", 0xF0297],
        [UPowerDeviceType.Headset, "Headset", 0xF02CB], [UPowerDeviceType.Headphones, "Headphones", 0xF02CB],
        [UPowerDeviceType.Speakers, "Speaker", 0xF04C3], [UPowerDeviceType.OtherAudio, "Audio", 0xF04C3],
        [UPowerDeviceType.Phone, "Phone", 0xF011C], [UPowerDeviceType.Tablet, "Tablet", 0xF04F6],
        [UPowerDeviceType.Computer, "Computer", 0xF0322], [UPowerDeviceType.Wearable, "Watch", 0xF0589],
        [UPowerDeviceType.RemoteControl, "Remote", 0xF0454], [UPowerDeviceType.Camera, "Camera", 0xF0100],
        [UPowerDeviceType.Ups, "UPS", 0xF06A5], [UPowerDeviceType.BluetoothGeneric, "Bluetooth device", 0xF00AF]
    ]

    function kindOf(type) {
        for (var i = 0; i < kinds.length; i++)
            if (kinds[i][0] === type)
                return { name: kinds[i][1], glyph: String.fromCodePoint(kinds[i][2]) }
        return { name: "Device", glyph: String.fromCodePoint(0xF0079) }
    }

    // many devices tell only their level: then nothing is said about the rest
    function stateText(state) {
        return state === UPowerDeviceState.Charging ? "Charging"
            : state === UPowerDeviceState.FullyCharged ? "Full"
            : state === UPowerDeviceState.PendingCharge ? "Plugged in"
            : state === UPowerDeviceState.Discharging || state === UPowerDeviceState.PendingDischarge ? "On battery"
            : state === UPowerDeviceState.Empty ? "Empty" : ""
    }

    // "full in 40 min", "2 h 14 min left", "" without an estimate
    function timeText(charging, minutes) {
        if (!(minutes > 0))
            return ""
        var span = minutes >= 60 ? Math.floor(minutes / 60) + " h " + (minutes % 60) + " min" : minutes + " min"
        return charging ? "full in " + span : span + " left"
    }

    function line(bits) {
        return bits.filter(function(bit) { return bit !== "" }).join("  ·  ")
    }

    // ------------------------------------------------------------------
    // Layout
    // ------------------------------------------------------------------
    PageTitle {
        id: head

        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.rightMargin: 28
        height: 30
        title: "DEVICE BATTERIES"
    }

    Rectangle {
        id: rule

        anchors.top: head.bottom
        anchors.topMargin: 18
        anchors.left: head.left
        anchors.right: head.right
        height: 1
        color: Theme.line
    }

    ScrollHint {
        flick: scroller
    }

    Flickable {
        id: scroller

        anchors.top: rule.bottom
        anchors.topMargin: 14
        anchors.left: head.left
        anchors.right: head.right
        anchors.bottom: parent.bottom
        contentWidth: width
        contentHeight: rows.height
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        Column {
            id: rows

            width: scroller.width
            spacing: 6
            bottomPadding: 12

            Repeater {
                model: page.devices

                delegate: ConnRow {
                    required property var modelData
                    readonly property var kind: page.kindOf(modelData.type)
                    readonly property bool charging: modelData.state === UPowerDeviceState.Charging
                    // asleep or just connected: a 0 that is not a reading
                    readonly property bool silent: modelData.state === UPowerDeviceState.Unknown && modelData.percentage <= 0

                    width: rows.width
                    glyph: kind.glyph
                    title: modelData.model || kind.name
                    detail: page.line([modelData.model ? kind.name : "",
                                       silent ? "No reading yet" : page.stateText(modelData.state),
                                       page.timeText(charging, Math.round((charging ? modelData.timeToFull : modelData.timeToEmpty) / 60))])
                    active: charging
                    level: silent ? -1 : Math.max(0, Math.min(1, modelData.percentage))
                }
            }

            Repeater {
                model: page.headsets

                delegate: ConnRow {
                    required property var modelData
                    readonly property bool known: modelData.level !== null
                    readonly property bool full: known && modelData.level >= 100

                    width: rows.width
                    glyph: page.kindOf(UPowerDeviceType.Headset).glyph
                    title: modelData.name
                    detail: page.line(["Headset",
                                       !modelData.access ? "No permission yet: plug its receiver in again"
                                           : modelData.charging ? (full ? "Full" : "Charging")
                                           : known ? "On battery" : "Asleep or off",
                                       full && modelData.charging ? "" : page.timeText(modelData.charging, modelData.minutes)])
                    active: modelData.charging && !full
                    level: known ? modelData.level / 100 : -1
                }
            }
        }
    }

    // nothing to show: the same quiet notice as on the Bluetooth page
    Column {
        visible: page.none && (UPower.displayDevice.ready && page.askedOnce || patience.over)
        anchors.horizontalCenter: scroller.horizontalCenter
        anchors.top: scroller.top
        topPadding: 30
        spacing: 8

        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            text: String.fromCodePoint(0xF0079)
            color: Theme.inkSoft
            font.family: Theme.glyphs
            font.pixelSize: 24
        }

        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            text: UPower.displayDevice.ready ? "NO DEVICE REPORTS ITS BATTERY" : "UPOWER DOES NOT ANSWER"
            color: Theme.inkSoft
            font.family: Theme.mono
            font.pixelSize: 11
            font.letterSpacing: 0.4
        }

        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            text: UPower.displayDevice.ready ? "Connect a wireless mouse, keyboard, headset or controller."
                : "Is the upower package installed? Most devices need it."
            color: Theme.inkMute
            font.family: Theme.mono
            font.pixelSize: 10
        }
    }
}
