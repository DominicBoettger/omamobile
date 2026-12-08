// SPDX-License-Identifier: MIT
import QtQuick

// Stand-in for Quickshell's IdleMonitor: the test sets isIdle, as the
// compositor's idle notification would.
QtObject {
  property bool enabled: true
  property int timeout: 0
  property bool respectInhibitors: true
  property bool isIdle: false
}
