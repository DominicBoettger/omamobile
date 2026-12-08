// SPDX-License-Identifier: MIT
import QtQuick

// Stand-in for Quickshell's WlSessionLock: the surface stays a Component
// (Quickshell's default property), so no lock surface is made. The test sets
// secure itself, as the compositor would once the lock is up.
QtObject {
  property bool locked: false
  property bool secure: false
  default property Component surface
  signal lockStateChanged()
  signal secureStateChanged()
  onLockedChanged: lockStateChanged()
  onSecureChanged: secureStateChanged()
}
