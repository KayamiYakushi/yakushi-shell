import QtQuick
import Quickshell
import Quickshell.Services.UPower
import "../"

// Settings -> Network, at the bottom: how charged the connected devices are
// (mouse, keyboard, headphones, controller, phone...), whether they came over
// Bluetooth, a USB receiver or a cable. UPower lists them and sends every
// change, nothing here polls; the daemon is asked only once this page opens.
// The computer's own battery is not a device: the top bar shows that one.
Column {
    id: batteries

    spacing: 6

    readonly property var devices: UPower.devices.values.filter(function(d) {
        return d.type !== UPowerDeviceType.LinePower && !d.isLaptopBattery
    })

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
    function timeText(device) {
        var charging = device.state === UPowerDeviceState.Charging
        var minutes = Math.round((charging ? device.timeToFull : device.timeToEmpty) / 60)
        if (!(minutes > 0))
            return ""
        var span = minutes >= 60 ? Math.floor(minutes / 60) + " h " + (minutes % 60) + " min" : minutes + " min"
        return charging ? "full in " + span : span + " left"
    }

    Repeater {
        model: batteries.devices

        delegate: ConnRow {
            id: row

            required property var modelData
            readonly property var kind: batteries.kindOf(modelData.type)
            // asleep or just connected: a 0 that is not a reading
            readonly property bool silent: modelData.state === UPowerDeviceState.Unknown && modelData.percentage <= 0

            width: batteries.width
            glyph: kind.glyph
            title: modelData.model || kind.name
            detail: [modelData.model ? kind.name : "",
                     silent ? "No reading yet" : batteries.stateText(modelData.state),
                     batteries.timeText(modelData)].filter(function(bit) { return bit !== "" }).join("  ·  ")
            active: modelData.state === UPowerDeviceState.Charging
            level: silent ? -1 : Math.max(0, Math.min(1, modelData.percentage))
        }
    }

    // UPower answers a moment after it is first asked: say nothing until then
    Timer {
        id: patience

        property bool over: false

        interval: 1500
        running: true
        onTriggered: over = true
    }

    Text {
        textFormat: Text.PlainText
        visible: batteries.devices.length === 0 && (UPower.displayDevice.ready || patience.over)
        width: batteries.width
        topPadding: 6
        bottomPadding: 6
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: UPower.displayDevice.ready ? "No connected device reports its battery."
            : "UPower does not answer. Is the upower package installed?"
        color: Theme.inkSoft
        font.family: Theme.mono
        font.pixelSize: 11
    }
}
