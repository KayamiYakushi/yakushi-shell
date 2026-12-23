pragma Singleton
import QtQuick

// Yakushi design tokens: every Settings / bar colour, font and timing comes
// from here, so a change in one place restyles everything.
QtObject {
    // ---- surfaces
    property real glass: 0.8                       // Settings panel opacity (Appearance)
    property int settingsWidth: 0                  // Settings card size while it is open (0 = default;
    property int settingsHeight: 0                 // never saved: it always opens at the default)
    property color backdrop: Qt.rgba(0, 0, 0, glass)
    // Things on the panel are layers of light, not boxes with a line around
    // them: a plate is a breath of ink on the glass, a little more under the
    // pointer. Lines are left for what is chosen (Plate).
    readonly property color surface: "#08080a"                // solid: menus, text on the accent
    readonly property color solid: "#101013"                  // solid, one step up: things over a picture
    readonly property color card: tint(ink, 0.042)
    readonly property color cardHot: tint(ink, 0.075)
    readonly property color groove: tint(ink, 0.10)
    readonly property color line: tint(ink, 0.06)
    readonly property color lineHot: tint(ink, 0.14)

    // ---- ink
    readonly property color ink: "#ffffff"
    readonly property color inkSoft: "#b4b4ba"
    readonly property color inkMute: "#7f7f88"

    // ---- signal colours
    property color accent: "#ffffff"              // Appearance -> Accent
    property color accentAlt: accent
    // black or white, whichever reads on the accent
    readonly property color onAccent: 0.299 * accent.r + 0.587 * accent.g + 0.114 * accent.b > 0.55
        ? "#0a0a0c" : "#f7f7f9"
    readonly property color alert: "#ff2e4d"
    readonly property color good: "#2ee6a0"

    // the colours offered by name (Appearance -> Theme and Lights)
    readonly property var presets: [
        { name: "MONO",    accent: "#ffffff" },
        { name: "RED",     accent: "#ff003c" },
        { name: "SAKURA",  accent: "#ff7a9d" },
        { name: "AMBER",   accent: "#ffb000" },
        { name: "MATCHA",  accent: "#9ccc65" },
        { name: "MINT",    accent: "#3ee6b5" },
        { name: "CYAN",    accent: "#00d4ff" },
        { name: "OCEAN",   accent: "#4d8dff" },
        { name: "VIOLET",  accent: "#9d7bff" },
        { name: "ORCHID",  accent: "#e070ff" }
    ]

    // ---- type
    readonly property string mono: "JetBrainsMono Nerd Font"
    property string glyphs: "JetBrainsMono Nerd Font"

    // ---- shape
    // One rule for the whole shell: outlines (anything that stands on the
    // screen by itself: the island, its cards, pop-ups, the Settings card)
    // get 45-degree cut corners of this size; everything inside a surface is
    // square or slanted (SlantBar), always along the same diagonal. No
    // rounded corners anywhere.
    readonly property int cut: 14
    readonly property int cutSmall: 7                 // small tiles inside a surface
    readonly property int cutLarge: 18                // the Settings card

    // ---- motion (ms)
    // everything eases out along one curve (`ease`), so parts that move
    // together also land together
    readonly property int tFast: 160
    readonly property int tMid: 260
    readonly property int tSlow: 420
    readonly property int ease: Easing.OutQuint

    // `c` with alpha `a`
    function tint(c, a) {
        return Qt.rgba(c.r, c.g, c.b, a)
    }
}
