import QtQuick
import qs.Commons

// One key. Sizes are logical pixels; the parent applies the zoom.
Item {
    id: root
    required property var modelData
    required property var view
    readonly property var spec: modelData
    readonly property string kind: spec.kind
    readonly property bool lit: view.lit.includes(spec.id)
    readonly property bool pressed: view.pressed.includes(spec.id)
    readonly property bool shifted: view.shift !== 0
    readonly property bool black: ["meta", "tab", "caps", "lshift", "rshift", "enter", "backspace"].includes(kind)
    readonly property bool corner: black && kind !== "meta"
    readonly property int toggle: spec.key === "Shift" ? view.shift : spec.key === "CapsLock" ? view.caps : 0
    readonly property bool category: kind === "category"
    readonly property bool current: category && spec.id === "-1:" + view.category
    readonly property color ink: pressed ? "#000000" : lit ? "#0e141b" : toggle === 1 ? "#1a9fff" : "#ffffff"
    readonly property color hint: pressed || lit ? "#000000" : "#ffffff"
    function cased(text) {
        return view.upper && text.length === 1 ? text.toUpperCase() : text;
    }

    x: spec.x + (kind === "emoji" ? 0 : 2)
    y: spec.y + (kind === "emoji" ? 0 : 1)
    width: spec.w - (kind === "emoji" ? 0 : 3)
    height: 44

    component Label: Text {
        textFormat: Text.PlainText
        color: root.ink
        font.family: "Noto Sans"
        font.pixelSize: 16
        renderType: Text.CurveRendering
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }

    Rectangle {
        anchors.fill: parent
        color: root.pressed ? "#1a9fff" : root.lit ? (root.kind === "emoji" ? "#8b929a" : "#ffffff") : root.toggle === 2 ? "#1a9fff" : root.toggle === 1 ? "transparent" : root.current ? "#3d4450" : root.category || root.kind === "emoji" ? "transparent" : root.black ? "#000000" : "#0e141b"
        Behavior on color {
            enabled: root.toggle !== 0
            ColorAnimation {
                duration: Style.duration(120)
            }
        }
    }
    Rectangle {
        id: ripple
        anchors.fill: parent
        radius: 6
        opacity: 0
        ParallelAnimation {
            id: burst
            NumberAnimation {
                target: ripple
                property: "opacity"
                from: .3
                to: 0
                duration: Style.duration(280)
                easing.type: Easing.OutCubic
            }
            NumberAnimation {
                target: ripple
                property: "scale"
                from: 1
                to: 1.5
                duration: Style.duration(280)
                easing.type: Easing.OutCubic
            }
        }
    }
    onPressedChanged: if (pressed)
        burst.restart()

    // Tab, Caps, Shift, Enter and Backspace carry a small label in the corner.
    Label {
        visible: root.corner
        text: root.spec.label
        font.pixelSize: 12
        font.weight: root.toggle ? Font.Bold : root.kind === "enter" ? Font.Medium : Font.Normal
        x: root.kind === "tab" || root.kind === "caps" || root.kind === "lshift" ? 8 : root.width - width - 8
        y: 30 - height / 2
    }
    // Everything else is centred, with its shifted half floating above it.
    Item {
        visible: !root.corner
        width: root.width
        y: (root.spec.alt ? 31 : 22) + (root.spec.alt && root.shifted ? 6 : 0)
        opacity: root.spec.alt && root.shifted ? 0 : 1
        Behavior on y {
            NumberAnimation {
                duration: Style.duration(180)
                easing.type: Easing.OutCubic
            }
        }
        Behavior on opacity {
            NumberAnimation {
                duration: Style.duration(180)
                easing.type: Easing.OutCubic
            }
        }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            y: -height / 2
            text: root.cased(root.spec.label)
            font.family: root.kind === "emoji" ? "Noto Color Emoji" : "Noto Sans"
            font.pixelSize: root.kind === "emoji" ? 20 : root.kind === "meta" ? 12 : 16
            renderType: root.kind === "emoji" ? Text.QtRendering : Text.CurveRendering
        }
        Icon {
            anchors.horizontalCenter: parent.horizontalCenter
            y: -height / 2
            width: 24
            height: 24
            name: root.spec.icon
            color: root.ink
        }
    }
    Item {
        visible: !!root.spec.alt
        width: root.width
        y: root.shifted ? 22.5 : root.spec.alt && root.spec.alt.icon ? 9.5 : root.kind === "close" ? 10 : 11
        opacity: root.shifted ? 1 : .45
        Behavior on y {
            NumberAnimation {
                duration: Style.duration(180)
                easing.type: Easing.OutCubic
            }
        }
        Behavior on opacity {
            NumberAnimation {
                duration: Style.duration(180)
                easing.type: Easing.OutCubic
            }
        }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            y: -height / 2
            text: root.spec.alt ? root.spec.alt.label : ""
            font.pixelSize: 14
        }
        Icon {
            anchors.horizontalCenter: parent.horizontalCenter
            y: -height / 2
            width: root.shifted ? 24 : 20
            height: width
            name: root.spec.alt ? root.spec.alt.icon : ""
            color: root.ink
        }
    }
    ButtonHint {
        visible: root.spec.left !== "" && !root.view.hide.includes(root.spec.left)
        name: root.spec.left
        x: 6
        y: 19.3
        width: 20
        height: 20
        color: root.hint
    }
    ButtonHint {
        visible: root.spec.right !== "" && !root.view.hide.includes(root.spec.right)
        name: root.spec.right
        x: root.width - 26
        y: 19.3
        width: 20
        height: 20
        color: root.hint
    }
}
