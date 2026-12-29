import QtQuick
import QtMultimedia
import Quickshell

// Paints the helper's keyboard. Layout, focus and typing all live in helper/keyboard.py.
Item {
    id: root
    required property var view
    required property var keys
    property real zoom: 1.5
    signal request(string op, var options)
    width: view.open ? view.width : 0
    height: view.open ? view.height : 0
    scale: zoom
    transformOrigin: Item.TopLeft
    clip: true

    readonly property int sound: view.sound || 0
    onSoundChanged: if (sound > 0)
        typing.play()
    // Borrowed from the user's own Steam install. Silent without one.
    SoundEffect {
        id: typing
        source: "file://" + Quickshell.env("HOME") + "/.local/share/Steam/steamui/sounds/deck_ui_typing.wav"
        volume: .6
    }

    Rectangle {
        anchors.fill: parent
        color: "#23262e"
    }
    Repeater {
        model: root.keys
        Key {
            view: root.view
        }
    }
    ButtonHint {
        visible: root.view.page === "emoji"
        name: "L1"
        x: 11
        y: 15
        width: 20
        height: 20
    }
    ButtonHint {
        visible: root.view.page === "emoji"
        name: "R1"
        x: root.width - 33
        y: 15
        width: 20
        height: 20
    }
    Repeater {
        model: root.view.popups || []
        Item {
            id: popup
            required property var modelData
            x: modelData.x
            y: modelData.y
            Repeater {
                model: popup.modelData.chars
                Rectangle {
                    required property string modelData
                    required property int index
                    readonly property bool lit: root.view.lit.includes("ext:" + popup.modelData.slot + ":" + index)
                    x: index * 48
                    width: 48
                    height: 44
                    color: lit ? "#ffffff" : "#1a9fff"
                    Text {
                        textFormat: Text.PlainText
                        anchors.centerIn: parent
                        text: parent.modelData
                        color: parent.lit ? "#0e141b" : "#ffffff"
                        font.family: "Noto Sans"
                        font.pixelSize: 16
                    }
                }
            }
        }
    }
    Repeater {
        model: root.view.cursors || []
        Item {
            required property var modelData
            x: Math.max(modelData.zone[0], Math.min(modelData.zone[0] + modelData.zone[2] - 30, modelData.x - 15))
            y: Math.max(modelData.zone[1], Math.min(modelData.zone[1] + modelData.zone[3] - 30, modelData.y - 15))
            width: 30
            height: 30
            opacity: .5
            scale: modelData.down ? .8 : 1
            Rectangle {
                anchors.centerIn: parent
                width: 23
                height: 23
                radius: 11.5
                color: "#1a9fff"
                border.width: 3
                border.color: "#000000"
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        function send(phase, event) {
            root.request(phase, {
                x: event ? event.x : 0,
                y: event ? event.y : 0
            });
        }
        onPressed: event => send("down", event)
        onReleased: event => send("up", event)
        onPositionChanged: event => send("move", event)
        onExited: send("leave", null)
        onWheel: event => root.request("wheel", {
                amount: -(event.angleDelta.y || event.angleDelta.x)
            })
    }
}
