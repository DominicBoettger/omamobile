// SPDX-License-Identifier: MIT
import QtQuick

// Stand-in for Quickshell's WlSessionLockSurface (never made in the tests:
// the stub WlSessionLock keeps it as a Component).
Item {
  property color color: "black"
  property Item contentItem: Item {}
}
