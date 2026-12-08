// SPDX-License-Identifier: MIT
import QtQuick

// Stand-in for Quickshell's Variants: keeps the delegate, makes nothing.
QtObject {
  property var model: []
  default property Component delegate
}
