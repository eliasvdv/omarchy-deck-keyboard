import QtQuick

// Material Design glyphs from the Nerd Font that Omarchy ships.
Item {
    id: root
    property string name: ""
    property color color: "white"
    readonly property var glyphs: ({
            emoji: "󰱱",
            left: "󰍞",
            right: "󰍟",
            up: "󰍠",
            down: "󰍝",
            close: "󰌏",
            cat_Recent: "󰥔",
            cat_People: "󰱱",
            cat_Activity: "󰠆",
            cat_Animals: "󰏩",
            cat_Food: "󰉛",
            cat_Travel: "󰍎",
            cat_Objects: "󰌵",
            cat_Symbols: "󰪍",
            cat_Flags: "󰈻"
        })
    visible: name !== ""
    Text {
        anchors.centerIn: parent
        textFormat: Text.PlainText
        text: root.glyphs[root.name] || ""
        color: root.color
        font.family: "JetBrainsMono Nerd Font"
        font.pixelSize: root.height
        renderType: Text.CurveRendering
    }
}
