import QtQuick
import "../"

// The lights of one device as they lie on it: a keyboard as its keys, a strip
// as a strip. Click lights or drag over them to pick them (from a picked one:
// to let them go); a zone's name picks the whole zone.
//
//   device      one of the helper's devices (scripts/yakushi-lightsctl.py)
//   colours     a colour for every light, "" for a dark one
//   picked      the numbers of the picked lights; owned by the caller
//   chose(leds, on)   these were picked, or let go
//   hovered     the name of the light under the pointer
Column {
    id: stage

    property var device: null
    property var colours: []
    property var picked: []
    property string hovered: ""

    signal chose(var leds, bool on)

    readonly property var isPicked: {
        var set = {}
        for (var i = 0; i < picked.length; i++)
            set[picked[i]] = true
        return set
    }

    spacing: 8

    // ------------------------------------------------------------------
    // Where every light goes: [{ led, x, y, w, h }], in pixels
    // ------------------------------------------------------------------

    // keys wider (or taller) than one place of the map, where the map has a
    // gap beside them: to the left, to the right, down
    readonly property var wide: ({
        "Space": [9, 9, 0], "Tab": [0, 1, 0], "Caps Lock": [0, 1, 0], "Backspace": [0, 1, 0],
        "Enter": [1, 0, 0], "Left Shift": [0, 1, 0], "Right Shift": [1, 1, 0],
        "Number Pad 0": [1, 1, 0], "Number Pad +": [0, 0, 1], "Number Pad Enter": [0, 0, 1]
    })

    function plain(name) {
        return name.replace(/^Key: /, "")
    }

    // a keyboard, a fan, a panel: the device tells what is where
    function mapped(zone, room, middle) {
        var w = zone.width, h = Math.ceil(zone.map.length / w), cells = zone.map
        function at(x, y) {
            return x < 0 || y < 0 || x >= w || y >= h || cells[y * w + x] === undefined ? -1 : cells[y * w + x]
        }

        // rows and columns with no light at all: outside they are cut off,
        // inside they keep blocks of keys apart (nothing is stretched over one)
        var column = [], left = w, right = -1, top = h, bottom = -1
        for (var y = 0; y < h; y++)
            for (var x = 0; x < w; x++)
                if (at(x, y) >= 0) {
                    column[x] = true
                    left = Math.min(left, x)
                    right = Math.max(right, x)
                    top = Math.min(top, y)
                    bottom = Math.max(bottom, y)
                }
        if (right < 0)
            return []

        var size = Math.max(5, Math.min(30, Math.floor(room / (right - left + 1))))
        var gap = size >= 14 ? 3 : 1
        var indent = middle ? Math.max(0, Math.floor((room - size * (right - left + 1)) / 2)) : 0
        var places = [], taken = {}

        function free(x, y) {
            return column[x] && at(x, y) < 0 && !taken[y * w + x]
        }

        for (y = top; y <= bottom; y++)
            for (x = left; x <= right; x++) {
                var led = at(x, y)
                if (led < 0)
                    continue
                var more = wide[plain(device.leds[zone.start + led] || "")] || [0, 0, 0]
                var from = x, to = x, down = y
                while (x - from < more[0] && free(from - 1, y))
                    from--
                while (to - x < more[1] && free(to + 1, y))
                    to++
                if (more[2] && y < bottom && free(x, y + 1))
                    down++
                for (var tx = from; tx <= to; tx++)
                    for (var ty = y; ty <= down; ty++)
                        taken[ty * w + tx] = true
                places.push({ led: zone.start + led, x: indent + (from - left) * size, y: (y - top) * size,
                              w: (to - from + 1) * size - gap, h: (down - y + 1) * size - gap })
            }
        return places
    }

    // everything else is a strip; a long one goes on in the next line
    function strip(zone, room) {
        var line = Math.min(zone.count, Math.max(1, Math.floor(room / 10)))
        var size = Math.min(34, Math.floor(room / line))
        var tall = zone.count > line ? 16 : 26
        var places = []
        for (var i = 0; i < zone.count; i++)
            places.push({ led: zone.start + i, x: (i % line) * size, y: Math.floor(i / line) * tall,
                          w: size - (size >= 14 ? 3 : 1), h: tall - 2 })
        return places
    }

    // what fits on a key; the rest is said by name while the pointer is on it
    readonly property var caps: ({
        "Escape": "ESC", "Print Screen": "PRT", "Scroll Lock": "SCR", "Pause/Break": "BRK", "Backspace": "←",
        "Insert": "INS", "Home": "HOM", "Page Up": "PGU", "Num Lock": "NUM", "Tab": "TAB", "Delete": "DEL",
        "End": "END", "Page Down": "PGD", "Caps Lock": "CAPS", "Enter": "↵", "Left Shift": "SHIFT",
        "Right Shift": "SHIFT", "Up Arrow": "↑", "Left Control": "CTL", "Left Windows": "SUP", "Left Alt": "ALT",
        "Right Alt": "ALT", "Right Fn": "FN", "Left Fn": "FN", "Right Windows": "SUP", "Menu": "MNU",
        "Right Control": "CTL", "Left Arrow": "←", "Down Arrow": "↓", "Right Arrow": "→", "Number Pad Enter": "↵"
    })

    function label(led) {
        var name = device.leds[led] || ""
        if (name.indexOf("Key: ") !== 0)
            return ""
        name = plain(name)
        if (caps[name] !== undefined)
            return caps[name]
        name = name.replace(/^Number Pad /, "").replace(/ \(.*$/, "")
        return name.length <= 3 ? name : ""
    }

    // ------------------------------------------------------------------
    // The zones
    // ------------------------------------------------------------------
    Repeater {
        model: stage.device ? stage.device.zones.filter(function(z) { return z.count > 0 }) : []

        delegate: Item {
            id: zone

            required property var modelData
            readonly property bool map: modelData.map.length > 0
            readonly property bool named: !map || stage.device.zones.length > 1
            readonly property int side: named ? 190 : 0         // its name stands in front of it
            readonly property var places: map ? stage.mapped(modelData, width - side, !named)
                : stage.strip(modelData, width - side)
            readonly property bool whole: {
                for (var i = 0; i < modelData.count; i++)
                    if (!stage.isPicked[modelData.start + i])
                        return false
                return true
            }

            width: stage.width
            height: places.reduce(function(tall, p) { return Math.max(tall, p.y + p.h) }, 0)

            Text {
                id: zoneName

                visible: zone.named
                textFormat: Text.PlainText
                width: zone.side - 16
                height: Math.min(26, zone.height)
                verticalAlignment: Text.AlignVCenter
                text: zone.modelData.name + (zone.modelData.count > 1 ? "  " + zone.modelData.count : "")
                elide: Text.ElideRight
                color: zone.whole ? Theme.accent : nameMouse.containsMouse ? Theme.ink : Theme.inkSoft
                font.family: Theme.mono
                font.pixelSize: 11

                Behavior on color {
                    ColorAnimation { duration: Theme.tFast }
                }

                MouseArea {
                    id: nameMouse

                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        var leds = []
                        for (var i = 0; i < zone.modelData.count; i++)
                            leds.push(zone.modelData.start + i)
                        stage.chose(leds, !zone.whole)
                    }
                }
            }

            Item {
                id: board

                x: zone.side
                width: zone.width - zone.side
                height: zone.height

                Repeater {
                    model: zone.places

                    delegate: Rectangle {
                        id: light

                        required property var modelData
                        readonly property string shine: stage.colours[modelData.led] || ""
                        readonly property bool on: !!stage.isPicked[modelData.led]
                        readonly property bool under: hand.over === modelData.led

                        x: modelData.x
                        y: modelData.y
                        width: modelData.w
                        height: modelData.h
                        color: "transparent"
                        border.width: on ? 2 : 1
                        border.color: on ? Theme.ink : under ? Theme.inkSoft : Theme.lineHot

                        // a picked light keeps its colour visible inside its frame
                        Rectangle {
                            id: glow

                            anchors.fill: parent
                            anchors.margins: light.on ? (light.width >= 14 ? 4 : 2) : light.shine === "" ? 1 : 0
                            color: light.shine === "" ? Theme.groove : light.shine
                        }

                        Text {
                            textFormat: Text.PlainText
                            anchors.centerIn: parent
                            visible: light.width >= 22
                            text: zone.map ? stage.label(light.modelData.led) : ""
                            color: 0.299 * glow.color.r + 0.587 * glow.color.g + 0.114 * glow.color.b > 0.5
                                ? Qt.rgba(0, 0, 0, 0.7) : Qt.rgba(1, 1, 1, 0.6)
                            font.family: Theme.mono
                            font.pixelSize: text.length > 3 ? 7 : 8
                        }
                    }
                }

                MouseArea {
                    id: hand

                    property int over: -1
                    property bool adding: true
                    property point last: Qt.point(0, 0)

                    anchors.fill: parent
                    hoverEnabled: true
                    preventStealing: true
                    cursorShape: over >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor

                    function at(x, y) {
                        for (var i = 0; i < zone.places.length; i++) {
                            var p = zone.places[i]
                            if (x >= p.x && x < p.x + p.w + 3 && y >= p.y && y < p.y + p.h + 3)
                                return p.led
                        }
                        return -1
                    }

                    onPressed: mouse => {
                        var led = at(mouse.x, mouse.y)
                        if (led < 0) {
                            mouse.accepted = false       // beside the lights: the page scrolls
                            return
                        }
                        adding = !stage.isPicked[led]
                        last = Qt.point(mouse.x, mouse.y)
                        stage.chose([led], adding)
                    }

                    onPositionChanged: mouse => {
                        over = at(mouse.x, mouse.y)
                        stage.hovered = over < 0 ? "" : stage.plain(stage.device.leds[over] || "")
                        if (!pressed)
                            return
                        // a quick hand jumps over lights: walk the whole way
                        var steps = Math.max(1, Math.ceil(Math.max(Math.abs(mouse.x - last.x), Math.abs(mouse.y - last.y)) / 5))
                        var leds = []
                        for (var i = 1; i <= steps; i++) {
                            var led = at(last.x + (mouse.x - last.x) * i / steps, last.y + (mouse.y - last.y) * i / steps)
                            if (led >= 0 && !!stage.isPicked[led] !== adding && leds.indexOf(led) < 0)
                                leds.push(led)
                        }
                        last = Qt.point(mouse.x, mouse.y)
                        if (leds.length)
                            stage.chose(leds, adding)
                    }

                    onExited: {
                        over = -1
                        stage.hovered = ""
                    }
                }
            }
        }
    }
}
