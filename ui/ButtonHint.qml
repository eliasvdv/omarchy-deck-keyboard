import QtQuick

// The controller button that presses this key: a disc for face buttons and the
// stick, a rounded tab for bumpers and triggers.
Rectangle {
    id: root
    property string name: ""
    readonly property bool round: name.length === 1 || name.endsWith("3")
    property color ink: root.color.hslLightness > .5 ? "#0e141b" : "#ffffff"
    radius: round ? width / 2 : 4
    color: "#ffffff"
    Text {
        anchors.centerIn: parent
        textFormat: Text.PlainText
        text: root.name
        color: root.ink
        font.family: "Noto Sans"
        font.weight: Font.Bold
        font.pixelSize: root.name.length === 1 ? 13 : 10
        renderType: Text.CurveRendering
    }
}
