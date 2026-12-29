import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import "ui"

Scope {
    id: root
    property var shell: null
    property var view: ({
            open: false
        })
    property var keys: []
    property bool wanted: false
    readonly property bool unlocked: !!shell && shell.sessionLocked === false
    // Stay on the monitor the keyboard was opened on.
    property var display: null

    function send(op, options) {
        if (helper.running)
            helper.write(JSON.stringify(Object.assign({}, options || {}, {
                op: op
            })) + "\n");
    }
    function show() {
        if (!unlocked || view.open)
            return;
        const focused = Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : "";
        display = Quickshell.screens.find(s => s.name === focused) || Quickshell.screens[0] || null;
        wanted = true;
        helper.running = true;
    }
    function hide() {
        wanted = false;
        send("close");
    }
    function received(line) {
        let event;
        try {
            event = JSON.parse(line);
        } catch (e) {
            return;
        }
        if (event.type === "keyboard") {
            if (event.keys)
                keys = event.keys;
            if (!event.open)
                wanted = false;
            view = event;
        } else if (event.type === "error") {
            console.warn("Deck Keyboard:", event.message);
            wanted = false;
        }
    }
    onUnlockedChanged: if (!unlocked)
        hide()

    Process {
        id: helper
        command: ["/usr/bin/python3", "-B", "-P", "-m", "helper"]
        workingDirectory: decodeURIComponent(String(Qt.resolvedUrl(".")).replace(/^file:\/\//, ""))
        environment: ({
                PYTHONPATH: workingDirectory
            })
        stdinEnabled: true
        stdout: SplitParser {
            onRead: line => root.received(line)
        }
        onExited: {
            root.view = {
                open: false
            };
            // Reopened while the last one was still handing the controller back.
            if (root.wanted)
                again.restart();
        }
    }
    Timer {
        id: again
        interval: 1
        onTriggered: if (root.wanted)
            helper.running = true
    }
    IpcHandler {
        target: "io.github.eliasvdv.deck-keyboard"
        function toggle(): void {
            if (root.wanted)
                root.hide();
            else
                root.show();
        }
        function show(): void {
            root.show();
        }
        function hide(): void {
            root.hide();
        }
    }
    LazyLoader {
        active: root.unlocked && root.view.open && root.display !== null
        PanelWindow {
            id: panel
            readonly property real zoom: Math.min(1.5, (root.display.width - 20) / root.view.width)
            readonly property string place: root.view.location || "center-bottom"
            screen: root.display
            implicitWidth: Math.round(root.view.width * zoom)
            implicitHeight: Math.round(root.view.height * zoom)
            anchors {
                left: place.endsWith("left")
                right: place.endsWith("right")
                top: place.startsWith("upper") || place.endsWith("top")
                bottom: place.startsWith("lower") || place.endsWith("bottom")
            }
            margins {
                left: 10
                right: 10
                top: 10
                bottom: 10
            }
            color: "transparent"
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.namespace: "omarchy-deck-keyboard"
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            Board {
                view: root.view
                keys: root.keys
                zoom: panel.zoom
                onRequest: (op, options) => root.send(op, options)
            }
        }
    }
}
