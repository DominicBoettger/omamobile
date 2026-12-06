// SPDX-License-Identifier: MIT
import QtQml
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root
    property bool ready: false
    property bool sentIdle: false

    function publish() {
        if (!ready || ctl.running) return
        sentIdle = idle.isIdle
        ctl.command = ["hyprctl", "eval",
                       "if rango_refresh_idle then rango_refresh_idle(" + sentIdle + ") end"]
        ctl.running = true
    }

    IdleMonitor {
        id: idle
        timeout: 5
        respectInhibitors: true
        onIsIdleChanged: root.publish()
    }

    Process {
        id: ctl
        onExited: {
            if (root.sentIdle !== idle.isIdle) root.publish()
        }
    }

    Component.onCompleted: {
        ready = true
        publish()
    }
}
