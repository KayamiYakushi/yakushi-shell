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
    readonly property color surface: "#060606"
    readonly property color card: "#0e0e0e"
    readonly property color groove: "#171717"
    readonly property color line: "#1f1f1f"
    readonly property color lineHot: "#2b2b2b"

    // ---- ink
    readonly property color ink: "#ffffff"
    readonly property color inkSoft: "#a6a6a6"
    readonly property color inkMute: "#707070"

    // ---- signal colours
    property color accent: "#ffffff"              // Appearance -> Accent
    property color accentAlt: accent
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
    readonly property int tFast: 120
    readonly property int tMid: 220
    readonly property int tSlow: 380

    // `c` with alpha `a`
    function tint(c, a) {
        return Qt.rgba(c.r, c.g, c.b, a)
    }
}
